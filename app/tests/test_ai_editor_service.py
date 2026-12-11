"""AI 编辑器用例层单测（假网关 + 假编辑器，不访问网络）。"""

from __future__ import annotations

import copy
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from application.ai_editor_service import AiEditorService  # noqa: E402
from application.audio_editor_service import AudioEditorService  # noqa: E402
from infrastructure.secret_codec import SecretCodec  # noqa: E402

FAKE_VST3_PATH = str(Path(__file__).resolve())


class MemorySettings:
    def __init__(self) -> None:
        self.data: dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = copy.deepcopy(value)


class MemoryRepo:
    def __init__(self, items: list[dict[str, Any]] | None = None) -> None:
        self.items = copy.deepcopy(items or [])

    def all(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.items)

    def get(self, item_id: str):
        for item in self.items:
            if item.get("id") == item_id:
                return copy.deepcopy(item)
        return None

    def add(self, item: dict[str, Any]) -> dict[str, Any]:
        self.items.insert(0, copy.deepcopy(item))
        return item

    def update(self, item_id: str, item: dict[str, Any]) -> None:
        for index, current in enumerate(self.items):
            if current.get("id") == item_id:
                self.items[index] = copy.deepcopy(item)
                return

    def remove(self, item_id: str) -> None:
        self.items = [item for item in self.items if item.get("id") != item_id]


class FakeEditor:
    def __init__(self, project: dict[str, Any]) -> None:
        self.project = copy.deepcopy(project)
        self.history: list[dict[str, Any]] = []
        self.saved = 0

    def get(self, project_id: str):
        if self.project.get("id") != project_id:
            return None
        return copy.deepcopy(self.project)

    def save(self, project: dict[str, Any], push_history: bool = True, expected_updated_at: str | None = None):
        if expected_updated_at is not None and self.project.get("updated_at") != expected_updated_at:
            return None
        self.saved += 1
        if push_history:
            snapshot = copy.deepcopy(self.project)
            snapshot.pop("history", None)
            snapshot.pop("future", None)
            history = list(self.project.get("history", []))
            history.append(snapshot)
            project["history"] = history[-80:]
        project["duration"] = max(
            [float(clip.get("end") or 0) for track in project.get("tracks", []) for clip in track.get("clips", [])]
            or [0.05]
        )
        self.project = copy.deepcopy(project)
        view = copy.deepcopy(project)
        view.pop("history", None)
        view.pop("future", None)
        return view

    def plugin_host_status(self):
        return {"ok": True, "ready": True, "host_path": "fake"}

    def inspect_effect_plugin(self, path: str):
        return {
            "ok": True,
            "plugin": {
                "name": "FakeVST",
                "manufacturer": "Test",
                "inputs": 2,
                "outputs": 2,
                "parameters": [
                    {
                        "id": "0",
                        "name": "Gain",
                        "value": 0.5,
                        "default": 0.5,
                        "text": "0 dB",
                        "min_text": "-24 dB",
                        "max_text": "+24 dB",
                        "samples": [
                            {"value": 0.0, "text": "-24 dB"},
                            {"value": 0.25, "text": "-12 dB"},
                            {"value": 0.5, "text": "0 dB"},
                            {"value": 0.75, "text": "+12 dB"},
                            {"value": 1.0, "text": "+24 dB"},
                        ],
                        "discrete": False,
                    }
                ],
            },
        }


class FakeGateway:
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []
        self.balance = {
            "ok": True,
            "supported": True,
            "remaining": 42.0,
            "currency": "CNY",
            "fetched_at": "2026-01-01T00:00:00+00:00",
        }

    def chat(self, connection, system, messages, tools, *, max_tokens=4096):
        self.calls.append(
            {
                "connection": connection,
                "messages": copy.deepcopy(messages),
                "tools": [item["name"] for item in tools],
                "system": system,
            }
        )
        if not self.responses:
            return {"text": "完成", "tool_calls": [], "usage": {}}
        return self.responses.pop(0)

    def list_models(self, connection):
        return {"ok": True, "models": [{"id": "fake-model", "label": "Fake"}]}

    def test_connection(self, connection):
        return {"ok": True, "models": [{"id": "fake-model"}], "message": "连接成功"}

    def probe_balance(self, connection):
        return dict(self.balance)


class FakePlugins:
    def auto_scan_effect_plugins(self):
        return [{"name": "FakeVST", "path": r"C:\VST3\FakeVST.vst3", "collection": "Test"}]


def make_project() -> dict[str, Any]:
    return {
        "id": "edt_ai",
        "title": "AI 测试",
        "duration": 8.0,
        "sample_rate": 44100,
        "metadata": {},
        "roles": [{"id": "role_a", "name": "主唱", "color": "#4f8cff", "effects": []}],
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
                        "name": "主歌",
                        "start": 0.0,
                        "end": 8.0,
                        "offset": 0.0,
                        "volume": 1.0,
                        "mute": False,
                        "locked": False,
                        "fade_in": 0.0,
                        "fade_out": 0.0,
                        "channel": "stereo",
                        "time_stretch": 1.0,
                        "file": r"C:\audio\vocal.wav",
                        "effects": [],
                        "volume_envelope": [],
                        "metadata": {"role_id": "role_a"},
                    }
                ],
            }
        ],
    }


def make_service(responses: list[dict[str, Any]]):
    settings = MemorySettings()
    editor = FakeEditor(make_project())
    gateway = FakeGateway(responses)
    service = AiEditorService(
        editor,
        settings,
        gateway,
        SecretCodec(),
        plugins=FakePlugins(),
    )
    service.save_connection(
        {
            "provider": "deepseek",
            "label": "测试连接",
            "api_key": "sk-very-secret",
            "model": "deepseek-chat",
        }
    )
    return service, editor, gateway, settings


def test_connection_key_is_encrypted_and_masked() -> None:
    service, _, _, settings = make_service([])
    status = service.status()
    connection = status["connections"][0]
    assert connection["has_key"] is True
    assert "sk-very-secret" not in str(settings.data)
    assert connection["key_hint"].startswith("sk-v")
    assert status["active"]["connection_id"] == connection["id"]


def test_chat_applies_commands_creates_one_history_entry_and_vst3_node() -> None:
    tool_response = {
        "text": "我来处理。",
        "tool_calls": [
            {
                "id": "call_1",
                "name": "apply_editor_commands",
                "arguments": {
                    "commands": [
                        {"action": "update_track", "track_id": "trk_1", "volume": 0.75},
                        {"action": "update_clip", "clip_id": "clp_1", "fade_in": 1.5, "fade_out": 2.0},
                        {
                            "action": "add_effect",
                            "scope": "track",
                            "target_id": "trk_1",
                            "type": "compressor",
                            "params_json": '{"threshold_db": -20, "ratio": 3}',
                        },
                        {
                            "action": "add_effect",
                            "scope": "clip",
                            "target_id": "clp_1",
                            "type": "plugin",
                            "name": "FakeVST",
                            "params_json": json.dumps(
                                {"path": FAKE_VST3_PATH, "parameters": {"0": 0.6}}
                            ),
                        },
                    ]
                },
            }
        ],
        "usage": {"input_tokens": 100, "output_tokens": 30, "total_tokens": 130},
    }
    final = {
        "text": "已降低人声轨音量、加淡入淡出，并挂上压缩与 FakeVST。",
        "tool_calls": [],
        "usage": {"input_tokens": 200, "output_tokens": 40, "total_tokens": 240},
    }
    service, editor, gateway, settings = make_service([tool_response, final])
    result = service.chat(
        "edt_ai",
        "把人声轨音量降到 0.75，加淡入淡出，再挂一个 FakeVST",
        context={"selection": {"track_id": "trk_1", "clip_id": "clp_1"}},
    )
    assert result["ok"] is True, result
    assert "FakeVST" in result["message"]
    assert len(result["actions"]) == 1
    assert result["actions"][0]["ok"] is True
    project = result["project"]
    assert project is not None
    track = project["tracks"][0]
    assert track["volume"] == 0.75
    clip = track["clips"][0]
    assert clip["fade_in"] == 1.5
    assert clip["fade_out"] == 2.0
    assert [effect["type"] for effect in track["effects"]] == ["compressor"]
    plugin = clip["effects"][0]
    assert plugin["type"] == "plugin"
    assert plugin["params"]["path"] == FAKE_VST3_PATH
    assert plugin["params"]["parameters"] == {"0": 0.6}
    # 一整轮只保存一次（一个可撤销步骤），且历史里保留旧工程。
    assert editor.saved == 1
    assert len(editor.project["history"]) == 1
    assert editor.project["history"][0]["tracks"][0]["volume"] == 1.0
    usage = settings.get("ai_usage", {})
    assert next(iter(usage.values()))["total_tokens"] == 370
    assert "get_editor_state" in gateway.calls[0]["tools"]
    assert "当前模型" in gateway.calls[0]["system"]
    assert gateway.calls[1]["messages"][-1]["role"] == "tool"
    history = service.chat_history("edt_ai", result["session_id"])["messages"]
    assert [item["role"] for item in history] == ["user", "assistant"]
    canonical = service._sessions[result["session_id"]]["messages"]
    assistant_messages = [item for item in canonical if item["role"] == "assistant"]
    assert len(assistant_messages) == 2  # 工具调用回复 + 最终总结，不重复


def test_tool_error_is_returned_to_model_and_no_partial_save() -> None:
    tool_response = {
        "text": "",
        "tool_calls": [
            {
                "id": "call_bad",
                "name": "apply_editor_commands",
                "arguments": {
                    "commands": [{"action": "update_clip", "clip_id": "missing", "volume": 0.1}]
                },
            }
        ],
    }
    final = {"text": "没有找到片段，请先选中它。", "tool_calls": []}
    service, editor, _, _ = make_service([tool_response, final])
    result = service.chat("edt_ai", "把片段音量调低")
    assert result["ok"] is True
    assert result["project"] is None
    assert editor.saved == 0
    assert result["actions"][0]["ok"] is False
    assert "找不到片段" in result["actions"][0]["error"]


def test_inspect_vst3_exposes_parameters() -> None:
    response = {
        "text": "",
        "tool_calls": [
            {
                "id": "call_inspect",
                "name": "inspect_vst3_plugin",
                "arguments": {"path": FAKE_VST3_PATH},
            }
        ],
    }
    final = {"text": "参数已确认。", "tool_calls": []}
    service, _, gateway, _ = make_service([response, final])
    result = service.chat("edt_ai", "看看这个插件有什么参数")
    assert result["ok"] is True
    tool_message = gateway.calls[1]["messages"][-1]
    assert tool_message["role"] == "tool"
    assert "Gain" in tool_message["content"]
    assert "FakeVST" in result["actions"][0]["summary"]


def test_quota_refresh_is_cached() -> None:
    service, _, _, settings = make_service([])
    connection_id = service.status()["connections"][0]["id"]
    result = service.refresh_quota(connection_id)
    assert result["ok"] is True and result["remaining"] == 42.0
    cached = settings.get("ai_quota", {})[connection_id]
    assert cached["remaining"] == 42.0
    assert service.status()["quota"]["remaining"] == 42.0


def test_list_models_updates_connection_and_active_model() -> None:
    service, _, _, _ = make_service([])
    connection_id = service.status()["connections"][0]["id"]
    result = service.list_models(connection_id)
    assert result["ok"] is True
    assert result["connection"]["models"] == ["fake-model"]
    assert result["connection"]["model"] == "fake-model"
    assert result["connection"]["models_source"] == "api"
    assert service.status()["active"]["model"] == "fake-model"


def test_chat_without_connection_returns_clear_error() -> None:
    settings = MemorySettings()
    editor = FakeEditor(make_project())
    service = AiEditorService(editor, settings, FakeGateway([]), SecretCodec())
    result = service.chat("edt_ai", "加混响")
    assert result["ok"] is False
    assert result["code"] == "not_configured"


def test_locked_track_command_is_reported_to_model() -> None:
    tool_response = {
        "text": "",
        "tool_calls": [
            {
                "id": "call_lock",
                "name": "apply_editor_commands",
                "arguments": {
                    "commands": [{"action": "update_track", "track_id": "trk_1", "volume": 0.2}]
                },
            }
        ],
    }
    service, editor, _, _ = make_service([tool_response, {"text": "轨道已锁定。", "tool_calls": []}])
    editor.project["tracks"][0]["locked"] = True
    result = service.chat("edt_ai", "降低音量")
    assert result["ok"] is True
    assert result["actions"][0]["ok"] is False
    assert "锁定" in result["actions"][0]["error"]
    assert editor.saved == 0


def test_cancel_after_tool_call_closes_pending_tool_results() -> None:
    class CancellingGateway(FakeGateway):
        service: AiEditorService | None = None

        def chat(self, connection, system, messages, tools, *, max_tokens=4096):
            response = super().chat(connection, system, messages, tools, max_tokens=max_tokens)
            if self.service is not None:
                self.service.cancel("s-cancel")
            return response

    gateway = CancellingGateway(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_a",
                        "name": "get_editor_state",
                        "arguments": {},
                    },
                    {
                        "id": "call_b",
                        "name": "get_editor_state",
                        "arguments": {},
                    },
                ],
            }
        ]
    )
    settings = MemorySettings()
    editor = FakeEditor(make_project())
    service = AiEditorService(editor, settings, gateway, SecretCodec(), plugins=FakePlugins())
    gateway.service = service
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    result = service.chat("edt_ai", "看一下工程", session_id="s-cancel")
    assert result["ok"] is False
    assert "停止" in result["error"]
    canonical = service._sessions["s-cancel"]["messages"]
    assert canonical[-3]["role"] == "assistant"
    assert len(canonical[-3]["tool_calls"]) == 2
    assert canonical[-2]["role"] == "tool"
    assert canonical[-1]["role"] == "tool"
    assert "停止" in canonical[-1]["content"]


def test_concurrent_manual_edit_aborts_ai_commit() -> None:
    class MutatingGateway(FakeGateway):
        editor: FakeEditor | None = None

        def chat(self, connection, system, messages, tools, *, max_tokens=4096):
            response = super().chat(connection, system, messages, tools, max_tokens=max_tokens)
            if self.editor is not None:
                self.editor.project["title"] = "手动改过的标题"
            return response

    gateway = MutatingGateway(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_race",
                        "name": "apply_editor_commands",
                        "arguments": {
                            "commands": [{"action": "update_track", "track_id": "trk_1", "volume": 0.3}]
                        },
                    }
                ],
            }
        ]
    )
    settings = MemorySettings()
    editor = FakeEditor(make_project())
    service = AiEditorService(editor, settings, gateway, SecretCodec(), plugins=FakePlugins())
    gateway.editor = editor
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    result = service.chat("edt_ai", "降低音量")
    assert result["ok"] is False
    assert "手动修改" in result["error"]
    assert result["project"] is None
    assert editor.project["tracks"][0]["volume"] == 1.0
    assert editor.saved == 0


def test_new_connection_starts_without_model_then_list_fills_it() -> None:
    settings = MemorySettings()
    editor = FakeEditor(make_project())
    service = AiEditorService(editor, settings, FakeGateway([{"text": "完成", "tool_calls": []}]), SecretCodec())
    saved = service.save_connection(
        {"provider": "deepseek", "api_key": "sk-test", "model": "", "models": []}
    )
    connection_id = saved["connection"]["id"]
    assert saved["connection"]["model"] == ""
    listed = service.list_models(connection_id)
    assert listed["connection"]["model"] == "fake-model"
    assert service.status()["active"] == {"connection_id": connection_id, "model": "fake-model"}
    result = service.chat("edt_ai", "读一下工程")
    assert result["ok"] is True


def test_ai_refuses_missing_or_instrument_vst3_before_adding() -> None:
    service, editor, _, _ = make_service(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_missing",
                        "name": "apply_editor_commands",
                        "arguments": {
                            "commands": [
                                {
                                    "action": "add_effect",
                                    "scope": "clip",
                                    "target_id": "clp_1",
                                    "type": "plugin",
                                    "params_json": json.dumps({"path": FAKE_VST3_PATH}),
                                }
                            ]
                        },
                    }
                ],
            },
            {"text": "插件不可用。", "tool_calls": []},
        ]
    )
    editor.inspect_effect_plugin = lambda path: {"ok": False, "error": "插件文件不存在"}
    result = service.chat("edt_ai", "挂上这个插件")
    assert result["ok"] is True
    assert result["actions"][0]["ok"] is False
    assert "检查失败" in result["actions"][0]["error"]
    assert editor.saved == 0

    service, editor, _, _ = make_service(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_synth",
                        "name": "apply_editor_commands",
                        "arguments": {
                            "commands": [
                                {
                                    "action": "add_effect",
                                    "scope": "clip",
                                    "target_id": "clp_1",
                                    "type": "plugin",
                                    "params_json": json.dumps({"path": FAKE_VST3_PATH}),
                                }
                            ]
                        },
                    }
                ],
            },
            {"text": "这是乐器插件。", "tool_calls": []},
        ]
    )
    editor.inspect_effect_plugin = lambda path: {
        "ok": True,
        "plugin": {"name": "Synth", "is_instrument": True, "inputs": 0, "outputs": 2},
    }
    result = service.chat("edt_ai", "挂上这个插件")
    assert result["ok"] is True
    assert result["actions"][0]["ok"] is False
    assert "乐器" in result["actions"][0]["error"]
    assert editor.saved == 0


def test_ask_user_pauses_with_choice_and_marks_it_answered() -> None:
    gateway = FakeGateway(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_choice",
                        "name": "ask_user",
                        "arguments": {
                            "question": "想先处理哪一项？",
                            "options": [
                                {"label": "降噪", "description": "先清理底噪"},
                                {"label": "混响", "description": "先加空间感"},
                            ],
                        },
                    }
                ],
            },
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_apply_choice",
                        "name": "apply_editor_commands",
                        "arguments": {
                            "commands": [{"action": "update_track", "track_id": "trk_1", "volume": 0.8}]
                        },
                    }
                ],
            },
            {"text": "好的，按方案继续。", "tool_calls": []},
        ]
    )
    editor = FakeEditor(make_project())
    service = AiEditorService(editor, MemorySettings(), gateway, SecretCodec(), plugins=FakePlugins())
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    result = service.chat("edt_ai", "帮我处理一下")
    assert result["ok"] is True
    assert result["choice"]["question"] == "想先处理哪一项？"
    assert [item["label"] for item in result["choice"]["options"]] == ["降噪", "混响"]
    assert result["actions"][0]["tool"] == "ask_user"
    assert editor.saved == 0
    progress = service.progress(result["turn_id"])
    assert progress is not None
    assert progress["phase"] == "waiting"
    assert any(task["title"] == "等待用户选择" for task in progress["tasks"])

    session_id = result["session_id"]
    second = service.chat("edt_ai", "降噪", session_id=session_id)
    assert second["ok"] is True
    followups = [
        str(item.get("content"))
        for item in gateway.calls[-1]["messages"]
        if item.get("role") == "user"
    ]
    assert any("[系统提示]" in item for item in followups)
    assert any("立即按该方案执行实际编辑命令" in item for item in followups)
    history = service.chat_history("edt_ai", session_id)
    choices = [item.get("choice") for item in history["messages"] if item.get("choice")]
    assert choices and choices[-1]["answered"] is True
    assert choices[-1]["answer"] == "降噪"


def test_pitch_summary_includes_note_and_semitone_range() -> None:
    summary = AiEditorService._pitch_summary(
        {
            "median_f0_hz": 220.0,
            "min_f0_hz": 110.0,
            "p95_f0_hz": 392.0,
            "max_f0_hz": 440.0,
            "high_pitch": False,
            "spectral_centroid_hz": 2400.0,
            "high_band_ratio": 0.12,
        }
    )
    assert summary["ok"] is True
    assert summary["median_note"] == "A3"
    assert summary["max_note"] == "A4"
    assert summary["median_hz"] == 220.0
    assert summary["range_semitones"] == 24.0


def test_choice_that_only_inspects_retries_and_then_applies_effect() -> None:
    gateway = FakeGateway(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_choice",
                        "name": "ask_user",
                        "arguments": {
                            "question": "要执行哪种方案？",
                            "options": [
                                {"label": "执行完整效果链"},
                                {"label": "只分析不修改"},
                            ],
                        },
                    }
                ],
            },
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_inspect",
                        "name": "inspect_vst3_plugin",
                        "arguments": {"path": FAKE_VST3_PATH},
                    }
                ],
            },
            {
                "text": "操作已完成。",
                "tool_calls": [],
            },
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_apply",
                        "name": "apply_editor_commands",
                        "arguments": {
                            "commands": [
                                {
                                    "action": "add_effect",
                                    "scope": "clip",
                                    "target_id": "clp_1",
                                    "type": "plugin",
                                    "params_json": json.dumps({"path": FAKE_VST3_PATH}),
                                }
                            ]
                        },
                    }
                ],
            },
            {"text": "效果链已应用。", "tool_calls": []},
        ]
    )
    editor = FakeEditor(make_project())
    service = AiEditorService(editor, MemorySettings(), gateway, SecretCodec(), plugins=FakePlugins())
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    first = service.chat("edt_ai", "帮我处理")
    second = service.chat("edt_ai", "执行完整效果链", session_id=first["session_id"])
    assert second["ok"] is True
    assert editor.saved == 1
    clip = editor.project["tracks"][0]["clips"][0]
    assert clip["effects"][0]["type"] == "plugin"
    assert any(
        ("还没有调用任何实际编辑工具" in str(item.get("content")))
        or ("不能用内置" in str(item.get("content")))
        for item in gateway.calls[-1]["messages"]
        if item.get("role") == "user"
    )


def test_plugin_choice_rejects_builtin_only_execution() -> None:
    gateway = FakeGateway(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_choice",
                        "name": "ask_user",
                        "arguments": {
                            "question": "用哪套方案？",
                            "options": [
                                {"label": "用 Pro-Q 4 执行全套精修"},
                                {"label": "不要用插件，只用内置效果"},
                            ],
                        },
                    }
                ],
            },
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_builtin",
                        "name": "apply_editor_commands",
                        "arguments": {
                            "commands": [
                                {
                                    "action": "add_effect",
                                    "scope": "clip",
                                    "target_id": "clp_1",
                                    "type": "eq",
                                    "params_json": json.dumps({"frequency": 250, "gain_db": -1.5, "q": 1.0}),
                                }
                            ]
                        },
                    }
                ],
            },
            {"text": "操作已完成。", "tool_calls": []},
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_plugin",
                        "name": "apply_editor_commands",
                        "arguments": {
                            "commands": [
                                {
                                    "action": "add_effect",
                                    "scope": "clip",
                                    "target_id": "clp_1",
                                    "type": "plugin",
                                    "params_json": json.dumps({"path": FAKE_VST3_PATH}),
                                }
                            ]
                        },
                    }
                ],
            },
            {"text": "VST3 效果已添加。", "tool_calls": []},
        ]
    )
    editor = FakeEditor(make_project())
    service = AiEditorService(editor, MemorySettings(), gateway, SecretCodec(), plugins=FakePlugins())
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    first = service.chat("edt_ai", "帮我处理")
    second = service.chat("edt_ai", "用 Pro-Q 4 执行全套精修", session_id=first["session_id"])
    print("CALLS", len(gateway.calls), [[str(m.get("content"))[:80] for m in c["messages"] if m.get("role") == "user"] for c in gateway.calls])
    assert second["ok"] is True
    clip = editor.project["tracks"][0]["clips"][0]
    assert any(effect.get("type") == "plugin" for effect in clip["effects"])
    assert any(
        "不能用内置" in str(item.get("content"))
        for item in gateway.calls[-1]["messages"]
        if item.get("role") == "user"
    )


def test_plugin_choice_falls_back_to_default_vst3_nodes() -> None:
    gateway = FakeGateway(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_choice",
                        "name": "ask_user",
                        "arguments": {
                            "question": "用哪套方案？",
                            "options": [
                                {"label": "用 Pro-Q 4 执行"},
                                {"label": "只分析不修改"},
                            ],
                        },
                    }
                ],
            },
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_inspect",
                        "name": "inspect_vst3_plugin",
                        "arguments": {"path": FAKE_VST3_PATH},
                    }
                ],
            },
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_builtin",
                        "name": "apply_editor_commands",
                        "arguments": {
                            "commands": [
                                {
                                    "action": "add_effect",
                                    "scope": "clip",
                                    "target_id": "clp_1",
                                    "type": "eq",
                                    "params_json": json.dumps({"frequency": 250, "gain_db": -1.5, "q": 1.0}),
                                }
                            ]
                        },
                    }
                ],
            },
            {"text": "操作已完成。", "tool_calls": []},
            {"text": "我还是没有添加插件。", "tool_calls": []},
        ]
    )
    editor = FakeEditor(make_project())
    service = AiEditorService(editor, MemorySettings(), gateway, SecretCodec(), plugins=FakePlugins())
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    first = service.chat("edt_ai", "帮我处理")
    second = service.chat(
        "edt_ai",
        "用 Pro-Q 4 执行",
        session_id=first["session_id"],
        context={"selection": {"track_id": "trk_1", "clip_id": "clp_1"}},
    )
    assert second["ok"] is True
    clip = editor.project["tracks"][0]["clips"][0]
    assert any(effect.get("type") == "plugin" for effect in clip["effects"])
    assert "默认参数" in second["message"]


def test_vst3_parameter_display_value_maps_to_normalized() -> None:
    service = AiEditorService(
        FakeEditor(make_project()), MemorySettings(), FakeGateway([]), SecretCodec(), plugins=FakePlugins()
    )
    gain = {
        "id": "0",
        "name": "Gain",
        "samples": [
            {"value": 0.0, "text": "-24 dB"},
            {"value": 0.25, "text": "-12 dB"},
            {"value": 0.5, "text": "0 dB"},
            {"value": 0.75, "text": "+12 dB"},
            {"value": 1.0, "text": "+24 dB"},
        ],
    }
    mapped = service._map_parameter_value(gain, "-12 dB")
    assert mapped["ok"] is True
    assert mapped["normalized"] == 0.25
    assert mapped["exact"] is True

    frequency = {
        "id": "freq",
        "name": "Frequency",
        "samples": [
            {"value": 0.0, "text": "20 Hz"},
            {"value": 0.5, "text": "1.0 kHz"},
            {"value": 1.0, "text": "20 kHz"},
        ],
    }
    mapped_hz = service._map_parameter_value(frequency, "1000 Hz")
    assert mapped_hz["ok"] is True
    assert mapped_hz["normalized"] == 0.5

    shape = {
        "id": "shape",
        "name": "Band 4 Shape",
        "samples": [
            {"value": 0.0, "text": "Bell"},
            {"value": 0.25, "text": "Low Cut"},
            {"value": 0.5, "text": "Notch"},
            {"value": 0.75, "text": "Tilt Shelf"},
        ],
    }
    mapped_shape = service._map_parameter_value(shape, "High Pass")
    assert mapped_shape["ok"] is True
    assert mapped_shape["normalized"] == 0.25
    assert mapped_shape["text"] == "Low Cut"

    tool_result = service._tool_map_vst3(
        {
            "path": FAKE_VST3_PATH,
            "targets": [{"name": "Gain", "value": "-12 dB"}],
        },
        {},
    )
    assert tool_result["ok"] is True
    assert tool_result["mapped"][0]["normalized"] == 0.25


def test_choice_to_audition_without_edits_is_not_an_error() -> None:
    gateway = FakeGateway(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_choice",
                        "name": "ask_user",
                        "arguments": {
                            "question": "齿音还想怎么处理？",
                            "options": [
                                {"label": "先这样，我试听"},
                                {"label": "继续压低齿音"},
                            ],
                        },
                    }
                ],
            },
            {"text": "保持当前设置，直接试听即可。", "tool_calls": []},
        ]
    )
    editor = FakeEditor(make_project())
    service = AiEditorService(editor, MemorySettings(), gateway, SecretCodec(), plugins=FakePlugins())
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    first = service.chat("edt_ai", "先处理一下")
    second = service.chat("edt_ai", "先这样，我试听", session_id=first["session_id"])
    assert second["ok"] is True
    assert second["message"].startswith("保持当前设置")
    assert editor.saved == 0


def test_real_editor_save_and_undo_round_trip_for_one_ai_turn() -> None:
    project = make_project()
    project["waveform_cache"] = {"clp_1|64": [0.1, 0.2]}
    repo = MemoryRepo([project])
    editor = AudioEditorService(
        repo,
        MemoryRepo(),
        object(),
        object(),
        object(),
        object(),
        vocal_enhancement=object(),
        pymss=object(),
        audio=object(),
        plugin_host=object(),
        store=object(),
        high_note_vocoder=object(),
        midi_pitch=object(),
    )
    settings = MemorySettings()
    gateway = FakeGateway(
        [
            {
                "text": "",
                "tool_calls": [
                    {
                        "id": "call_fx",
                        "name": "apply_editor_commands",
                        "arguments": {
                            "commands": [
                                {
                                    "action": "add_effect",
                                    "scope": "track",
                                    "target_id": "trk_1",
                                    "type": "compressor",
                                }
                            ]
                        },
                    }
                ],
            },
            {"text": "已加压缩。", "tool_calls": []},
        ]
    )
    service = AiEditorService(
        editor,
        settings,
        gateway,
        SecretCodec(),
        plugins=FakePlugins(),
    )
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    result = service.chat("edt_ai", "给音轨加压缩")
    assert result["ok"] is True
    assert result["project"]["tracks"][0]["effects"][0]["type"] == "compressor"
    assert result["project"]["waveform_cache"] == {"clp_1|64": [0.1, 0.2]}
    undone = editor.undo("edt_ai")
    assert undone is not None
    assert undone["tracks"][0]["effects"] == []
    redone = editor.redo("edt_ai")
    assert redone is not None
    assert redone["tracks"][0]["effects"][0]["type"] == "compressor"


# ---- 工具调用的健壮性与新工具 ----

def make_ctx(project: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "project": copy.deepcopy(project or make_project()),
        "project_id": "edt_ai",
        "dirty": False,
        "actions": [],
    }


def make_duck_project() -> dict[str, Any]:
    project = make_project()
    project["tracks"].insert(
        0,
        {
            "id": "trk_music",
            "name": "伴奏",
            "type": "bgm",
            "volume": 1.0,
            "mute": False,
            "locked": False,
            "effects": [],
            "metadata": {},
            "clips": [
                {
                    "id": "clp_music",
                    "name": "伴奏",
                    "start": 0.0,
                    "end": 8.0,
                    "offset": 0.0,
                    "volume": 1.0,
                    "mute": False,
                    "locked": False,
                    "fade_in": 0.0,
                    "fade_out": 0.0,
                    "channel": "stereo",
                    "time_stretch": 1.0,
                    "file": r"C:\audio\music.wav",
                    "effects": [],
                    "volume_envelope": [],
                    "metadata": {},
                }
            ],
        },
    )
    return project


def test_commands_accept_aliases_names_and_units() -> None:
    service, _, _, _ = make_service([])
    ctx = make_ctx()
    result = service._execute_tool(
        "apply_editor_commands",
        {
            "commands": [
                {"action": "fade", "clip": "主歌", "fade_in": "1.5 s", "fade_out": 2},
                {"action": "set_volume", "track": "人声", "volume": "0.8"},
            ]
        },
        ctx,
    )
    assert result["ok"] is True, result
    track = ctx["project"]["tracks"][0]
    assert track["volume"] == 0.8
    assert track["clips"][0]["fade_in"] == 1.5
    assert track["clips"][0]["fade_out"] == 2.0


def test_unknown_clip_returns_candidates_for_self_correction() -> None:
    service, _, _, _ = make_service([])
    ctx = make_ctx()
    result = service._execute_tool(
        "apply_editor_commands",
        {"commands": [{"action": "update_clip", "clip": "不存在", "volume": 0.1}]},
        ctx,
    )
    assert result["ok"] is False
    assert "找不到片段" in result["error"]
    assert result.get("hint")
    assert [item["name"] for item in result.get("candidates", [])] == ["主歌"]


def test_apply_vocal_preset_adds_chain_and_skips_existing() -> None:
    service, _, _, _ = make_service([])
    ctx = make_ctx()
    first = service._execute_tool(
        "apply_vocal_preset", {"scope": "track", "id": "人声", "preset": "pop"}, ctx
    )
    assert first["ok"] is True, first
    types = [effect["type"] for effect in ctx["project"]["tracks"][0]["effects"]]
    assert types[0] == "highpass"
    assert "compressor" in types and "limiter" in types
    assert len(types) == 5

    second = service._execute_tool(
        "apply_vocal_preset", {"scope": "track", "id": "人声", "preset": "pop"}, ctx
    )
    assert second["ok"] is True
    assert second["added"] == []
    assert len(ctx["project"]["tracks"][0]["effects"]) == 5


def test_duck_music_writes_envelope_over_vocal_regions() -> None:
    service, _, _, _ = make_service([])
    ctx = make_ctx(make_duck_project())
    result = service._execute_tool(
        "duck_music",
        {"music_track_id": "伴奏", "vocal_track_id": "人声", "amount_db": -6},
        ctx,
    )
    assert result["ok"] is True, result
    clip = ctx["project"]["tracks"][0]["clips"][0]
    envelope = clip["volume_envelope"]
    assert envelope
    assert min(point["volume"] for point in envelope) < 0.6
    # 人声从 0 秒就开始，没有前置恢复段：包络一开始就是压低值。
    assert envelope[0]["volume"] < 0.6
    assert [point["time"] for point in envelope] == sorted(point["time"] for point in envelope)


def test_normalize_loudness_uses_measured_lufs() -> None:
    service, _, _, _ = make_service([])
    ctx = make_ctx()
    service._tool_analyze = lambda args, context: {  # type: ignore[method-assign]
        "ok": True,
        "loudness": {"integrated_lufs": -20.0},
    }
    result = service._execute_tool(
        "normalize_loudness", {"scope": "track", "id": "人声", "target_lufs": -14}, ctx
    )
    assert result["ok"] is True, result
    effects = ctx["project"]["tracks"][0]["effects"]
    gain = next(effect for effect in effects if effect["type"] == "gain")
    assert abs(gain["params"]["gain_db"] - 6.0) < 0.01
    assert result["before_lufs"] == -20.0
    assert result["after_lufs"] == -14.0


# ---- analyze_audio 的目标解析与停止响应 ----

class FakeRendered:
    """渲染结果的最小替身：分析只用到 .exists() / .name，不必真的落盘。"""

    name = "clip.wav"

    def exists(self) -> bool:
        return True


class RenderedEditor(FakeEditor):
    """带渲染能力的假编辑器：把分析目标视为一个已存在的 WAV 文件。"""

    def __init__(self, project: dict[str, Any], rendered: Any = None) -> None:
        super().__init__(project)
        self.rendered = rendered if rendered is not None else FakeRendered()
        self.render_calls: list[tuple[str, str]] = []

    def render_clip(self, project_id: str, clip_id: str, fmt: str = "wav", *, cache: bool = False):
        self.render_calls.append(("clip", clip_id))
        return self.rendered

    def render_track(self, project_id: str, track_id: str, fmt: str = "wav"):
        self.render_calls.append(("track", track_id))
        return self.rendered


class FakeFfmpeg:
    """只有探测成功、响度测量抛异常，用来验证单阶段失败不会拖垮整次分析。"""

    def probe_audio(self, src: Path) -> dict[str, Any]:
        return {"format": "wav", "duration": 8.0, "sample_rate": 44100, "channels": 2}

    def measure_loudness(self, src: Path) -> dict[str, Any]:
        raise RuntimeError("loudnorm 崩溃")

    def measure_audio_stats(self, src: Path) -> dict[str, Any]:
        return {"ok": True, "rms_db": -18.0}

    def detect_silences(
        self,
        src: Path,
        start: float = 0.0,
        end: float | None = None,
        noise_db: float = -40.0,
        min_duration: float = 0.3,
    ) -> list[dict[str, float]]:
        return [{"start": 0.0, "end": 1.0, "duration": 1.0}]


def make_analyze_service(editor: FakeEditor) -> AiEditorService:
    service = AiEditorService(
        editor,
        MemorySettings(),
        FakeGateway([]),
        SecretCodec(),
        plugins=FakePlugins(),
        ffmpeg=FakeFfmpeg(),
    )
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    return service


def test_analyze_accepts_clip_name_and_id_aliases() -> None:
    editor = RenderedEditor(make_project())
    service = make_analyze_service(editor)
    ctx = make_ctx()

    # 名称：工具描述里允许「也可直接写名称」，实现必须真的解析。
    by_name = service._execute_tool(
        "analyze_audio", {"scope": "clip", "id": "主歌", "include_pitch": False}, ctx
    )
    assert by_name["ok"] is True, by_name
    assert by_name["clip"]["id"] == "clp_1"
    assert editor.render_calls[-1] == ("clip", "clp_1")

    # 模型常把 id 写成 clip_id / target_id，并且可能漏写 scope。
    by_alias = service._execute_tool(
        "analyze_audio", {"clip_id": "clp_1", "include_pitch": False}, ctx
    )
    assert by_alias["ok"] is True, by_alias
    assert by_alias["clip"]["id"] == "clp_1"

    by_target = service._execute_tool(
        "analyze_audio", {"scope": "track", "target_id": "人声", "include_pitch": False}, ctx
    )
    assert by_target["ok"] is True, by_target
    assert by_target["track"]["id"] == "trk_1"


def test_analyze_returns_candidates_and_survives_stage_failure() -> None:
    service = make_analyze_service(RenderedEditor(make_project()))
    ctx = make_ctx()

    missing = service._execute_tool(
        "analyze_audio", {"scope": "clip", "id": "不存在", "include_pitch": False}, ctx
    )
    assert missing["ok"] is False
    assert "找不到片段" in missing["error"]
    assert missing["hint"]
    assert [item["name"] for item in missing["candidates"]] == ["主歌"]

    # 响度测量抛异常时仍然返回其余指标，并把原因放进 warnings。
    partial = service._execute_tool(
        "analyze_audio", {"scope": "clip", "id": "clp_1", "include_pitch": False}, ctx
    )
    assert partial["ok"] is True, partial
    assert partial["format"]["duration"] == 8.0
    assert partial["silence"]["total_seconds"] == 1.0
    assert any("测量响度失败" in item for item in partial["warnings"])

    empty = service._execute_tool("analyze_audio", {"scope": "clip"}, ctx)
    assert empty["ok"] is False
    assert empty["hint"]


# ---- analyze_spectrum ----

def write_spectrum_wav(path: Path) -> Path:
    import math
    import struct
    import wave

    rate = 44100
    samples = [
        int(0.4 * 32767 * math.sin(2.0 * math.pi * 440.0 * index / rate))
        for index in range(rate)
    ]
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"".join(struct.pack("<h", value) for value in samples))
    return path


def test_tool_specs_include_spectrum() -> None:
    service = make_analyze_service(FakeEditor(make_project()))
    names = {tool["name"] for tool in service._tool_specs()}
    assert "analyze_spectrum" in names


def test_analyze_spectrum_returns_compact_bands_and_caches(tmp_path: Path, monkeypatch) -> None:
    import application.ai_editor_service as service_module

    wav = write_spectrum_wav(tmp_path / "tone.wav")
    service = make_analyze_service(RenderedEditor(make_project(), rendered=wav))
    ctx = make_ctx()
    calls = {"count": 0}
    original = service_module.analyze_wav_spectrum

    def counting(*args, **kwargs):
        calls["count"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(service_module, "analyze_wav_spectrum", counting)
    args = {"scope": "clip", "id": "主歌", "bands": 16, "include_timeline": False}
    first = service._execute_tool("analyze_spectrum", args, ctx)
    assert first["ok"] is True, first
    assert first["clip"]["id"] == "clp_1"
    spectrum = first["spectrum"]
    assert spectrum["ok"] is True
    assert len(spectrum["bands"]) == 16
    assert spectrum["window"]["duration"] > 0
    assert len(json.dumps(first, ensure_ascii=False)) < 12000

    second = service._execute_tool("analyze_spectrum", args, ctx)
    assert second["spectrum"]["bands"] == spectrum["bands"]
    # 同一渲染文件 + 同一参数命中缓存，不再重复读 WAV / FFT。
    assert calls["count"] == 1


def test_analyze_spectrum_missing_target_returns_hint() -> None:
    service = make_analyze_service(FakeEditor(make_project()))
    missing = service._execute_tool("analyze_spectrum", {"scope": "clip"}, make_ctx())
    assert missing["ok"] is False
    assert missing["hint"]


def test_stop_returns_immediately_while_model_request_is_running() -> None:
    class SlowGateway(FakeGateway):
        def __init__(self) -> None:
            super().__init__([])
            self.started = threading.Event()
            self.release = threading.Event()

        def chat(self, connection, system, messages, tools, *, max_tokens=4096):
            self.started.set()
            self.release.wait(10)
            return {"text": "迟到的回答", "tool_calls": [], "usage": {}}

    editor = FakeEditor(make_project())
    gateway = SlowGateway()
    service = AiEditorService(editor, MemorySettings(), gateway, SecretCodec(), plugins=FakePlugins())
    service.save_connection({"provider": "deepseek", "api_key": "sk-test", "model": "deepseek-chat"})
    outcome: dict[str, Any] = {}

    def run_chat() -> None:
        outcome.update(service.chat("edt_ai", "分析一下", session_id="s-stop"))

    worker = threading.Thread(target=run_chat)
    worker.start()
    try:
        assert gateway.started.wait(5)
        clicked_at = time.monotonic()
        service.cancel("s-stop")
        worker.join(3)
        assert not worker.is_alive(), "停止后本轮请求仍在等待模型返回"
        assert time.monotonic() - clicked_at < 1.5
    finally:
        gateway.release.set()
        worker.join(5)

    assert outcome["ok"] is False
    assert outcome.get("cancelled") is True
    assert "停止" in outcome["error"]
    assert outcome["actions"] == []
    assert editor.saved == 0
    history = service._sessions["s-stop"]["ui"]
    assert history[-1]["activity_phase"] == "cancelled"
    assert history[-1].get("cancelled") is True
    assert not history[-1].get("error")
