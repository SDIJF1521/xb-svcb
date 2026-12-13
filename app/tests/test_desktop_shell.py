"""桌面入口的托盘模式行为测试（不启动真实 GUI / 系统托盘）。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import main
from infrastructure import splash as boot_splash


class _Event:
    def __init__(self) -> None:
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class _Events:
    def __init__(self) -> None:
        self.closing = _Event()


class _FakeWindow:
    def __init__(self) -> None:
        self.events = _Events()
        self.hidden = False
        self.destroyed = False
        self.shown = 0

    def hide(self) -> None:
        self.hidden = True

    def show(self) -> None:
        self.hidden = False
        self.shown += 1

    def restore(self) -> None:
        return None

    def destroy(self) -> None:
        self.destroyed = True


class _FakeApi:
    def __init__(self, running: bool = False) -> None:
        self.running = running
        self.listener = None
        self.locale_listener = None
        self.locale = "zh-CN"

    def set_http_api_state_listener(self, listener) -> None:
        self.listener = listener

    def set_ui_locale_listener(self, listener) -> None:
        self.locale_listener = listener

    def get_ui_locale(self) -> str:
        return self.locale

    def get_http_api_status(self) -> dict:
        return {"running": self.running}


class _FakeTray:
    def __init__(self, **kwargs) -> None:
        self.started = False
        self.enabled = False
        self.stopped = False
        self.icon_ok = True
        self.notices: list[tuple[str, str]] = []
        self.tooltip = str(kwargs.get("tooltip") or "")
        self.labels = (
            str(kwargs.get("menu_show_text") or ""),
            str(kwargs.get("menu_exit_text") or ""),
        )

    def start(self) -> bool:
        self.started = True
        return True

    def enable(self, tooltip: str | None = None) -> bool:
        self.tooltip = tooltip or ""
        self.enabled = self.icon_ok
        return self.icon_ok

    def disable(self) -> None:
        self.enabled = False

    def set_labels(self, show_text: str, exit_text: str) -> None:
        self.labels = (show_text, exit_text)

    def set_tooltip(self, tooltip: str) -> None:
        self.tooltip = tooltip

    def notify(self, title: str, message: str) -> None:
        self.notices.append((title, message))

    def stop(self) -> None:
        self.stopped = True


def _mode(monkeypatch, api: _FakeApi) -> tuple[main.TrayMode, _FakeTray, _FakeWindow]:
    tray = _FakeTray()
    monkeypatch.setattr(main, "TrayIcon", lambda **_kwargs: tray)
    mode = main.TrayMode(api)
    window = _FakeWindow()
    mode.attach(window)
    return mode, tray, window


def _request_close(window: _FakeWindow) -> bool:
    """按 pywebview 语义执行 closing 处理器：任一返回 False 即取消关闭。"""
    cancelled = False
    for handler in window.events.closing.handlers:
        if handler() is False:
            cancelled = True
    return not cancelled


def _wait_until(predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


def test_close_is_normal_when_api_is_stopped(monkeypatch) -> None:
    api = _FakeApi(running=False)
    mode, tray, window = _mode(monkeypatch, api)

    assert tray.started
    assert not tray.enabled
    assert _request_close(window) is True
    assert window.hidden is False


def test_close_hides_window_while_api_runs(monkeypatch) -> None:
    api = _FakeApi(running=True)
    mode, tray, window = _mode(monkeypatch, api)

    assert tray.enabled
    assert _request_close(window) is False
    assert _wait_until(lambda: window.hidden)
    assert _wait_until(lambda: bool(tray.notices)), "隐藏到托盘时应提示用户仍可从托盘退出"
    assert window.destroyed is False


def test_tray_exit_is_the_only_real_shutdown(monkeypatch) -> None:
    api = _FakeApi(running=True)
    mode, tray, window = _mode(monkeypatch, api)

    assert _request_close(window) is False
    assert _wait_until(lambda: window.hidden)

    mode.exit_app()

    assert window.destroyed is True
    assert _request_close(window) is True


def test_stopping_api_restores_hidden_window(monkeypatch) -> None:
    api = _FakeApi(running=True)
    mode, tray, window = _mode(monkeypatch, api)
    assert _request_close(window) is False
    assert _wait_until(lambda: window.hidden)

    api.listener(False)

    assert window.hidden is False
    assert window.shown == 1
    assert tray.enabled is False


def test_close_is_not_blocked_when_tray_icon_fails(monkeypatch) -> None:
    api = _FakeApi(running=True)
    tray = _FakeTray()
    tray.icon_ok = False
    monkeypatch.setattr(main, "TrayIcon", lambda **_kwargs: tray)
    mode = main.TrayMode(api)
    window = _FakeWindow()
    mode.attach(window)

    assert mode._tray_ready is False
    assert _request_close(window) is True
    assert window.hidden is False


def test_tray_text_follows_ui_locale(monkeypatch) -> None:
    api = _FakeApi(running=True)
    mode, tray, window = _mode(monkeypatch, api)
    assert tray.labels == ("显示主界面", "退出 XB-SVCB")

    api.locale = "en-US"
    assert api.locale_listener is not None
    api.locale_listener("en-US")

    assert tray.labels == ("Show main window", "Exit XB-SVCB")
    assert "API service running" in tray.tooltip

    api.locale = "ja-JP"
    api.locale_listener("ja-JP")
    assert tray.labels == ("メイン画面を表示", "XB-SVCB を終了")


def test_boot_bridge_maps_theme_and_locale(monkeypatch) -> None:
    applied: list[str] = []

    def fake_apply(_title: str, theme: str) -> bool:
        applied.append(theme)
        return True

    monkeypatch.setattr(boot_splash, "_apply_window_theme", fake_apply)
    bridge = boot_splash.BootBridge()

    assert bridge.sync_startup("anime", "en-US") is True
    assert bridge.chrome_theme == "anime"
    assert bridge.locale == "en-US"

    # 未知主题回退深色标题栏，未知语言回退中文。
    bridge.sync_startup("unknown", "xx-XX")
    assert bridge.chrome_theme == "cyber"
    assert bridge.locale == "zh-CN"
    assert applied == ["anime", "cyber"]


def test_shutdown_detaches_listener_and_stops_tray(monkeypatch) -> None:
    api = _FakeApi(running=True)
    mode, tray, _window = _mode(monkeypatch, api)

    mode.shutdown()

    assert api.listener is None
    assert api.locale_listener is None
    assert tray.stopped is True
