"""Windows 系统托盘图标（Shell_NotifyIcon）。

API 服务运行在桌面进程内；一旦用户关闭主窗口，进程必须继续驻留后台，外部调用
才能保持可用。pywebview 没有内置托盘支持，这里用 ctypes 直接调用 Win32 API：

* 在独立线程创建隐藏窗口并运行自己的消息循环，不占用 pywebview 的 GUI 线程；
* 托盘图标只在「托盘模式」开启时出现（API 服务运行期间）；
* 右键菜单提供「显示主界面 / 退出 XB-SVCB」，只有菜单退出才会真正结束进程。

不依赖 pythonnet / pystray 等额外组件；非 Windows 平台全部为 no-op。
"""

from __future__ import annotations

import ctypes
import os
import threading
from collections.abc import Callable
from pathlib import Path

# ---- Win32 常量 ----
_WM_DESTROY = 0x0002
_WM_CLOSE = 0x0010
_WM_NULL = 0x0000
_WM_LBUTTONUP = 0x0202
_WM_LBUTTONDBLCLK = 0x0203
_WM_RBUTTONUP = 0x0205
_WM_CONTEXTMENU = 0x007B

_WM_APP = 0x8000
_WM_TRAY_CALLBACK = _WM_APP + 1
_WM_APPLY_STATE = _WM_APP + 2

_NIF_MESSAGE = 0x00000001
_NIF_ICON = 0x00000002
_NIF_TIP = 0x00000004
_NIF_INFO = 0x00000010
_NIF_SHOWTIP = 0x00000080

_NIM_ADD = 0
_NIM_MODIFY = 1
_NIM_DELETE = 2
_NIIF_INFO = 0x00000001

_IMAGE_ICON = 1
_LR_LOADFROMFILE = 0x00000010
_IDI_APPLICATION = 32512
_SM_CXSMICON = 49
_SM_CYSMICON = 50

_MF_STRING = 0x00000000
_MF_SEPARATOR = 0x00000800
_TPM_RETURNCMD = 0x0100
_TPM_RIGHTBUTTON = 0x0002
_TPM_NONOTIFY = 0x0080

_WS_EX_TOOLWINDOW = 0x00000080

_MENU_SHOW = 1001
_MENU_EXIT = 1002

_MAX_TIP = 127

_IS_WINDOWS = os.name == "nt"


if _IS_WINDOWS:  # pragma: no cover - 仅 Windows 导入时执行
    from ctypes import wintypes as _wt

    _LRESULT = ctypes.c_ssize_t
    _WNDPROC = ctypes.WINFUNCTYPE(
        _LRESULT, _wt.HWND, _wt.UINT, _wt.WPARAM, _wt.LPARAM
    )

    class _WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", _wt.UINT),
            ("lpfnWndProc", _WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", _wt.HINSTANCE),
            ("hIcon", _wt.HICON),
            ("hCursor", _wt.HANDLE),
            ("hbrBackground", _wt.HBRUSH),
            ("lpszMenuName", _wt.LPCWSTR),
            ("lpszClassName", _wt.LPCWSTR),
        ]

    class _GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_ulong),
            ("Data2", ctypes.c_ushort),
            ("Data3", ctypes.c_ushort),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class _NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", _wt.DWORD),
            ("hWnd", _wt.HWND),
            ("uID", _wt.UINT),
            ("uFlags", _wt.UINT),
            ("uCallbackMessage", _wt.UINT),
            ("hIcon", _wt.HICON),
            ("szTip", _wt.WCHAR * 128),
            ("dwState", _wt.DWORD),
            ("dwStateMask", _wt.DWORD),
            ("szInfo", _wt.WCHAR * 256),
            ("uTimeoutOrVersion", _wt.UINT),
            ("szInfoTitle", _wt.WCHAR * 64),
            ("dwInfoFlags", _wt.DWORD),
            ("guidItem", _GUID),
            ("hBalloonIcon", _wt.HICON),
        ]

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    _user32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
    _user32.RegisterClassW.restype = _wt.ATOM
    _kernel32.GetModuleHandleW.argtypes = [_wt.LPCWSTR]
    _kernel32.GetModuleHandleW.restype = _wt.HINSTANCE
    _user32.CreateWindowExW.argtypes = [
        _wt.DWORD,
        _wt.LPCWSTR,
        _wt.LPCWSTR,
        _wt.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        _wt.HWND,
        _wt.HMENU,
        _wt.HINSTANCE,
        _wt.LPVOID,
    ]
    _user32.CreateWindowExW.restype = _wt.HWND
    _user32.DefWindowProcW.argtypes = [
        _wt.HWND,
        _wt.UINT,
        _wt.WPARAM,
        _wt.LPARAM,
    ]
    _user32.DefWindowProcW.restype = _LRESULT
    _user32.DestroyWindow.argtypes = [_wt.HWND]
    _user32.DestroyWindow.restype = _wt.BOOL
    _user32.GetMessageW.argtypes = [
        ctypes.POINTER(_wt.MSG),
        _wt.HWND,
        _wt.UINT,
        _wt.UINT,
    ]
    _user32.GetMessageW.restype = _wt.BOOL
    _user32.TranslateMessage.argtypes = [ctypes.POINTER(_wt.MSG)]
    _user32.DispatchMessageW.argtypes = [ctypes.POINTER(_wt.MSG)]
    _user32.DispatchMessageW.restype = _LRESULT
    _user32.PostMessageW.argtypes = [_wt.HWND, _wt.UINT, _wt.WPARAM, _wt.LPARAM]
    _user32.PostMessageW.restype = _wt.BOOL
    _user32.PostQuitMessage.argtypes = [ctypes.c_int]
    _user32.RegisterWindowMessageW.argtypes = [_wt.LPCWSTR]
    _user32.RegisterWindowMessageW.restype = _wt.UINT
    _user32.LoadImageW.argtypes = [
        _wt.HINSTANCE,
        _wt.LPCWSTR,
        _wt.UINT,
        ctypes.c_int,
        ctypes.c_int,
        _wt.UINT,
    ]
    _user32.LoadImageW.restype = _wt.HANDLE
    _user32.LoadIconW.argtypes = [_wt.HINSTANCE, _wt.LPVOID]
    _user32.LoadIconW.restype = _wt.HICON
    _user32.DestroyIcon.argtypes = [_wt.HICON]
    _user32.DestroyIcon.restype = _wt.BOOL
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _user32.GetSystemMetrics.restype = ctypes.c_int
    _user32.CreatePopupMenu.restype = _wt.HMENU
    _user32.AppendMenuW.argtypes = [_wt.HMENU, _wt.UINT, ctypes.c_size_t, _wt.LPCWSTR]
    _user32.AppendMenuW.restype = _wt.BOOL
    _user32.SetMenuDefaultItem.argtypes = [_wt.HMENU, _wt.UINT, _wt.UINT]
    _user32.SetMenuDefaultItem.restype = _wt.BOOL
    _user32.DestroyMenu.argtypes = [_wt.HMENU]
    _user32.DestroyMenu.restype = _wt.BOOL
    _user32.TrackPopupMenu.argtypes = [
        _wt.HMENU,
        _wt.UINT,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        _wt.HWND,
        _wt.LPVOID,
    ]
    _user32.TrackPopupMenu.restype = _wt.UINT
    _user32.GetCursorPos.argtypes = [ctypes.POINTER(_wt.POINT)]
    _user32.GetCursorPos.restype = _wt.BOOL
    _user32.SetForegroundWindow.argtypes = [_wt.HWND]
    _user32.SetForegroundWindow.restype = _wt.BOOL
    _shell32.Shell_NotifyIconW.argtypes = [
        _wt.DWORD,
        ctypes.POINTER(_NOTIFYICONDATAW),
    ]
    _shell32.Shell_NotifyIconW.restype = _wt.BOOL


class TrayIcon:
    """一个可在独立线程运行的系统托盘图标。

    所有公开方法都可以从任意线程调用；真正的图标操作会串行化到托盘线程
    （通过 ``PostMessage`` 唤醒），因此不会和 pywebview 的 GUI 线程互相阻塞。
    """

    def __init__(
        self,
        *,
        icon_path: str | Path | None,
        tooltip: str,
        on_show: Callable[[], None],
        on_exit: Callable[[], None],
        menu_show_text: str = "显示主界面",
        menu_exit_text: str = "退出 XB-SVCB",
    ) -> None:
        self._icon_path = str(icon_path) if icon_path else ""
        self._tooltip = tooltip[:_MAX_TIP]
        self._menu_show_text = menu_show_text
        self._menu_exit_text = menu_exit_text
        self._on_show = on_show
        self._on_exit = on_exit

        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._state_applied = threading.Event()
        self._hwnd: int | None = None
        self._icon = None
        self._menu = None
        self._icon_added = False
        self._enabled = False
        self._ok = False
        self._labels_dirty = False
        self._pending_notice: tuple[str, str] | None = None
        self._taskbar_created = 0
        self._wndproc = None
        self._class_name = f"XbSvcbTrayWindow_{os.getpid()}_{id(self):x}"

    # ---- 生命周期 ----
    @property
    def available(self) -> bool:
        return _IS_WINDOWS

    def start(self, timeout: float = 3.0) -> bool:
        """启动托盘线程并等待隐藏窗口就绪。"""
        if not _IS_WINDOWS:
            return False
        with self._lock:
            thread = self._thread
            if thread is not None and thread.is_alive():
                return True
            self._ready.clear()
            self._ok = False
            self._thread = threading.Thread(
                target=self._run, name="xb-tray", daemon=True
            )
            self._thread.start()
        return self._ready.wait(timeout) and self._ok

    def stop(self, timeout: float = 2.0) -> None:
        """移除托盘图标并结束托盘线程。"""
        if not _IS_WINDOWS:
            return
        with self._lock:
            hwnd = self._hwnd
            thread = self._thread
            self._thread = None
        if hwnd:
            _user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0)
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)

    # ---- 托盘模式 ----
    def enable(self, tooltip: str | None = None, timeout: float = 1.5) -> bool:
        """显示托盘图标；返回图标是否真正添加成功。"""
        if not _IS_WINDOWS:
            return False
        with self._lock:
            self._enabled = True
            if tooltip:
                self._tooltip = tooltip[:_MAX_TIP]
            self._state_applied.clear()
        self._wake()
        self._state_applied.wait(timeout)
        with self._lock:
            return self._icon_added

    def disable(self) -> None:
        with self._lock:
            self._enabled = False
        self._wake()

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    def set_labels(self, show_text: str, exit_text: str) -> None:
        """更新托盘菜单文案（界面语言切换时调用），菜单在托盘线程重建。"""
        with self._lock:
            if (show_text, exit_text) == (self._menu_show_text, self._menu_exit_text):
                return
            self._menu_show_text = show_text
            self._menu_exit_text = exit_text
            self._labels_dirty = True
        self._wake()

    def set_tooltip(self, tooltip: str) -> None:
        with self._lock:
            self._tooltip = tooltip[:_MAX_TIP]
        self._wake()

    def notify(self, title: str, message: str) -> None:
        """在托盘气泡里显示一条提示（图标未显示时忽略）。"""
        with self._lock:
            if not self._enabled:
                return
            self._pending_notice = (title, message)
        self._wake()

    # ---- 内部实现 ----
    def _wake(self) -> None:
        with self._lock:
            hwnd = self._hwnd
            thread = self._thread
        if hwnd and thread is not None and thread.is_alive():
            _user32.PostMessageW(hwnd, _WM_APPLY_STATE, 0, 0)

    def _run(self) -> None:  # pragma: no cover - 需要真实 Windows 桌面
        try:
            self._create()
            self._ready.set()
            with self._lock:
                hwnd = self._hwnd
            if not hwnd:
                return
            self._apply_state()
            msg = _wt.MSG()
            while True:
                result = _user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result <= 0:
                    break
                _user32.TranslateMessage(ctypes.byref(msg))
                _user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:  # noqa: BLE001 - 托盘失败不应影响桌面主流程
            pass
        finally:
            self._remove_icon()
            self._destroy_menu()
            self._destroy_window()
            self._destroy_icon_handle()
            with self._lock:
                self._hwnd = None
            self._ready.set()

    def _create(self) -> None:
        self._wndproc = _WNDPROC(self._handle_message)
        hinstance = _kernel32.GetModuleHandleW(None)
        wc = _WNDCLASSW()
        wc.style = 0
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinstance
        wc.lpszClassName = self._class_name
        if not _user32.RegisterClassW(ctypes.byref(wc)):
            error = ctypes.get_last_error()
            if error not in (0, 1410):  # 1410: class already exists
                return
        hwnd = _user32.CreateWindowExW(
            _WS_EX_TOOLWINDOW,
            self._class_name,
            "XB-SVCB Tray",
            0,
            0,
            0,
            0,
            0,
            None,
            None,
            hinstance,
            None,
        )
        if not hwnd:
            return
        with self._lock:
            self._hwnd = hwnd
            self._ok = True
        self._taskbar_created = _user32.RegisterWindowMessageW("TaskbarCreated")
        self._icon = self._load_icon()
        self._menu = self._build_menu()

    def _load_icon(self):
        cx = _user32.GetSystemMetrics(_SM_CXSMICON) or 16
        cy = _user32.GetSystemMetrics(_SM_CYSMICON) or 16
        if self._icon_path and Path(self._icon_path).is_file():
            handle = _user32.LoadImageW(
                None,
                self._icon_path,
                _IMAGE_ICON,
                cx,
                cy,
                _LR_LOADFROMFILE,
            )
            if handle:
                return handle
        return _user32.LoadIconW(None, ctypes.c_void_p(_IDI_APPLICATION))

    def _build_menu(self):
        menu = _user32.CreatePopupMenu()
        if not menu:
            return None
        _user32.AppendMenuW(menu, _MF_STRING, _MENU_SHOW, self._menu_show_text)
        _user32.AppendMenuW(menu, _MF_SEPARATOR, 0, None)
        _user32.AppendMenuW(menu, _MF_STRING, _MENU_EXIT, self._menu_exit_text)
        _user32.SetMenuDefaultItem(menu, _MENU_SHOW, 0)
        return menu

    def _handle_message(self, hwnd, message, wparam, lparam):
        try:
            if message == self._taskbar_created and self._taskbar_created:
                # Explorer 重启后任务栏图标会丢失，需要重新添加。
                self._icon_added = False
                self._apply_state()
                return 0
            if message == _WM_TRAY_CALLBACK:
                event = int(lparam) & 0xFFFF
                if event in (_WM_LBUTTONUP, _WM_LBUTTONDBLCLK):
                    self._dispatch(self._on_show)
                elif event in (_WM_RBUTTONUP, _WM_CONTEXTMENU):
                    self._show_menu()
                return 0
            if message == _WM_APPLY_STATE:
                self._apply_state()
                return 0
            if message == _WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                return 0
            if message == _WM_DESTROY:
                _user32.PostQuitMessage(0)
                return 0
        except Exception:  # noqa: BLE001 - 回调异常不应打死消息循环
            pass
        return _user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _show_menu(self) -> None:
        with self._lock:
            menu = self._menu
            hwnd = self._hwnd
        if not menu or not hwnd:
            return
        point = _wt.POINT()
        if not _user32.GetCursorPos(ctypes.byref(point)):
            return
        # TrackPopupMenu 需要窗口位于前台，否则点菜单外部无法消失。
        _user32.SetForegroundWindow(hwnd)
        command = _user32.TrackPopupMenu(
            menu,
            _TPM_RETURNCMD | _TPM_RIGHTBUTTON | _TPM_NONOTIFY,
            point.x,
            point.y,
            0,
            hwnd,
            None,
        )
        _user32.PostMessageW(hwnd, _WM_NULL, 0, 0)
        if command == _MENU_SHOW:
            self._dispatch(self._on_show)
        elif command == _MENU_EXIT:
            self._dispatch(self._on_exit)

    @staticmethod
    def _dispatch(callback: Callable[[], None] | None) -> None:
        if callback is None:
            return
        # 回调可能阻塞（例如等待 GUI 线程关闭窗口），放到独立线程避免卡住菜单。
        threading.Thread(target=callback, name="xb-tray-action", daemon=True).start()

    def _nid(self):
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        with self._lock:
            nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uCallbackMessage = _WM_TRAY_CALLBACK
        nid.hIcon = self._icon
        nid.szTip = self._tooltip
        return nid

    def _apply_state(self) -> None:  # pragma: no cover - 需要真实 Windows 桌面
        try:
            with self._lock:
                enabled = self._enabled
                notice = self._pending_notice
                labels_dirty = self._labels_dirty
                self._pending_notice = None
                self._labels_dirty = False
            if labels_dirty:
                self._destroy_menu()
                with self._lock:
                    self._menu = self._build_menu()
            if enabled:
                if not self._icon_added:
                    self._add_icon()
                else:
                    self._update_icon()
                if notice:
                    self._show_balloon(*notice)
            elif self._icon_added:
                self._remove_icon()
        finally:
            self._state_applied.set()

    def _add_icon(self) -> None:  # pragma: no cover - 需要真实 Windows 桌面
        nid = self._nid()
        nid.uFlags = _NIF_MESSAGE | _NIF_ICON | _NIF_TIP | _NIF_SHOWTIP
        with self._lock:
            self._icon_added = bool(
                _shell32.Shell_NotifyIconW(_NIM_ADD, ctypes.byref(nid))
            )

    def _update_icon(self) -> None:  # pragma: no cover - 需要真实 Windows 桌面
        nid = self._nid()
        nid.uFlags = _NIF_TIP
        _shell32.Shell_NotifyIconW(_NIM_MODIFY, ctypes.byref(nid))

    def _show_balloon(self, title: str, message: str) -> None:  # pragma: no cover
        nid = self._nid()
        nid.uFlags = _NIF_INFO
        nid.szInfoTitle = title[:63]
        nid.szInfo = message[:255]
        nid.dwInfoFlags = _NIIF_INFO
        nid.uTimeoutOrVersion = 5000
        _shell32.Shell_NotifyIconW(_NIM_MODIFY, ctypes.byref(nid))

    def _remove_icon(self) -> None:  # pragma: no cover - 需要真实 Windows 桌面
        with self._lock:
            added = self._icon_added
            self._icon_added = False
        if not added:
            return
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        _shell32.Shell_NotifyIconW(_NIM_DELETE, ctypes.byref(nid))

    def _destroy_window(self) -> None:  # pragma: no cover - 需要真实 Windows 桌面
        with self._lock:
            hwnd = self._hwnd
        if hwnd:
            _user32.DestroyWindow(hwnd)

    def _destroy_menu(self) -> None:  # pragma: no cover - 需要真实 Windows 桌面
        with self._lock:
            menu = self._menu
            self._menu = None
        if menu:
            _user32.DestroyMenu(menu)

    def _destroy_icon_handle(self) -> None:  # pragma: no cover - 需要真实 Windows 桌面
        with self._lock:
            icon = self._icon
            self._icon = None
        if icon:
            _user32.DestroyIcon(icon)
