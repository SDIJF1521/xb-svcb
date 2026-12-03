"""启动动画页：与软件主界面共用同一个窗口。

窗口创建时先加载 ``web/dist/splash.html`` 播放品牌动画，后端服务在后台线程构建；
就绪后由入口在**同一个窗口**里注入 JS API 并导航到主界面，动画随之切换到软件本体。
这样启动过程只有一个窗口，不会出现额外的启动小窗。

启动页会读取主界面持久化的主题（``xb-theme`` / ``xb-custom-theme``）和界面语言
（``xb-locale``），在首帧就应用同一套配色与文案；并通过 ``BootBridge`` 把原生
窗口标题栏也切换成对应主题。
"""

from __future__ import annotations

import time

import config

from .window_theme import apply as _apply_window_theme

SPLASH_PAGE = config.DIST_INDEX.parent / "splash.html"

# 启动动画至少完整播放这么久再切到主界面，避免服务构建很快时一闪而过。
MIN_VISIBLE_SECONDS = 1.2

_SUPPORTED_LOCALES = ("zh-CN", "en-US", "ja-JP")


def available() -> bool:
    """启动动画页面是否存在（随前端构建产物发布）。"""
    return SPLASH_PAGE.is_file()


def page_url() -> str | None:
    """启动动画的本地文件地址；不存在时返回 None。"""
    return str(SPLASH_PAGE) if available() else None


def hold_minimum(shown_at: float | None, minimum: float = MIN_VISIBLE_SECONDS) -> None:
    """等待启动动画播够最短时长；窗口尚未显示（None）时立即返回。"""
    if shown_at is None:
        return
    remaining = minimum - (time.monotonic() - shown_at)
    if remaining > 0:
        time.sleep(remaining)


def fade_out(window, duration: float = 0.22) -> None:  # noqa: ANN001 - webview.Window
    """导航到主界面前让启动动画淡出，避免页面切换过于生硬。"""
    try:
        if not window.events.before_load.is_set():
            return
        window.run_js("document.body.classList.add('is-leaving')")
        time.sleep(duration)
    except Exception:  # noqa: BLE001 - 淡出只是修饰性效果
        pass


class BootBridge:
    """启动动画页可用的最小 JS API。

    启动页读取持久化主题后调用 ``sync_startup``：把深/浅色映射成原生窗口主题
    并上报当前界面语言。主界面加载后，窗口的 ``_js_api`` 会被换成完整的 ``Api``。
    """

    def __init__(self) -> None:
        self.locale = "zh-CN"
        self.chrome_theme = "cyber"

    def sync_startup(self, theme: str, locale: str) -> bool:
        name = "anime" if str(theme).strip().lower() == "anime" else "cyber"
        normalized = str(locale or "").strip()
        if normalized not in _SUPPORTED_LOCALES:
            normalized = "zh-CN"
        self.chrome_theme = name
        self.locale = normalized
        try:
            return bool(_apply_window_theme(config.APP_TITLE, name))
        except Exception:  # noqa: BLE001 - 标题栏着色失败不影响启动
            return False
