"""编辑器整轨/角色重推理：空白检测、目标筛选与批量保存测试。"""

from __future__ import annotations

import copy
import math
import struct
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from application.audio_editor_service import AudioEditorService  # noqa: E402

RATE = 16000


def write_wav(path: Path, samples: list[float], *, rate: int = RATE) -> Path:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(
            b"".join(
                struct.pack("<h", int(max(-1.0, min(1.0, value)) * 32767))
                for value in samples
            )
        )
    return path


def tone(seconds: float, frequency: float = 440.0, amplitude: float = 0.4) -> list[float]:
    count = int(RATE * seconds)
    return [
        amplitude * math.sin(2.0 * math.pi * frequency * index / RATE)
        for index in range(count)
    ]


def silence(seconds: float) -> list[float]:
    return [0.0] * int(RATE * seconds)


class MemoryRepo:
    def __init__(self, project: dict) -> None:
        self.project = project

    def get(self, project_id: str):
        return copy.deepcopy(self.project) if project_id == self.project["id"] else None


def make_project() -> dict:
    return {
        "id": "edt_scope",
        "title": "scope",
        "duration": 10.0,
        "sample_rate": RATE,
        "roles": [
            {"id": "role_a", "name": "主唱", "color": "#4f8cff", "effects": [], "volume": 1.0},
            {"id": "role_b", "name": "和声", "color": "#ff7aa8", "effects": [], "volume": 1.0},
        ],
        "tracks": [
            {
                "id": "trk_a",
                "name": "人声",
                "type": "vocal",
                "volume": 1.0,
                "mute": False,
                "locked": False,
                "effects": [],
                "metadata": {"role_id": "role_a"},
                "clips": [
                    {"id": "c1", "name": "A", "start": 0.0, "end": 2.0, "offset": 0.0, "volume": 1.0, "mute": False, "locked": False, "file": "a.wav", "effects": [], "metadata": {}},
                    {"id": "c2", "name": "B", "start": 2.0, "end": 4.0, "offset": 0.0, "volume": 1.0, "mute": False, "locked": False, "file": "b.wav", "effects": [], "metadata": {}},
                    {"id": "c3", "name": "C", "start": 4.0, "end": 6.0, "offset": 0.0, "volume": 1.0, "mute": True, "locked": False, "file": "c.wav", "effects": [], "metadata": {}},
                    {"id": "c4", "name": "D", "start": 6.0, "end": 6.5, "offset": 0.0, "volume": 1.0, "mute": False, "locked": False, "file": "d.wav", "effects": [], "metadata": {}},
                    {"id": "c5", "name": "E", "start": 6.5, "end": 8.0, "offset": 0.0, "volume": 1.0, "mute": False, "locked": True, "file": "e.wav", "effects": [], "metadata": {}},
                ],
            },
            {
                "id": "trk_b",
                "name": "和声",
                "type": "vocal",
                "volume": 1.0,
                "mute": False,
                "locked": False,
                "effects": [],
                "metadata": {"role_id": "role_b"},
                "clips": [
                    {"id": "c6", "name": "F", "start": 0.0, "end": 2.0, "offset": 0.0, "volume": 1.0, "mute": False, "locked": False, "file": "f.wav", "effects": [], "metadata": {}},
                ],
            },
        ],
    }


def test_audible_bounds_trims_leading_and_trailing_silence(tmp_path: Path) -> None:
    service = object.__new__(AudioEditorService)
    source = write_wav(
        tmp_path / "bounds.wav",
        silence(0.5) + tone(1.0) + silence(0.5),
    )
    bounds = service._audible_bounds(source)
    assert bounds is not None
    start, end = bounds
    assert 0.35 <= start <= 0.6
    assert 1.4 <= end <= 1.65


def test_audible_bounds_returns_none_for_full_silence(tmp_path: Path) -> None:
    service = object.__new__(AudioEditorService)
    source = write_wav(tmp_path / "silent.wav", silence(1.0))
    assert service._audible_bounds(source) is None


def test_rerun_candidates_skip_muted_locked_and_short_clips() -> None:
    service = object.__new__(AudioEditorService)
    project = make_project()
    targets, skipped, error = service._rerun_candidates(project, "track", "trk_a")
    assert error == ""
    assert targets == [("trk_a", "c1"), ("trk_a", "c2")]
    reasons = {item["clip_id"]: item["reason"] for item in skipped}
    assert "静音" in reasons["c3"]
    assert "短于" in reasons["c4"]
    assert "锁定" in reasons["c5"]

    role_targets, role_skipped, role_error = service._rerun_candidates(project, "role", "role_b")
    assert role_error == ""
    assert role_targets == [("trk_b", "c6")]
    assert role_skipped == []

    project["tracks"][0]["mute"] = True
    _, _, muted_error = service._rerun_candidates(project, "track", "trk_a")
    assert "静音" in muted_error


def test_rerun_scope_skips_blank_and_saves_once(tmp_path: Path) -> None:
    project = make_project()
    service = object.__new__(AudioEditorService)
    service._repo = MemoryRepo(project)
    service._rerun_jobs = {}
    service._rerun_jobs_lock = threading.RLock()
    service._project_dir = lambda _project_id: tmp_path  # type: ignore[method-assign]
    save_calls: list[dict] = []

    def fake_save(next_project, push_history=True):  # noqa: ANN001, ANN201
        save_calls.append(copy.deepcopy(next_project))
        return next_project

    def fake_execute(
        project_id,
        track_id,
        clip_id,
        model_id,
        params=None,
        enhance=None,
        progress=None,
        log=None,
        *,
        project=None,
        save=True,
    ):  # noqa: ANN001, ANN003, ANN201
        if clip_id == "c1":
            return {"ok": True, "skipped": True, "reason": "空白时间段", "track_id": track_id, "clip_id": clip_id}
        return {
            "ok": True,
            "project": copy.deepcopy(project),
            "clip": {"id": clip_id},
            "track_id": track_id,
        }

    service.save = fake_save  # type: ignore[method-assign]
    service._execute_rerun_clip = fake_execute  # type: ignore[method-assign]

    started = service.rerun_scope("edt_scope", "track", "trk_a", "model-x")
    assert started["ok"] is True
    job_id = started["job_id"]
    deadline = time.time() + 5
    state = {}
    while time.time() < deadline:
        state = service.rerun_status(job_id) or {}
        if state.get("status") in {"done", "failed"}:
            break
        time.sleep(0.02)

    assert state.get("status") == "done", state
    assert [item["clip_id"] for item in state["clips"]] == ["c2"]
    skipped_ids = [item["clip_id"] for item in state["skipped"]]
    # c3/c4/c5 在筛选阶段就被跳过，c1 在推理阶段检测为空白后追加。
    assert set(skipped_ids) == {"c1", "c3", "c4", "c5"}
    assert skipped_ids[-1] == "c1"
    assert len(save_calls) == 1
    assert state["progress"] == 100
