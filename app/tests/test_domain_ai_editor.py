"""AI 编辑器领域层单测：命令、效果参数、厂商目录。"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from domain.ai_editor_commands import (  # noqa: E402
    EditorCommandError,
    apply_editor_command,
    apply_editor_commands,
    effects_payload,
    project_outline,
    slice_envelope,
)
from domain.ai_providers import (  # noqa: E402
    absolute_balance_url,
    balance_endpoint,
    normalize_connection,
    provider_by_id,
)
from domain.audio_effect_catalog import (  # noqa: E402
    catalog_payload,
    normalize_effect_params,
)


def make_project() -> dict:
    return {
        "id": "edt_1",
        "title": "测试工程",
        "duration": 12.0,
        "sample_rate": 44100,
        "metadata": {},
        "roles": [
            {"id": "role_a", "name": "主唱", "color": "#4f8cff", "effects": []},
            {"id": "role_b", "name": "和声", "color": "#ff7aa8", "effects": []},
        ],
        "tracks": [
            {
                "id": "trk_1",
                "name": "人声",
                "type": "vocal",
                "volume": 1.0,
                "mute": False,
                "locked": False,
                "effects": [],
                "metadata": {"role_id": "role_a"},
                "clips": [
                    {
                        "id": "clp_1",
                        "name": "A",
                        "start": 1.0,
                        "end": 9.0,
                        "offset": 0.0,
                        "volume": 1.0,
                        "mute": False,
                        "locked": False,
                        "fade_in": 0.0,
                        "fade_out": 0.0,
                        "channel": "stereo",
                        "time_stretch": 1.0,
                        "file": r"C:\audio\a.wav",
                        "effects": [],
                        "volume_envelope": [
                            {"time": 0.0, "volume": 0.5},
                            {"time": 8.0, "volume": 1.5},
                        ],
                        "metadata": {"role_id": "role_a"},
                    }
                ],
            }
        ],
    }


def test_effect_catalog_has_ranges_and_plugin_placeholder() -> None:
    payload = {item["type"]: item for item in catalog_payload()}
    assert {"reverb", "compressor", "eq", "limiter", "gain", "plugin"} <= set(payload)
    compressor = payload["compressor"]
    threshold = next(item for item in compressor["controls"] if item["key"] == "threshold_db")
    assert threshold["min"] <= -60 and threshold["max"] >= 0
    assert payload["plugin"]["defaults"] == {"path": "", "parameters": {}}


def test_effect_params_are_clamped_to_catalog() -> None:
    params = normalize_effect_params("compressor", {"threshold_db": -999, "ratio": 999, "release_ms": 120})
    assert params["threshold_db"] == -60
    assert params["ratio"] == 20
    assert params["release_ms"] == 120


def test_update_clip_changes_fields_and_duration() -> None:
    project = make_project()
    result = apply_editor_command(
        project,
        {
            "action": "update_clip",
            "clip_id": "clp_1",
            "volume": 0.6,
            "fade_in": 1.2,
            "fade_out": 2.0,
            "end": 10.0,
        },
    )
    assert result["ok"]
    clip = project["tracks"][0]["clips"][0]
    assert clip["volume"] == 0.6
    assert clip["fade_in"] == 1.2
    assert clip["fade_out"] == 2.0
    assert project["duration"] == 10.0


def test_locked_clip_rejects_edits_and_batch_rolls_back() -> None:
    project = make_project()
    project["tracks"][0]["clips"][0]["locked"] = True
    before = copy.deepcopy(project)
    with pytest.raises(EditorCommandError) as exc:
        apply_editor_commands(
            project,
            [
                {"action": "update_track", "track_id": "trk_1", "volume": 0.5},
                {"action": "update_clip", "clip_id": "clp_1", "volume": 0.2},
            ],
        )
    assert "锁定" in str(exc.value)
    assert project == before


def test_split_clip_keeps_offsets_and_slices_envelope() -> None:
    project = make_project()
    clip = project["tracks"][0]["clips"][0]
    clip["offset"] = 2.0
    result = apply_editor_command(
        project, {"action": "split_clip", "clip_id": "clp_1", "at": 5.0}
    )
    left = project["tracks"][0]["clips"][0]
    right = project["tracks"][0]["clips"][1]
    assert result["new_clip_id"] == right["id"]
    assert left["end"] == 5.0
    assert right["start"] == 5.0 and right["end"] == 9.0
    assert right["offset"] == 6.0
    assert left["volume_envelope"][0]["time"] == 0
    assert right["volume_envelope"][0]["volume"] == pytest.approx(
        slice_envelope(clip["volume_envelope"], 8.0, 4.0, 8.0)[0]["volume"]
    )
    assert right["metadata"]["split_parent"] == "clp_1"


def test_move_clip_across_track() -> None:
    project = make_project()
    project["tracks"].append(
        {
            "id": "trk_2",
            "name": "伴奏",
            "type": "bgm",
            "volume": 1.0,
            "locked": False,
            "effects": [],
            "clips": [],
            "metadata": {},
        }
    )
    apply_editor_command(
        project,
        {"action": "move_clip", "clip_id": "clp_1", "track_id": "trk_2", "start": 3.5},
    )
    assert project["tracks"][0]["clips"] == []
    moved = project["tracks"][1]["clips"][0]
    assert moved["start"] == 3.5
    assert moved["end"] == pytest.approx(11.5)


def test_add_vst3_effect_remains_editable_node() -> None:
    project = make_project()
    added = apply_editor_command(
        project,
        {
            "action": "add_effect",
            "scope": "clip",
            "target_id": "clp_1",
            "type": "vst3",
            "name": "Pro-Q 3",
            "params": {
                "path": r"C:\Program Files\Common Files\VST3\Pro-Q 3.vst3",
                "plugin_name": "Pro-Q 3",
                "parameters": {"0": 0.4, "1": 0.6},
            },
        },
    )
    effect_id = added["effect_id"]
    effect = project["tracks"][0]["clips"][0]["effects"][0]
    assert effect["type"] == "plugin"
    assert effect["params"]["path"].endswith("Pro-Q 3.vst3")
    assert effect["params"]["parameters"] == {"0": 0.4, "1": 0.6}

    apply_editor_command(
        project,
        {
            "action": "update_effect",
            "effect_id": effect_id,
            "params": {"parameters": {"0": 0.2}},
        },
    )
    updated = project["tracks"][0]["clips"][0]["effects"][0]
    assert updated["params"]["parameters"] == {"0": 0.2, "1": 0.6}
    listed = effects_payload(project)
    assert listed[0]["id"] == effect_id
    assert listed[0]["plugin_path"].endswith("Pro-Q 3.vst3")


def test_vst3_effect_requires_path() -> None:
    project = make_project()
    with pytest.raises(EditorCommandError) as exc:
        apply_editor_command(
            project,
            {"action": "add_effect", "scope": "clip", "target_id": "clp_1", "type": "plugin"},
        )
    assert "path" in str(exc.value)


def test_locked_clip_rejects_effect_edits() -> None:
    project = make_project()
    added = apply_editor_command(
        project,
        {
            "action": "add_effect",
            "scope": "clip",
            "target_id": "clp_1",
            "type": "compressor",
        },
    )
    project["tracks"][0]["clips"][0]["locked"] = True
    with pytest.raises(EditorCommandError) as exc:
        apply_editor_command(
            project,
            {"action": "update_effect", "effect_id": added["effect_id"], "params": {"ratio": 4}},
        )
    assert "锁定" in str(exc.value)


def test_assign_and_delete_role_clears_references() -> None:
    project = make_project()
    apply_editor_command(
        project,
        {"action": "assign_role", "scope": "clip", "target_id": "clp_1", "role_id": "role_b"},
    )
    assert project["tracks"][0]["clips"][0]["metadata"]["role_id"] == "role_b"
    apply_editor_command(project, {"action": "delete_role", "role_id": "role_b"})
    assert project["tracks"][0]["clips"][0]["metadata"].get("role_id") is None
    assert len(project["roles"]) == 1


def test_delete_last_role_is_rejected() -> None:
    project = make_project()
    project["roles"] = [project["roles"][0]]
    with pytest.raises(EditorCommandError) as exc:
        apply_editor_command(project, {"action": "delete_role", "role_id": "role_a"})
    assert "至少保留" in str(exc.value)


def test_update_role_volume_is_clamped_and_exported() -> None:
    project = make_project()
    apply_editor_command(project, {"action": "update_role", "role_id": "role_a", "volume": 0.35})
    assert project["roles"][0]["volume"] == 0.35
    apply_editor_command(project, {"action": "update_role", "role_id": "role_a", "volume": 9})
    assert project["roles"][0]["volume"] == 2.0
    added = apply_editor_command(project, {"action": "add_role", "name": "新角色"})
    role = next(item for item in project["roles"] if item["id"] == added["role_id"])
    assert role["volume"] == 1.0
    outline = project_outline(project)
    exported = next(item for item in outline["roles"] if item["id"] == "role_a")
    assert exported["volume"] == 2.0


def test_project_outline_hides_absolute_paths() -> None:
    outline = project_outline(make_project())
    assert outline["tracks"][0]["clips"][0]["file"] == "a.wav"
    assert "C:" not in str(outline)


def test_provider_catalog_and_balance_endpoints() -> None:
    deepseek = provider_by_id("deepseek")
    assert deepseek and deepseek["protocol"] == "openai"
    connection = normalize_connection(
        {"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"}
    )
    assert connection["base_url"] == "https://api.deepseek.com/v1"
    endpoint = balance_endpoint(connection)
    assert endpoint and endpoint["parser"] == "deepseek"
    assert absolute_balance_url(connection, endpoint) == "https://api.deepseek.com/user/balance"

    moonshot = normalize_connection({"provider": "moonshot"})
    endpoint = balance_endpoint(moonshot)
    assert endpoint and absolute_balance_url(moonshot, endpoint).endswith(
        "api.moonshot.cn/v1/users/me/balance"
    )

    custom = normalize_connection(
        {
            "provider": "custom",
            "protocol": "openai",
            "base_url": "https://relay.example.com/v1",
            "balance_url": "https://relay.example.com/api/balance",
            "balance_path": "data.remaining",
        }
    )
    assert custom["balance_url"].endswith("/api/balance")
    endpoint = balance_endpoint(custom)
    assert endpoint and endpoint["parser"] == "generic_path"
    assert endpoint["path"] == "data.remaining"
