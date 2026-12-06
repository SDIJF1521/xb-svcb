"""工作流 VST3 节点插件窗口（WorkflowPluginService）的单元测试。

用假 JUCE Host 验证：打开窗口传对插件参数、关闭后把参数与完整状态收敛成画布
能直接写回节点的形状、坏路径 / 未知会话给出明确错误。
"""

from __future__ import annotations

import shutil
import sys
import uuid
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from application.workflow_plugin_service import WorkflowPluginService


@pytest.fixture
def wtmp() -> Path:
    """工作区内的临时目录（沙箱下比系统临时目录更可靠）。"""
    base = Path(__file__).resolve().parent / "_tmp_workflow_plugin" / uuid.uuid4().hex
    base.mkdir(parents=True, exist_ok=True)
    yield base
    shutil.rmtree(base, ignore_errors=True)


class _FakeHost:
    """记录 show/sync/close 调用的假宿主。"""

    def __init__(self) -> None:
        self.ready = True
        self.opened: list[dict] = []
        self.closed: list[str] = []
        self.synced: list[str] = []
        self.state = "STATE-BLOB"
        self.parameter_values = {"0": 0.25, "1": 0.8}
        self.closed_flag = False

    def status(self) -> dict:
        return {"ok": self.ready, "ready": self.ready, "host_path": "fake"}

    def show_editor(self, effect, **kwargs) -> dict:  # noqa: ANN001
        self.opened.append({"effect": effect, **kwargs})
        return {
            "ok": True,
            "session_id": "sess-1",
            "state_path": "fake-state.json",
            "monitor_ready": False,
            "plugin": {"name": "Fake EQ", "state": self.state},
        }

    def sync_editor(self, session_id: str, transport=None) -> dict:  # noqa: ANN001, ARG002
        self.synced.append(session_id)
        return {
            "ok": True,
            "closed": self.closed_flag,
            "plugin": {
                "name": "Fake EQ",
                "state": self.state,
                "parameter_values": self.parameter_values,
            },
            "monitor": {"ready": False},
        }

    def close_editor(self, session_id: str) -> dict:
        self.closed.append(session_id)
        return {
            "ok": True,
            "closed": True,
            "plugin": {
                "name": "Fake EQ",
                "state": "FINAL-STATE",
                "parameter_values": {**self.parameter_values, "2": 0.5},
            },
        }

    def inspect_plugin(self, plugin_path: str) -> dict:  # noqa: ARG002
        return {"ok": True, "plugin": {"name": "Fake EQ", "inputs": 1, "outputs": 1}}


@pytest.fixture
def plugin_file(wtmp: Path) -> Path:
    plugin = wtmp / "Fake EQ.vst3"
    plugin.write_bytes(b"plugin")
    return plugin


def _service(host: _FakeHost) -> WorkflowPluginService:
    return WorkflowPluginService(plugin_host=host)  # type: ignore[arg-type]


def test_open_window_passes_node_params_to_host(plugin_file: Path) -> None:
    host = _FakeHost()
    service = _service(host)

    result = service.open_window(
        {
            "path": str(plugin_file),
            "plugin_name": "Fake EQ",
            "parameters": {"0": 0.5},
            "state": "PREVIOUS-STATE",
        },
        "workflow-plugin-dialog",
    )

    assert result["ok"] is True
    assert result["session_id"] == "sess-1"
    opened = host.opened[0]
    assert opened["effect"]["params"]["path"] == str(plugin_file)
    assert opened["effect"]["params"]["parameters"] == {"0": 0.5}
    assert opened["effect"]["params"]["state"] == "PREVIOUS-STATE"
    assert opened["parent_window"] == "workflow-plugin-dialog"
    # 工作流节点没有监听音频，Host 明确按「无监听」打开。
    assert opened["monitor"] is None


def test_open_window_rejects_missing_plugin(wtmp: Path) -> None:
    service = _service(_FakeHost())

    empty = service.open_window({})
    assert empty["ok"] is False
    assert "还没选择插件" in empty["error"]

    missing = service.open_window({"path": str(wtmp / "gone.vst3")})
    assert missing["ok"] is False
    assert "插件不存在" in missing["error"]


def test_close_window_returns_writable_parameters_and_state(plugin_file: Path) -> None:
    host = _FakeHost()
    service = _service(host)
    service.open_window({"path": str(plugin_file), "plugin_name": "Fake EQ"})

    result = service.close_window("sess-1")

    assert host.closed == ["sess-1"]
    assert result["closed"] is True
    assert result["state"] == "FINAL-STATE"
    assert result["parameters"] == {"0": 0.25, "1": 0.8, "2": 0.5}
    assert result["plugin_name"] == "Fake EQ"
    # 完整 state 已单独给出，不再重复塞一份 plugin 对象
    assert "plugin" not in result
    # 会话用完即回收：再关一次就是「不存在」。
    again = service.close_window("sess-1")
    assert again["ok"] is False


def test_sync_window_reports_closed_and_drops_session(plugin_file: Path) -> None:
    host = _FakeHost()
    service = _service(host)
    service.open_window({"path": str(plugin_file)})

    running = service.sync_window("sess-1")
    assert running["ok"] is True
    assert running["closed"] is False
    assert running["parameters"] == {"0": 0.25, "1": 0.8}

    host.closed_flag = True
    closed = service.sync_window("sess-1")
    assert closed["closed"] is True
    assert host.synced == ["sess-1", "sess-1"]
    # 用户自己关掉原生窗口后会话即回收。
    assert service.sync_window("sess-1")["ok"] is False


def test_open_window_reports_host_not_ready(plugin_file: Path) -> None:
    host = _FakeHost()
    host.ready = False
    host.show_editor = lambda *_args, **_kwargs: {  # type: ignore[method-assign]
        "ok": False,
        "error": "JUCE VST3 Host 未就绪",
        "ready": False,
    }
    result = _service(host).open_window({"path": str(plugin_file)})
    assert result["ok"] is False
    assert "JUCE VST3 Host" in result["error"]
