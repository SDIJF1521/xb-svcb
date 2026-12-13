"""XB-SVCB 桌面应用入口。

以 pywebview 为核心启动 GUI 窗口，并把后端应用服务通过 JS 桥暴露给前端：
- 开发模式：加载 Vite 开发服务器 (默认 http://localhost:5173)，支持热更新。
- 生产模式：加载前端构建产物 web/dist/index.html，并由 pywebview 内置 http server 提供静态资源。

启动流程：
1. 主窗口先加载启动动画页（web/dist/splash.html），同时在后台线程构建业务服务；
2. 服务就绪后在同一个窗口里注入 JS API 并导航到主界面，动画随窗口内容切换；
3. API 服务运行期间进入托盘模式：关闭主窗口只会隐藏到系统托盘，只有从托盘
   菜单选择「退出 XB-SVCB」才会真正结束进程（并停止 API 服务）。

后端采用分层（应用层）架构：
    api (表现/桥接) → application (用例服务) → domain (实体) ← infrastructure (工具/存储)

启动方式：
    uv run python main.py            # 生产模式，加载 web/dist
    uv run python main.py --dev      # 开发模式，加载 Vite dev server
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from infrastructure.win_clr_path import install as install_clr_path_workaround

# Windows 中文/非 ASCII 安装路径会让 .NET Framework 把 pythonnet 程序集误判为
# 网络位置；必须在导入 webview 后端之前安装兼容补丁。
install_clr_path_workaround()

import webview

import config
from composition import build_api
from infrastructure import paths
from infrastructure import splash as boot_splash
from infrastructure.single_instance import SingleInstance, focus_window
from infrastructure.tray import TrayIcon

_TRAY_TEXT: dict[str, dict[str, str]] = {
    "zh-CN": {
        "tooltip": "XB-SVCB · API 服务运行中",
        "show": "显示主界面",
        "exit": "退出 XB-SVCB",
        "notice_title": "XB-SVCB 仍在运行",
        "notice_body": (
            "API 服务运行中，软件已隐藏到系统托盘。"
            "请从托盘菜单「退出 XB-SVCB」结束软件。"
        ),
    },
    "en-US": {
        "tooltip": "XB-SVCB · API service running",
        "show": "Show main window",
        "exit": "Exit XB-SVCB",
        "notice_title": "XB-SVCB is still running",
        "notice_body": (
            "The API service is running, so the app was hidden to the system tray. "
            "Choose “Exit XB-SVCB” from the tray menu to quit."
        ),
    },
    "ja-JP": {
        "tooltip": "XB-SVCB · APIサービス稼働中",
        "show": "メイン画面を表示",
        "exit": "XB-SVCB を終了",
        "notice_title": "XB-SVCB は実行中です",
        "notice_body": (
            "APIサービス稼働中のため、アプリをシステムトレイに格納しました。"
            "終了するにはトレイメニューの「XB-SVCB を終了」を選んでください。"
        ),
    },
}

_STARTUP_FAILED_TEXT: dict[str, str] = {
    "zh-CN": "XB-SVCB 启动失败",
    "en-US": "XB-SVCB failed to start",
    "ja-JP": "XB-SVCB の起動に失敗しました",
}


def _tray_text(locale: str) -> dict[str, str]:
    return _TRAY_TEXT.get(locale, _TRAY_TEXT["zh-CN"])


def is_dev() -> bool:
    return "--dev" in sys.argv or os.environ.get("XB_DEV") == "1"


def resolve_url() -> str:
    if is_dev():
        return os.environ.get("XB_DEV_URL", "http://localhost:5173")

    if not config.DIST_INDEX.exists():
        raise FileNotFoundError(
            f"未找到前端构建产物：{config.DIST_INDEX}\n"
            "请先在 web 目录执行 `npm run build`，或使用 `python main.py --dev` 启动开发模式。"
        )
    return str(config.DIST_INDEX)


def purge_web_http_cache() -> None:
    """清理 WebView2 持久化的 HTTP / 代码缓存。

    生产模式用内置 http server 提供前端资源，且 storage_path + private_mode=False
    会让 WebView2 缓存首页与各 chunk。前端重新构建（如新增页面）后，WebView2 仍可能
    沿用旧缓存，表现为「浏览器预览有、桌面窗口里某些页面/导航缺失」。这里只删除缓存
    目录，保留 Local Storage / cookie，使主题、头像等设置不丢失。
    """
    import shutil

    profile = config.WEBVIEW_DIR / "EBWebView" / "Default"
    for name in ("Cache", "Code Cache", "GPUCache", "DawnWebGPUCache", "DawnGraphiteCache"):
        target = profile / name
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)


def _tray_icon_path() -> str | None:
    """托盘图标：优先使用随前端构建产物分发的 favicon。"""
    candidates = (
        config.DIST_INDEX.parent / "favicon.ico",
        config.ROOT_DIR / "web" / "public" / "favicon.ico",
        config.ROOT_DIR / "assets" / "icon" / "xb-svcb.ico",
    )
    for candidate in candidates:
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    return None


def _initial_chrome_theme() -> str:
    """上次界面使用的原生窗口主题（仅供启动页首帧使用，前端加载后会再次同步）。"""
    try:
        from infrastructure.storage import SettingsStore

        stored = SettingsStore(config.SETTINGS_DB).get("window_theme", "")
        if stored in ("cyber", "anime"):
            return stored
    except Exception:  # noqa: BLE001 - 设置不可读时使用深色默认值
        pass
    return "cyber"


def _theme_background(chrome_theme: str) -> str:
    """启动窗口的底色，避免亮色主题用户先看到一大块深色。"""
    return "#fdf3fb" if chrome_theme == "anime" else config.APP_BG


def _report_startup_failure(exc: BaseException, locale: str = "zh-CN") -> None:
    """启动失败时给出可见反馈（pythonw 下没有控制台，异常会被静默吞掉）。"""
    import traceback

    try:
        traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
    except Exception:  # noqa: BLE001
        pass
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None,
            f"{type(exc).__name__}: {exc}",
            _STARTUP_FAILED_TEXT.get(locale, _STARTUP_FAILED_TEXT["zh-CN"]),
            0x00000010 | 0x00040000,  # MB_ICONERROR | MB_TOPMOST
        )
    except Exception:  # noqa: BLE001
        pass


class TrayMode:
    """API 服务运行期间的托盘驻留策略。

    * 服务运行中：关闭 / Alt+F4 只把主窗口隐藏到托盘，进程与 API 继续工作；
    * 从托盘菜单退出：允许窗口真正关闭，随后入口清理服务并结束进程；
    * 服务停止或托盘不可用时恢复普通关闭行为，避免窗口关不掉。
    """

    def __init__(self, api: Any) -> None:
        self._api = api
        self._window = None
        self._running = False
        self._hidden = False
        self._allow_close = False
        self._lock = threading.RLock()
        self._text = _tray_text("zh-CN")
        self._tray = TrayIcon(
            icon_path=_tray_icon_path(),
            tooltip=self._text["tooltip"],
            on_show=self.show_window,
            on_exit=self.exit_app,
            menu_show_text=self._text["show"],
            menu_exit_text=self._text["exit"],
        )
        self._tray_available = False
        self._tray_ready = False

    # ---- 绑定 ----
    def attach(self, window) -> None:  # noqa: ANN001 - webview.Window
        self._window = window
        window.events.closing += self._on_closing
        # 先同步一次语言，再启动托盘线程，菜单/气泡首帧就是当前语言。
        self._api.set_ui_locale_listener(self._on_locale_changed)
        self._on_locale_changed(self._api.get_ui_locale())
        self._tray_available = bool(self._tray.start())
        self._api.set_http_api_state_listener(self._on_api_state)
        self._on_api_state(
            bool(self._api.get_http_api_status().get("running"))
        )

    # ---- 界面语言 ----
    def _on_locale_changed(self, locale: str) -> None:
        text = _tray_text(locale)
        self._text = text
        self._tray.set_labels(text["show"], text["exit"])
        self._tray.set_tooltip(text["tooltip"])

    # ---- 服务状态 ----
    def _on_api_state(self, running: bool) -> None:
        with self._lock:
            self._running = bool(running)
            was_hidden = self._hidden
        if running:
            if self._tray_available:
                # 图标添加失败（例如资源管理器未运行）时退回普通关闭，避免窗口藏不起来。
                self._tray_ready = bool(self._tray.enable(self._text["tooltip"]))
            return
        self._tray_ready = False
        if self._tray_available:
            self._tray.disable()
        if was_hidden:
            # 服务已停止，托盘模式没有意义了，把窗口恢复出来。
            self.show_window()

    # ---- 窗口关闭 ----
    def _on_closing(self) -> bool:
        with self._lock:
            if self._allow_close or not self._running or not self._tray_ready:
                return True
        if self._window is None:
            return True
        # 先让 pywebview 取消本次关闭，再交由后台线程隐藏窗口：在 FormClosing
        # 回调里同步调用 Hide() 可能被正在进行的关闭流程覆盖。
        threading.Thread(
            target=self._hide_to_tray, name="xb-tray-hide", daemon=True
        ).start()
        return False

    def _hide_to_tray(self) -> None:
        with self._lock:
            window = self._window
        if window is None:
            return
        try:
            window.hide()
        except Exception:  # noqa: BLE001 - 隐藏失败时直接退出，避免窗口关不掉
            self.exit_app()
            return
        with self._lock:
            self._hidden = True
            text = self._text
        self._tray.notify(text["notice_title"], text["notice_body"])

    def show_window(self) -> None:
        with self._lock:
            window = self._window
            self._hidden = False
        if window is None:
            return
        try:
            window.show()
            window.restore()
            focus_window(config.APP_TITLE)
        except Exception:  # noqa: BLE001
            pass

    def exit_app(self) -> None:
        """托盘菜单「退出」：这里才是真正关闭软件。"""
        with self._lock:
            self._allow_close = True
            window = self._window
        if window is None:
            return
        try:
            window.destroy()
        except Exception:  # noqa: BLE001
            pass

    def shutdown(self) -> None:
        try:
            self._api.set_ui_locale_listener(None)
            self._api.set_http_api_state_listener(None)
        except Exception:  # noqa: BLE001
            pass
        self._tray.stop()


def _create_window(
    url: str,
    js_api: Any = None,
    background_color: str | None = None,
):  # noqa: ANN202 - webview.Window
    window = webview.create_window(
        config.APP_TITLE,
        url=url,
        js_api=js_api,
        width=1360,
        height=880,
        min_size=(1080, 720),
        background_color=background_color or config.APP_BG,
        text_select=False,
    )
    if window is None:
        raise RuntimeError("无法创建应用窗口")
    return window


def _create_main_window(
    url: str, api: Any, background_color: str | None = None
):  # noqa: ANN202 - webview.Window
    window = _create_window(url, js_api=api, background_color=background_color)
    # 注入窗口引用，供原生文件对话框使用
    api.set_window(window)
    return window


def _apply_initial_theme(theme: str = "cyber") -> None:
    """窗口显示后先按上次主题给标题栏/边框上色，避免首帧出现系统默认配色；
    前端就绪后会再按用户持久化的主题二次同步。"""
    name = theme if theme in ("cyber", "anime") else "cyber"
    try:
        from infrastructure.window_theme import apply as apply_window_theme

        apply_window_theme(config.APP_TITLE, name)
    except Exception:  # noqa: BLE001 - 主题着色失败不影响启动
        pass
    focus_window(config.APP_TITLE)


def _run_gui(dev: bool, bootstrap: Callable[[], None] | None = None) -> None:
    webview.start(
        bootstrap,
        debug=dev,
        http_server=not dev,
        private_mode=False,
        storage_path=str(config.WEBVIEW_DIR),
    )


def main() -> None:
    single = SingleInstance(config.APP_NAME, config.APP_TITLE)
    if not single.acquire():
        try:
            single.notify_existing()
        finally:
            single.close()
        return

    dev = is_dev()
    api = None
    tray_mode: TrayMode | None = None
    try:
        url = resolve_url()

        # 关闭隐私模式并指定固定存储目录，使前端 localStorage / cookie 跨重启持久化
        # （主题、头像、昵称、通知已读等设置因此具备记忆性）。
        try:
            config.WEBVIEW_DIR.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

        # 生产模式下清理 WebView2 旧的 HTTP/代码缓存，避免前端重新构建后仍加载到旧页面
        # （只删缓存，保留 localStorage，主题/头像等设置不受影响）。
        if not dev:
            purge_web_http_cache()

        splash_page = boot_splash.page_url()
        initial_chrome = _initial_chrome_theme()
        initial_background = _theme_background(initial_chrome)
        if splash_page is not None:
            # 启动动画与主界面共用同一个窗口：先显示动画页，服务就绪后再导航到软件。
            boot_bridge = boot_splash.BootBridge()
            window = _create_window(
                splash_page, js_api=boot_bridge, background_color=initial_background
            )
            shown_at: list[float | None] = [None]

            def _on_boot_shown() -> None:
                shown_at[0] = time.monotonic()
                _apply_initial_theme(initial_chrome)

            try:
                window.events.shown += _on_boot_shown
            except Exception:  # noqa: BLE001 - 个别平台无该事件时忽略
                pass

            def start_desktop() -> None:
                nonlocal api, tray_mode
                try:
                    api = build_api()
                    if window.events.closed.is_set():
                        # 启动动画期间用户已经关闭窗口，直接结束，避免继续后台构建。
                        return
                    api.set_window(window)
                    tray_mode = TrayMode(api)
                    tray_mode.attach(window)
                    single.start_listener(tray_mode.show_window)
                    window.events.shown.wait(10.0)
                    boot_splash.hold_minimum(shown_at[0] or time.monotonic())
                    boot_splash.fade_out(window)
                    # 同一个窗口：注入完整 JS API 后把页面从启动动画切换到主界面。
                    setattr(window, "_js_api", api)
                    window.load_url(url)
                    if not window.events.loaded.wait(15.0):
                        raise RuntimeError("主界面加载超时，请检查前端构建产物是否完整")
                    # 主题由启动页与前端主题仓库同步到原生标题栏，这里只确保前置焦点。
                    focus_window(config.APP_TITLE)
                except BaseException as exc:  # noqa: BLE001 - 启动失败必须可见且可退出
                    _report_startup_failure(exc, boot_bridge.locale)
                    try:
                        window.destroy()
                    except Exception:  # noqa: BLE001
                        pass

            _run_gui(dev, start_desktop)
        else:
            # 没有启动动画资源时保持旧行为：先构建服务，再创建主窗口。
            api = build_api()
            window = _create_main_window(url, api, background_color=initial_background)
            tray_mode = TrayMode(api)
            tray_mode.attach(window)
            single.start_listener(tray_mode.show_window)

            def _theme_on_shown() -> None:
                _apply_initial_theme(initial_chrome)

            try:
                window.events.shown += _theme_on_shown
            except Exception:  # noqa: BLE001 - 个别平台无该事件时忽略
                pass

            _run_gui(dev)
    finally:
        try:
            if tray_mode is not None:
                tray_mode.shutdown()
        finally:
            try:
                if api is not None:
                    api.shutdown()
            finally:
                # 先停止后台服务，然后在发布单实例处理程序之前，
                # 删除 data/temp 目录下的所有生成文件。下次启动时保留该目录本身。
                paths.clear_temp_directory()
                single.close()


if __name__ == "__main__":
    main()
