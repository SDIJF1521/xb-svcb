import json
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path
from unittest.mock import patch

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from application.audio_editor_service import AudioEditorService
from application.media_service import MediaService
from application.plugin_service import PluginService
from api.bridge import Api
from domain import EditorProject
from infrastructure.storage import ListRepository, SettingsStore


class _FakeFfmpeg:
    available = True

    def __init__(self) -> None:
        self.detect_call = None

    def detect_silences(self, src, **kwargs):
        self.detect_call = (Path(src), kwargs)
        return [
            {"start": 2.8, "end": 3.2, "duration": 0.4},
            {"start": 5.8, "end": 6.2, "duration": 0.4},
        ]


class _FakeExportFfmpeg:
    def __init__(self) -> None:
        self.calls = []

    def convert(self, source: Path, destination: Path) -> bool:
        self.calls.append((source, destination))
        destination.write_bytes(source.read_bytes() + b"-converted")
        return True


class _FakePluginHost:
    def __init__(self) -> None:
        self.closed = False
        self.transport = None
        self.monitor = None
        self.calls = []

    def status(self) -> dict:
        return {
            "ok": True,
            "ready": True,
            "host_path": "host.exe",
            "protocol": 1,
            "schema": "xb-svcb.juce-vst3-host.v1",
        }

    def show_editor(self, effect, **kwargs) -> dict:
        self.calls.append((effect, kwargs))
        self.monitor = kwargs.get("monitor")
        monitor_ready = bool(isinstance(self.monitor, dict) and self.monitor.get("input"))
        return {
            "ok": True,
            "session_id": "session-1",
            "monitor_ready": monitor_ready,
            "realtime_ready": False,
            **self.status(),
        }

    def sync_editor(self, _session_id: str, transport=None) -> dict:
        self.transport = transport
        return {
            "ok": True,
            "closed": self.closed,
            "plugin": {
                "name": "Test Plugin",
                "state": "c3RhdGU=",
                "parameter_values": {"mix": 0.75},
            },
        }


class _FakeAudio:
    available = True

    def __init__(self) -> None:
        self.rendered_project = None
        self.rendered_projects = []
        self.monitor_effects = None

    def render_timeline(self, project, dst, _cache_dir, _fmt) -> bool:
        self.rendered_project = project
        self.rendered_projects.append(project)
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(b"merged")
        return True

    def render_plugin_monitor_input(self, _src, _clip, effects, dst, _cache_dir, _sample_rate) -> bool:
        self.monitor_effects = effects
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(b"monitor")
        return True

    def trim(self, src, _start, _end, dst, sample_rate=44100):
        del sample_rate
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(Path(src).read_bytes())
        return True


class _FakeEnhancement:
    available = True

    def __init__(self) -> None:
        self.calls = []

    @staticmethod
    def normalize_strength(value, fallback):
        try:
            return max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            return fallback

    def enhance(self, source, output, **kwargs):
        self.calls.append((Path(source), Path(output), kwargs))
        Path(output).write_bytes(Path(source).read_bytes() + b"-enhanced")
        return Path(output)


class _FakeSeparation:
    def __init__(self, vocals: Path, instrumental: Path | None = None, simulated: bool = False, stems=None) -> None:
        self.vocals = vocals
        self.instrumental = instrumental
        self.simulated = simulated
        self.stems = stems


class _FakeUvr:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.calls = []

    def separate(self, _src, out_dir, model, device):
        self.calls.append((model, device))
        out_dir.mkdir(parents=True, exist_ok=True)
        vocals = out_dir / "uvr_vocals.wav"
        instrumental = out_dir / "uvr_instrumental.wav"
        vocals.write_bytes(b"vocals")
        instrumental.write_bytes(b"instrumental")
        return _FakeSeparation(vocals, instrumental)


class _FakePymss:
    available = True

    def __init__(self) -> None:
        self.calls = []

    def separate(self, _src, out_dir, model, device, purpose=""):
        self.calls.append((model, device, purpose))
        out_dir.mkdir(parents=True, exist_ok=True)
        vocals = out_dir / f"{purpose or 'vocal'}_vocals.wav"
        vocals.write_bytes(b"pymss-vocals")
        if purpose == "generic":
            drums = out_dir / "drums.wav"
            bass = out_dir / "bass.wav"
            drums.write_bytes(b"drums")
            bass.write_bytes(b"bass")
            return _FakeSeparation(vocals, stems=[
                {"name": "drums", "path": str(drums)},
                {"name": "bass", "path": str(bass)},
            ])
        return _FakeSeparation(vocals)


class AudioEditorWorkflowTests(unittest.TestCase):
    def make_service(self, root: Path) -> tuple[AudioEditorService, ListRepository, _FakeFfmpeg]:
        repo = ListRepository(root / "projects.json")
        ffmpeg = _FakeFfmpeg()
        service = object.__new__(AudioEditorService)
        service._repo = repo
        service._ffmpeg = ffmpeg
        return service, repo, ffmpeg

    @staticmethod
    def project(source: Path) -> dict:
        return {
            "id": "project-1",
            "title": "Workflow test",
            "duration": 14.0,
            "sample_rate": 44100,
            "waveform_cache": {},
            "metadata": {
                "timeline_template_id": "duet",
                "timeline_template_name": "双人对唱",
            },
            "roles": [
                {"id": "role-a", "name": "角色 A", "color": "#4f8cff"},
                {"id": "role-b", "name": "角色 B", "color": "#ff7aa8"},
            ],
            "tracks": [
                {
                    "id": "track-1",
                    "name": "角色 A 轨",
                    "type": "vocal",
                    "locked": False,
                    "mute": False,
                    "volume": 1.0,
                    "metadata": {"template_id": "duet", "role_id": "role-a"},
                    "clips": [
                        {
                            "id": "clip-1",
                            "name": "人声",
                            "start": 5.0,
                            "end": 14.0,
                            "offset": 2.0,
                            "volume": 1.0,
                            "mute": False,
                            "file": str(source),
                            "effects": [],
                            "locked": False,
                            "fade_in": 0.0,
                            "fade_out": 0.0,
                            "metadata": {"role_id": "role-a"},
                        }
                    ],
                }
            ],
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
            "history": [],
            "future": [],
        }

    def test_create_from_work_reuses_existing_editor_project(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "source.wav"
            source.write_bytes(b"audio")
            project_repo = ListRepository(root / "projects.json")
            works_repo = ListRepository(root / "works.json")
            works_repo.add(
                {
                    "id": "work-1",
                    "title": "Existing cover",
                    "status": "done",
                    "mode": "single",
                    "workflow": "auto_mix",
                    "duration": "0:12",
                    "source_path": str(source),
                }
            )
            service = object.__new__(AudioEditorService)
            service._repo = project_repo
            service._works_repo = works_repo
            service._ffmpeg = _FakeFfmpeg()
            service._ffmpeg.probe_duration = lambda _path: self.fail(
                "stored work duration should avoid probing full-length stems"
            )

            with patch("application.audio_editor_service.config.WORKS_DIR", root / "work-files"):
                first = service.create_from_work("work-1")
                second = service.create_from_work("work-1")

            self.assertIsNotNone(first)
            self.assertIsNotNone(second)
            self.assertEqual(first["id"], second["id"])
            self.assertEqual(len(project_repo.all()), 1)

    def test_create_from_work_uses_interface_locale_for_track_names(self) -> None:
        """自动生成的音轨名 / 工程名要按界面语言落库。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "source.wav"
            source.write_bytes(b"audio")
            works_repo = ListRepository(root / "works.json")
            works_repo.add(
                {
                    "id": "work-1",
                    "title": "Existing cover",
                    "status": "done",
                    "mode": "single",
                    "workflow": "auto_mix",
                    "duration": "0:12",
                    "source_path": str(source),
                }
            )
            service = object.__new__(AudioEditorService)
            service._repo = ListRepository(root / "projects.json")
            service._works_repo = works_repo
            service._ffmpeg = _FakeFfmpeg()
            service._ffmpeg.probe_duration = lambda _path: 12.0
            service.set_ui_locale("en-US")

            with patch("application.audio_editor_service.config.WORKS_DIR", root / "work-files"):
                project = service.create_from_work("work-1")

            self.assertIsNotNone(project)
            names = [track["name"] for track in project["tracks"]]
            self.assertIn("Original audio", names)
            self.assertNotIn("原始音频", names)
            self.assertTrue(project["title"].endswith(" · Edit"))

    def test_create_from_work_imports_audio_editor_render(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            work_id = "wrk_editor"
            work_dir = root / "work-files" / work_id
            work_dir.mkdir(parents=True)
            output = work_dir / "output.wav"
            output.write_bytes(b"editor-render")
            works_repo = ListRepository(root / "works.json")
            works_repo.add(
                {
                    "id": work_id,
                    "title": "Editor render",
                    "model": "音频编辑器",
                    "status": "done",
                    "mode": "single",
                    "workflow": "audio_editor",
                    "duration": "0:12",
                    "output_path": str(output),
                }
            )
            service = object.__new__(AudioEditorService)
            service._repo = ListRepository(root / "projects.json")
            service._works_repo = works_repo
            service._ffmpeg = _FakeFfmpeg()
            service._ffmpeg.probe_duration = lambda _path: 12.0

            with patch("application.audio_editor_service.config.WORKS_DIR", root / "work-files"):
                project = service.create_from_work(work_id)

            self.assertIsNotNone(project)
            files = [
                clip["file"]
                for track in project["tracks"]
                for clip in track["clips"]
            ]
            self.assertIn(str(output), files)

    def test_project_bundle_round_trip_includes_media_and_creates_new_project(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            editor_dir = root / "editor"
            source = root / "voice.wav"
            source.write_bytes(b"portable-audio")
            service, repo, _ffmpeg = self.make_service(root)
            repo.add(self.project(source))
            bundle = root / "workflow.xbproject"

            with patch("application.audio_editor_service.config.EDITOR_DIR", editor_dir):
                exported = service.export_bundle("project-1", bundle)
                imported = service.import_bundle(exported)

            self.assertTrue(bundle.is_file())
            self.assertNotEqual(imported["id"], "project-1")
            self.assertEqual(len(repo.all()), 2)
            imported_file = Path(imported["tracks"][0]["clips"][0]["file"])
            self.assertEqual(imported_file.read_bytes(), b"portable-audio")
            self.assertEqual(imported_file.parents[1], editor_dir / imported["id"])
            self.assertEqual(imported["metadata"]["mode"], "imported_bundle")
            with zipfile.ZipFile(bundle) as archive:
                manifest = json.loads(archive.read("project.json"))
                bundled_file = manifest["project"]["tracks"][0]["clips"][0]["file"]
                self.assertTrue(bundled_file.startswith("media/"))

    def test_project_bundle_import_rejects_parent_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            editor_dir = root / "editor"
            service, repo, _ffmpeg = self.make_service(root)
            project = self.project(root / "unused.wav")
            project["tracks"][0]["clips"][0]["file"] = "../outside.wav"
            bundle = root / "unsafe.xbproject"
            manifest = {
                "schema": service._PROJECT_BUNDLE_SCHEMA,
                "version": service._PROJECT_BUNDLE_VERSION,
                "project": project,
            }
            with zipfile.ZipFile(bundle, "w") as archive:
                archive.writestr("project.json", json.dumps(manifest))
                archive.writestr("../outside.wav", b"unsafe")

            with patch("application.audio_editor_service.config.EDITOR_DIR", editor_dir):
                with self.assertRaisesRegex(ValueError, "无效的素材路径"):
                    service.import_bundle(bundle)

            self.assertEqual(repo.all(), [])
            self.assertFalse((root / "outside.wav").exists())

    def test_work_export_converts_to_selected_format_and_normalizes_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            works_dir = root / "works"
            works_dir.mkdir()
            source = works_dir / "finished.wav"
            source.write_bytes(b"finished-audio")
            repo = ListRepository(root / "works.json")
            repo.add({"id": "work-1", "title": "My Cover", "output_path": str(source)})
            converter = _FakeExportFfmpeg()
            service = MediaService(repo, converter)

            with patch("application.media_service.config.WORKS_DIR", works_dir):
                result = service.export("work-1", root / "picked-name.tmp", "m4a")

            target = root / "picked-name.m4a"
            self.assertEqual(result, str(target))
            self.assertEqual(target.read_bytes(), b"finished-audio-converted")
            # TemporaryDirectory may use an 8.3 short path (RUNNER~1) on CI while
            # the service resolves to the long form; compare canonical paths.
            self.assertEqual(
                [(Path(src).resolve(), Path(dst).resolve()) for src, dst in converter.calls],
                [(source.resolve(), target.resolve())],
            )

    def test_work_media_access_rejects_paths_outside_data_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            works_dir = root / "works"
            works_dir.mkdir()
            outside = root / "outside.wav"
            outside.write_bytes(b"outside")
            repo = ListRepository(root / "works.json")
            repo.add({"id": "work-1", "title": "T", "output_path": str(outside)})
            service = MediaService(repo, _FakeExportFfmpeg())

            with patch("application.media_service.config.WORKS_DIR", works_dir):
                self.assertIsNone(service.stem_path("work-1", "output"))
                self.assertEqual(service.data_uri("work-1", "output"), "")

    def test_plain_txt_auto_split_snaps_to_silence_and_preserves_roles(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "voice.wav"
            source.write_bytes(b"audio")
            service, repo, ffmpeg = self.make_service(root)
            repo.add(self.project(source))

            result = service.split_clip_by_lyrics(
                "project-1",
                "track-1",
                "clip-1",
                "第一句\n第二句\n第三句",
                {
                    "padding": 0,
                    "min_clip": 0.2,
                    "auto_silence": True,
                    "threshold_db": -42,
                    "min_silence": 0.3,
                },
            )

            self.assertTrue(result["ok"])
            self.assertEqual(result["timing"], "auto")
            self.assertEqual([clip["start"] for clip in result["clips"]], [5.0, 8.0, 11.0])
            self.assertEqual([clip["end"] for clip in result["clips"]], [8.0, 11.0, 14.0])
            self.assertEqual(
                [clip["metadata"]["lyric_text"] for clip in result["clips"]],
                ["第一句", "第二句", "第三句"],
            )
            self.assertTrue(all(clip["metadata"]["lyric_timing"] == "auto" for clip in result["clips"]))
            self.assertEqual(ffmpeg.detect_call[1]["start"], 2.0)
            self.assertEqual(ffmpeg.detect_call[1]["end"], 11.0)

            reopened = service.get("project-1")
            self.assertEqual([role["id"] for role in reopened["roles"]], ["role-a", "role-b"])
            self.assertEqual(reopened["metadata"]["timeline_template_id"], "duet")
            self.assertEqual(reopened["tracks"][0]["metadata"]["role_id"], "role-a")

    def test_separate_clip_supports_pymss_and_optional_harmony(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "voice.wav"
            source.write_bytes(b"audio")
            service, repo, _ = self.make_service(root)
            repo.add(self.project(source))
            service._audio = _FakeAudio()
            service._uvr = _FakeUvr(root)
            service._pymss = _FakePymss()

            with (
                patch("application.audio_editor_service.config.EDITOR_DIR", root / "editor"),
                patch("application.audio_editor_service.config.pymss_model_ready", return_value=True),
            ):
                result = service.separate_clip_vocals(
                    "project-1",
                    "track-1",
                    "clip-1",
                    {
                        "engine": "pymss",
                        "pymss_model": "voc.ckpt",
                        "harmony_removal_enabled": True,
                        "harmony_model": "bve.pth",
                    },
                )

            self.assertTrue(result["ok"])
            self.assertEqual(result["engine"], "pymss")
            self.assertTrue(result["harmony_removed"])
            self.assertEqual(
                [call[2] for call in service._pymss.calls],
                ["vocal_separation", "harmony_removal"],
            )
            vocal_track = result["tracks"][0]
            self.assertIn("PyMSS", vocal_track["name"])
            self.assertIn("去和声", vocal_track["name"])
            self.assertEqual(vocal_track["clips"][0]["metadata"]["harmony_model"], "bve.pth")

    def test_separate_clip_exposes_generic_pymss_multistem_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "song.wav"
            source.write_bytes(b"audio")
            service, repo, _ = self.make_service(root)
            repo.add(self.project(source))
            service._audio = _FakeAudio()
            service._uvr = _FakeUvr(root)
            service._pymss = _FakePymss()

            with (
                patch("application.audio_editor_service.config.EDITOR_DIR", root / "editor"),
                patch("application.audio_editor_service.config.pymss_model_ready", return_value=True),
            ):
                result = service.separate_clip_vocals(
                    "project-1",
                    "track-1",
                    "clip-1",
                    {"engine": "pymss", "pymss_model": "four-stem.ckpt", "pymss_purpose": "generic"},
                )

            self.assertTrue(result["ok"])
            self.assertEqual(service._pymss.calls[0][2], "generic")
            self.assertEqual([track["name"].split(" - ", 1)[0] for track in result["tracks"]], ["drums · PyMSS", "bass · PyMSS"])

    def test_remove_project_deletes_project_files_and_owned_cache(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            editor_root = root / "editor"
            cache_root = editor_root / "cache"
            project_dir = editor_root / "project-1"
            nested_file = project_dir / "media" / "voice.wav"
            nested_file.parent.mkdir(parents=True)
            nested_file.write_bytes(b"audio")
            cache_root.mkdir(parents=True)
            owned_cache = cache_root / "project-1_render.wav"
            # 另一个仍存在的工程的缓存（内容哈希命名，靠归属索引识别）。
            kept_project = root / "kept.wav"
            kept_project.write_bytes(b"kept")
            shared_cache = cache_root / "bus_track_000_ffffffffffffffffffffffff.wav"
            owned_bus = cache_root / "bus_track_000_aaaaaaaaaaaaaaaaaaaaaaaa.wav"
            (cache_root / "cache-owners.json").write_text(
                json.dumps(
                    {
                        shared_cache.name: "project-2",
                        owned_bus.name: "project-1",
                        owned_bus.name + ".juce-request.json": "project-1",
                    }
                ),
                encoding="utf-8",
            )
            shared_cache.write_bytes(b"other")
            owned_bus.write_bytes(b"owned-bus")
            (cache_root / (owned_bus.name + ".juce-request.json")).write_bytes(b"{}")
            outside = root / "original.wav"
            outside.write_bytes(b"original")
            service, repo, _ = self.make_service(root)
            repo.add(self.project(outside))
            kept = self.project(kept_project)
            kept["id"] = "project-2"
            repo.add(kept)

            with (
                patch("application.audio_editor_service.config.EDITOR_DIR", editor_root),
                patch("application.audio_editor_service.config.EDITOR_CACHE_DIR", cache_root),
            ):
                removed = service.remove("project-1")

            self.assertTrue(removed)
            self.assertIsNone(repo.get("project-1"))
            self.assertFalse(project_dir.exists())
            self.assertFalse(owned_cache.exists())
            self.assertFalse(owned_bus.exists())
            self.assertTrue(shared_cache.exists())
            self.assertTrue(outside.exists())

    def test_ai_enhance_clip_uses_original_song_reference_and_keeps_timeline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "converted.wav"
            reference = root / "original.wav"
            source.write_bytes(b"converted")
            reference.write_bytes(b"original")
            service, repo, _ = self.make_service(root)
            project = self.project(source)
            project["tracks"][0]["clips"][0]["effects"] = [
                {"id": "gain", "type": "gain", "enabled": True, "params": {"gain_db": 2}}
            ]
            repo.add(project)
            service._audio = _FakeAudio()
            enhancement = _FakeEnhancement()
            service._vocal_enhancement = enhancement

            with patch("application.audio_editor_service.config.EDITOR_DIR", root / "editor"):
                result = service.enhance_clip(
                    "project-1",
                    "track-1",
                    "clip-1",
                    str(reference),
                    {"level": "advanced", "pitch_correction": 0.7},
                )

            self.assertTrue(result["ok"])
            clip = result["clip"]
            self.assertEqual((clip["start"], clip["end"], clip["offset"]), (5.0, 14.0, 0.0))
            self.assertEqual(clip["effects"][0]["id"], "gain")
            self.assertTrue(Path(clip["file"]).is_file())
            self.assertTrue(clip["metadata"]["ai_enhanced"])
            self.assertEqual(clip["metadata"]["ai_enhancement_reference"], str(reference))
            self.assertEqual(enhancement.calls[0][2]["reference"].read_bytes(), b"original")
            self.assertTrue(repo.get("project-1")["history"])

    def test_remove_last_project_clears_shared_editor_cache(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            editor_root = root / "editor"
            cache_root = editor_root / "cache"
            project_dir = editor_root / "project-1"
            project_dir.mkdir(parents=True)
            cache_root.mkdir(parents=True)
            (cache_root / "aud_shared.mp3").write_bytes(b"shared")
            (cache_root / "wf_shared.wav").write_bytes(b"waveform")
            # 内容哈希命名的效果总线：文件名里没有工程 ID，删除最后一个工程时也必须清掉。
            (cache_root / "bus_track_fx_0123456789abcdef01234567_busfx00.wav").write_bytes(b"bus")
            (cache_root / "bus_track_fx_0123456789abcdef01234567_busfx00.wav.juce-request.json").write_bytes(b"{}")
            source = root / "source.wav"
            source.write_bytes(b"audio")
            service, repo, _ = self.make_service(root)
            repo.add(self.project(source))

            with (
                patch("application.audio_editor_service.config.EDITOR_DIR", editor_root),
                patch("application.audio_editor_service.config.EDITOR_CACHE_DIR", cache_root),
            ):
                self.assertTrue(service.remove("project-1"))

            self.assertFalse(project_dir.exists())
            self.assertFalse(any(cache_root.iterdir()))

    def test_waveform_prefers_rendered_clip_audio_for_stretch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "voice.wav"
            source.write_bytes(b"audio")
            service, repo, _ = self.make_service(root)
            audio = _FakeAudio()
            service._audio = audio
            project = self.project(source)
            project["tracks"][0]["clips"][0]["time_stretch"] = 2.0
            repo.add(project)

            calls: list[tuple[Path, int, float, float | None]] = []

            def fake_compute(src: Path, bins: int, offset: float = 0.0, duration: float | None = None):
                calls.append((Path(src), bins, offset, duration))
                return [0.25, 0.75]

            service._compute_waveform = fake_compute  # type: ignore[method-assign]

            with patch("application.audio_editor_service.config.EDITOR_CACHE_DIR", root / "cache"):
                result = service.waveform("project-1", "clip-1", bins=32)

            self.assertTrue(result["ok"])
            self.assertEqual(result["peaks"], [0.25, 0.75])
            self.assertTrue(calls)
            self.assertEqual(calls[0][0].parent, root / "cache")
            self.assertNotEqual(calls[0][0].name, source.name)
            self.assertEqual((calls[0][1], calls[0][2], calls[0][3]), (32, 0.0, None))
            self.assertEqual(audio.rendered_project["tracks"][0]["clips"][0]["time_stretch"], 2.0)
            self.assertEqual(audio.rendered_project["tracks"][0]["clips"][0]["start"], 0.0)
            self.assertEqual(audio.rendered_project["tracks"][0]["clips"][0]["end"], 9.0)

    def test_list_removes_orphan_editor_project_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            editor_root = root / "editor"
            cache_root = editor_root / "cache"
            orphan = editor_root / "edt_orphan"
            orphan.mkdir(parents=True)
            (orphan / "media.wav").write_bytes(b"orphan")
            cache_root.mkdir(parents=True)
            service, _, _ = self.make_service(root)

            with (
                patch("application.audio_editor_service.config.EDITOR_DIR", editor_root),
                patch("application.audio_editor_service.config.EDITOR_CACHE_DIR", cache_root),
            ):
                self.assertEqual(service.list(), [])

            self.assertFalse(orphan.exists())

    def test_remove_project_keeps_record_when_file_cleanup_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            editor_root = root / "editor"
            cache_root = editor_root / "cache"
            project_dir = editor_root / "project-1"
            project_dir.mkdir(parents=True)
            source = root / "source.wav"
            source.write_bytes(b"audio")
            service, repo, _ = self.make_service(root)
            repo.add(self.project(source))

            with (
                patch("application.audio_editor_service.config.EDITOR_DIR", editor_root),
                patch("application.audio_editor_service.config.EDITOR_CACHE_DIR", cache_root),
                patch(
                    "application.audio_editor_service.shutil.rmtree",
                    side_effect=PermissionError("in use"),
                ),
            ):
                removed = service.remove("project-1")

            self.assertFalse(removed)
            self.assertIsNotNone(repo.get("project-1"))
            self.assertTrue(project_dir.exists())

    def test_remove_project_rejects_path_traversal_id(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            editor_root = root / "editor"
            editor_root.mkdir()
            outside = root / "keep.txt"
            outside.write_text("keep", encoding="utf-8")
            service, repo, _ = self.make_service(root)
            project = self.project(outside)
            project["id"] = ".."
            repo.add(project)

            with (
                patch("application.audio_editor_service.config.EDITOR_DIR", editor_root),
                patch(
                    "application.audio_editor_service.config.EDITOR_CACHE_DIR",
                    editor_root / "cache",
                ),
            ):
                removed = service.remove("..")

            self.assertFalse(removed)
            self.assertIsNotNone(repo.get(".."))
            self.assertTrue(outside.exists())

    def test_lrc_parser_remains_timestamp_compatible(self) -> None:
        lines = AudioEditorService._parse_lyric_lines(
            "[00:01.25]第一句\n[00:03.50]第二句"
        )
        self.assertEqual(
            lines,
            [
                {"time": 1.25, "text": "第一句"},
                {"time": 3.5, "text": "第二句"},
            ],
        )

    def test_editor_project_schema_serializes_roles(self) -> None:
        project = EditorProject(
            id="project",
            title="Roles",
            tracks=[],
            duration=1.0,
            roles=[{"id": "lead", "name": "主唱", "color": "#4f8cff"}],
        ).to_dict()
        self.assertEqual(project["roles"][0]["id"], "lead")

    def test_clean_preserves_distinct_track_and_role_effect_racks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "voice.wav"
            source.write_bytes(b"audio")
            project = self.project(source)
            project["tracks"][0]["effects"] = [
                {"id": "track-fx", "type": "compressor", "params": {"ratio": 3}}
            ]
            project["roles"][0]["effects"] = [
                {"id": "role-fx", "type": "reverb", "params": {"wet_level": 0.2}}
            ]

            cleaned = AudioEditorService._clean(project)

            self.assertEqual(cleaned["tracks"][0]["effects"][0]["id"], "track-fx")
            self.assertEqual(cleaned["roles"][0]["effects"][0]["id"], "role-fx")
            self.assertEqual(cleaned["tracks"][0]["clips"][0]["effects"], [])

    def test_plugin_state_sync_keeps_session_open_and_deduplicates_updates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "voice.wav"
            source.write_bytes(b"audio")
            service, repo, _ = self.make_service(root)
            project = self.project(source)
            project["tracks"][0]["clips"][0]["effects"] = [
                {
                    "id": "effect-1",
                    "type": "plugin",
                    "enabled": True,
                    "params": {"path": "test.vst3"},
                }
            ]
            repo.add(project)
            host = _FakePluginHost()
            service._plugin_host = host
            service._plugin_sessions = {
                "session-1": {
                    "project_id": "project-1",
                    "track_id": "track-1",
                    "clip_id": "clip-1",
                    "effect_id": "effect-1",
                }
            }

            first = service.sync_effect_plugin_editor(
                "session-1",
                {"playing": True, "position_seconds": 6.25},
            )
            self.assertIn("project", first)
            params = first["project"]["tracks"][0]["clips"][0]["effects"][0]["params"]
            self.assertEqual(params["parameters"], {"mix": 0.75})
            self.assertIn("session-1", service._plugin_sessions)
            self.assertEqual(host.transport["timeline_start"], 5.0)
            self.assertEqual(host.transport["timeline_end"], 14.0)
            self.assertTrue(host.transport["audible"])

            second = service.sync_effect_plugin_editor("session-1")
            self.assertNotIn("project", second)

            host.closed = True
            closed = service.sync_effect_plugin_editor("session-1")
            self.assertTrue(closed["closed"])
            self.assertNotIn("session-1", service._plugin_sessions)

    def test_plugin_state_sync_updates_role_effect_scope(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "voice.wav"
            source.write_bytes(b"audio")
            service, repo, _ = self.make_service(root)
            project = self.project(source)
            project["roles"][0]["effects"] = [
                {
                    "id": "role-plugin",
                    "type": "plugin",
                    "enabled": True,
                    "params": {"path": "role.vst3"},
                }
            ]
            repo.add(project)
            host = _FakePluginHost()
            service._plugin_host = host
            service._plugin_sessions = {
                "role-session": {
                    "project_id": "project-1",
                    "track_id": "track-1",
                    "clip_id": "clip-1",
                    "effect_id": "role-plugin",
                    "effect_scope": "role",
                    "role_id": "role-a",
                }
            }

            result = service.sync_effect_plugin_editor("role-session", {"playing": False})

            params = result["project"]["roles"][0]["effects"][0]["params"]
            self.assertEqual(params["parameters"], {"mix": 0.75})
            self.assertNotIn("timeline_start", host.transport)

    def test_plugin_monitor_renders_only_effects_before_target(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "voice.wav"
            source.write_bytes(b"audio")
            service, _, _ = self.make_service(root)
            audio = _FakeAudio()
            service._audio = audio
            project = self.project(source)
            track = project["tracks"][0]
            clip = track["clips"][0]
            clip["effects"] = [
                {"id": "gain-1", "type": "gain", "enabled": True, "params": {"gain_db": 2}},
                {"id": "plugin-1", "type": "plugin", "enabled": True, "params": {"path": "test.vst3"}},
                {"id": "limit-1", "type": "limiter", "enabled": True, "params": {}},
            ]

            with patch(
                "application.audio_editor_service.config.EDITOR_CACHE_DIR",
                root / "cache",
            ):
                monitor = service._prepare_plugin_monitor(
                    project,
                    {**track, "id": "stale-track-reference"},
                    clip,
                    "plugin-1",
                )

            self.assertTrue(Path(monitor["input"]).exists())
            self.assertTrue(Path(monitor["bed_input"]).exists())
            self.assertEqual(monitor["timeline_start"], 5.0)
            self.assertEqual(monitor["timeline_end"], 14.0)
            self.assertEqual(monitor["project_duration"], 14.0)
            self.assertEqual(monitor["block_size"], 128)
            self.assertEqual([effect["id"] for effect in audio.monitor_effects], ["gain-1"])
            self.assertEqual(audio.rendered_project["tracks"][0]["clips"], [])

    def test_track_plugin_monitor_renders_track_bus_before_target(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "voice.wav"
            other = root / "other.wav"
            source.write_bytes(b"audio")
            other.write_bytes(b"other")
            service, _, _ = self.make_service(root)
            audio = _FakeAudio()
            service._audio = audio
            project = self.project(source)
            track = project["tracks"][0]
            track["effects"] = [
                {"id": "gain-1", "type": "gain", "enabled": True, "params": {"gain_db": 2}},
                {"id": "plugin-1", "type": "plugin", "enabled": True, "params": {"path": "test.vst3"}},
                {"id": "limit-1", "type": "limiter", "enabled": True, "params": {}},
            ]
            project["tracks"].append(
                {
                    "id": "track-2",
                    "name": "伴奏轨道",
                    "type": "instrument",
                    "locked": False,
                    "mute": False,
                    "volume": 1.0,
                    "metadata": {"template_id": "duet", "role_id": "role-b"},
                    "clips": [
                        {
                            "id": "clip-2",
                            "name": "伴奏",
                            "start": 0.0,
                            "end": 4.0,
                            "offset": 0.0,
                            "volume": 1.0,
                            "mute": False,
                            "file": str(other),
                            "effects": [],
                            "locked": False,
                            "fade_in": 0.0,
                            "fade_out": 0.0,
                            "metadata": {"role_id": "role-b"},
                        }
                    ],
                }
            )

            with patch(
                "application.audio_editor_service.config.EDITOR_CACHE_DIR",
                root / "cache",
            ):
                monitor = service._prepare_track_plugin_monitor(project, track, "plugin-1")

            self.assertNotIn("error", monitor)
            self.assertTrue(Path(monitor["input"]).exists())
            self.assertEqual(monitor["timeline_start"], 5.0)
            self.assertEqual(monitor["timeline_end"], 14.0)
            self.assertEqual(monitor["project_duration"], 14.0)
            monitor_project = audio.rendered_projects[0]
            self.assertEqual(
                [effect["id"] for effect in monitor_project["tracks"][0]["effects"]],
                ["gain-1"],
            )
            self.assertEqual(
                [
                    (clip["start"], clip["end"])
                    for clip in monitor_project["tracks"][0]["clips"]
                ],
                [(0.0, 9.0)],
            )
            bed_project = audio.rendered_projects[1]
            self.assertEqual([item["id"] for item in bed_project["tracks"]], ["track-2"])

    def test_role_plugin_monitor_keeps_role_bus_and_excludes_it_from_bed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "voice.wav"
            other = root / "other.wav"
            source.write_bytes(b"audio")
            other.write_bytes(b"other")
            service, _, _ = self.make_service(root)
            audio = _FakeAudio()
            service._audio = audio
            project = self.project(source)
            project["roles"][0]["effects"] = [
                {"id": "gain-1", "type": "gain", "enabled": True, "params": {"gain_db": 1}},
                {"id": "plugin-1", "type": "plugin", "enabled": True, "params": {"path": "test.vst3"}},
            ]
            project["roles"][0]["pitch"] = 2
            project["tracks"].append(
                {
                    "id": "track-2",
                    "name": "角色 B 轨",
                    "type": "vocal",
                    "locked": False,
                    "mute": False,
                    "volume": 1.0,
                    "metadata": {"template_id": "duet", "role_id": "role-b"},
                    "clips": [
                        {
                            "id": "clip-2",
                            "name": "和声",
                            "start": 0.0,
                            "end": 4.0,
                            "offset": 0.0,
                            "volume": 1.0,
                            "mute": False,
                            "file": str(other),
                            "effects": [],
                            "locked": False,
                            "fade_in": 0.0,
                            "fade_out": 0.0,
                            "metadata": {"role_id": "role-b"},
                        }
                    ],
                }
            )

            with patch(
                "application.audio_editor_service.config.EDITOR_CACHE_DIR",
                root / "cache",
            ):
                monitor = service._prepare_role_plugin_monitor(
                    project, project["roles"][0], "plugin-1"
                )

            self.assertNotIn("error", monitor)
            self.assertTrue(Path(monitor["input"]).exists())
            self.assertEqual(monitor["timeline_start"], 5.0)
            self.assertEqual(monitor["timeline_end"], 14.0)
            monitor_project = audio.rendered_projects[0]
            self.assertEqual(
                [effect["id"] for effect in monitor_project["roles"][0]["effects"]],
                ["gain-1"],
            )
            self.assertEqual(monitor_project["roles"][0]["pitch"], 0)
            self.assertEqual(
                [track["effects"] for track in monitor_project["tracks"]],
                [[]],
            )
            self.assertEqual(
                [
                    (clip["start"], clip["end"])
                    for clip in monitor_project["tracks"][0]["clips"]
                ],
                [(0.0, 9.0)],
            )
            bed_project = audio.rendered_projects[1]
            self.assertEqual(
                [track["id"] for track in bed_project["tracks"]],
                ["track-1", "track-2"],
            )
            self.assertEqual(
                [clip["id"] for clip in bed_project["tracks"][0]["clips"]],
                [],
            )
            self.assertEqual(
                [clip["id"] for clip in bed_project["tracks"][1]["clips"]],
                ["clip-2"],
            )

    def test_open_plugin_editor_reports_why_monitor_audio_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "voice.wav"
            source.write_bytes(b"audio")
            service, repo, _ = self.make_service(root)
            service._audio = _FakeAudio()
            host = _FakePluginHost()
            service._plugin_host = host
            service._plugin_sessions = {}
            project = self.project(source)
            track = project["tracks"][0]
            track["mute"] = True
            track["effects"] = [
                {"id": "plugin-1", "type": "plugin", "enabled": True, "params": {"path": "test.vst3"}}
            ]
            repo.add(project)

            with patch(
                "application.audio_editor_service.config.EDITOR_CACHE_DIR",
                root / "cache",
            ):
                result = service.open_effect_plugin_editor(
                    "project-1", "track-1", "", "plugin-1", "", "track", ""
                )

            self.assertTrue(result["ok"])
            self.assertFalse(result["monitor_ready"])
            self.assertEqual(host.monitor, {})
            self.assertIn("静音", result["monitor_reason"])

    def test_merge_clips_renders_timeline_and_replaces_sources(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            first_source = root / "first.wav"
            second_source = root / "second.wav"
            first_source.write_bytes(b"first")
            second_source.write_bytes(b"second")
            service, repo, _ = self.make_service(root)
            audio = _FakeAudio()
            service._audio = audio
            service._project_dir = lambda _project_id: root / "editor-project"
            project = self.project(first_source)
            first = project["tracks"][0]["clips"][0]
            first["end"] = 8.0
            first["volume"] = 0.7
            first["effects"] = [
                {"id": "gain-1", "type": "gain", "enabled": True, "params": {"gain_db": 2}}
            ]
            second = {
                **first,
                "id": "clip-2",
                "name": "和声",
                "start": 8.25,
                "end": 11.0,
                "offset": 0.5,
                "file": str(second_source),
                "volume": 1.1,
                "effects": [],
                "metadata": {"role_id": "role-b"},
            }
            project["tracks"][0]["clips"].append(second)
            repo.add(project)

            result = service.merge_clips(
                "project-1",
                "track-1",
                ["clip-1", "clip-2"],
            )

            self.assertTrue(result["ok"])
            self.assertEqual(len(result["project"]["tracks"][0]["clips"]), 1)
            merged = result["clip"]
            self.assertEqual((merged["start"], merged["end"], merged["offset"]), (5.0, 11.0, 0.0))
            self.assertEqual(merged["effects"], [])
            self.assertEqual(merged["metadata"]["merged_clip_ids"], ["clip-1", "clip-2"])
            self.assertNotIn("role_id", merged["metadata"])
            self.assertTrue(Path(merged["file"]).exists())
            self.assertEqual(audio.rendered_project["tracks"][0]["volume"], 1.0)
            self.assertEqual(
                [(item["start"], item["end"]) for item in audio.rendered_project["tracks"][0]["clips"]],
                [(0.0, 3.0), (3.25, 6.0)],
            )

    def test_import_rate_detection_preserves_wav_sample_rate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "source.wav"
            with wave.open(str(path), "wb") as stream:
                stream.setnchannels(1)
                stream.setsampwidth(2)
                stream.setframerate(48000)
                stream.writeframes(b"\x00\x00" * 16)
            self.assertEqual(AudioEditorService._detect_sample_rate(path), 48000)

    def test_vst3_directory_scan_is_recursive_and_sorted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "VST3"
            (root / "Nested" / "B.vst3" / "Contents").mkdir(parents=True)
            (root / "FabFilter").mkdir(parents=True)
            (root / "FabFilter" / "A.vst3").write_bytes(b"plugin")
            service = PluginService(SettingsStore(Path(td) / "settings.json"))
            result = service.scan_effect_plugin_directory(str(root))
            self.assertEqual([item["name"] for item in result], ["A", "B"])
            self.assertEqual([item["collection"] for item in result], ["FabFilter", "Nested"])


if __name__ == "__main__":
    unittest.main()
