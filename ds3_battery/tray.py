"""Windows notification-area icon and notifications using the Shell API."""

import ctypes as ct
import logging
import struct
import threading
from collections.abc import Callable, Iterable, Mapping
from ctypes import wintypes as win
from queue import Empty, SimpleQueue
from typing import Any


APP_NAME = "DS3 Battery Monitor"
LOGGER = logging.getLogger(__name__)

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_CONTEXTMENU = 0x007B
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_TRAY = 0x8001
WM_UPDATE_TRAY = 0x8002
WM_NOTIFY = 0x8003
NIN_SELECT = 0x0400
NIN_KEYSELECT = 0x0401
NIN_BALLOONUSERCLICK = 0x0405
NIM_ADD, NIM_MODIFY, NIM_DELETE, NIM_SETFOCUS, NIM_SETVERSION = 0, 1, 2, 3, 4
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO, NIF_SHOWTIP = 1, 2, 4, 16, 128
NIIF_INFO, NIIF_RESPECT_QUIET_TIME = 1, 128
MF_STRING, MF_GRAYED, MF_SEPARATOR = 0, 1, 0x0800
TPM_RIGHTBUTTON, TPM_NONOTIFY, TPM_RETURNCMD = 0x0002, 0x0080, 0x0100


_WindowProcedure = getattr(ct, "WINFUNCTYPE", ct.CFUNCTYPE)(
    ct.c_ssize_t, win.HWND, win.UINT, win.WPARAM, win.LPARAM,
)


class _WindowClass(ct.Structure):
    _fields_ = [
        ("style", win.UINT), ("proc", _WindowProcedure),
        ("class_extra", ct.c_int), ("window_extra", ct.c_int), ("instance", win.HINSTANCE),
        ("icon", win.HICON), ("cursor", win.HANDLE), ("background", win.HBRUSH),
        ("menu_name", win.LPCWSTR), ("class_name", win.LPCWSTR),
    ]


class _Message(ct.Structure):
    _fields_ = win.MSG._fields_ + [("lPrivate", win.DWORD)]


class _NotifyIconData(ct.Structure):
    _fields_ = [
        ("size", win.DWORD), ("window", win.HWND), ("id", win.UINT), ("flags", win.UINT),
        ("callback", win.UINT), ("icon", win.HICON), ("tip", win.WCHAR * 128),
        ("state", win.DWORD), ("state_mask", win.DWORD), ("info", win.WCHAR * 256),
        ("version", win.UINT), ("title", win.WCHAR * 64), ("info_flags", win.DWORD),
        ("guid", ct.c_byte * 16), ("balloon_icon", win.HICON),
    ]


class _NotifyIconIdentifier(ct.Structure):
    _fields_ = [("size", win.DWORD), ("window", win.HWND), ("id", win.UINT), ("guid", ct.c_byte * 16)]


class _Win32:
    def __init__(self) -> None:
        user = ct.WinDLL("user32", use_last_error=True)
        shell = ct.WinDLL("shell32", use_last_error=True)
        kernel = ct.WinDLL("kernel32", use_last_error=True)

        def bind(library, name, result, *arguments):
            function = getattr(library, name)
            function.argtypes = arguments
            function.restype = result
            return function

        message = ct.POINTER(_Message)
        self.module = bind(kernel, "GetModuleHandleW", win.HINSTANCE, win.LPCWSTR)
        self.register_class = bind(user, "RegisterClassW", win.WORD, ct.POINTER(_WindowClass))
        self.unregister_class = bind(user, "UnregisterClassW", win.BOOL, win.LPCWSTR, win.HINSTANCE)
        self.create = bind(user, "CreateWindowExW", win.HWND, win.DWORD, win.LPCWSTR, win.LPCWSTR,
                           win.DWORD, ct.c_int, ct.c_int, ct.c_int, ct.c_int, win.HWND, win.HMENU,
                           win.HINSTANCE, win.LPVOID)
        self.destroy = bind(user, "DestroyWindow", win.BOOL, win.HWND)
        self.default_proc = bind(user, "DefWindowProcW", ct.c_ssize_t, win.HWND, win.UINT, win.WPARAM, win.LPARAM)
        self.register_message = bind(user, "RegisterWindowMessageW", win.UINT, win.LPCWSTR)
        self.post = bind(user, "PostMessageW", win.BOOL, win.HWND, win.UINT, win.WPARAM, win.LPARAM)
        self.get_message = bind(user, "GetMessageW", win.BOOL, message, win.HWND, win.UINT, win.UINT)
        self.translate = bind(user, "TranslateMessage", win.BOOL, message)
        self.dispatch = bind(user, "DispatchMessageW", ct.c_ssize_t, message)
        self.quit = bind(user, "PostQuitMessage", None, ct.c_int)
        self.new_menu = bind(user, "CreatePopupMenu", win.HMENU)
        self.append_menu = bind(user, "AppendMenuW", win.BOOL, win.HMENU, win.UINT, ct.c_size_t, win.LPCWSTR)
        self.default_item = bind(user, "SetMenuDefaultItem", win.BOOL, win.HMENU, win.UINT, win.UINT)
        self.show_menu = bind(user, "TrackPopupMenu", win.BOOL, win.HMENU, win.UINT, ct.c_int,
                              ct.c_int, ct.c_int, win.HWND, win.LPVOID)
        self.destroy_menu = bind(user, "DestroyMenu", win.BOOL, win.HMENU)
        self.foreground = bind(user, "SetForegroundWindow", win.BOOL, win.HWND)
        self.cursor = bind(user, "GetCursorPos", win.BOOL, ct.POINTER(win.POINT))
        self.create_icon = bind(user, "CreateIconFromResourceEx", win.HICON, win.LPVOID, win.DWORD,
                                 win.BOOL, win.DWORD, ct.c_int, ct.c_int, win.UINT)
        self.destroy_icon = bind(user, "DestroyIcon", win.BOOL, win.HICON)
        self.shell_notify = bind(shell, "Shell_NotifyIconW", win.BOOL, win.DWORD, ct.POINTER(_NotifyIconData))
        self.tray_rect = bind(shell, "Shell_NotifyIconGetRect", win.LONG,
                              ct.POINTER(_NotifyIconIdentifier), ct.POINTER(win.RECT))


def _tray_state(controllers: Iterable[Mapping[str, Any]], show_percentage: bool) -> tuple[str, tuple[int, str]]:
    active = [row for row in controllers if row["connectionStatus"] != "disconnected"]
    current = [row for row in active if row["connectionStatus"] == "connected" and row["freshness"] == "current"]
    known = [row for row in current if row["approximatePercentage"] is not None]
    if not active:
        return "No controllers connected", (0, "unknown")

    controller_label = "1 controller" if len(active) == 1 else f"{len(active)} controllers"
    if known:
        lowest = min(known, key=lambda row: row["approximatePercentage"])
        percentage = lowest["approximatePercentage"]
        level = lowest["batteryLevel"]
        detail = f"Approx. {percentage}%" if show_percentage else level.capitalize()
        if lowest["fullyCharged"]:
            detail = f"Fully charged ({detail})" if show_percentage else "Fully charged"
        if len(known) > 1:
            detail = f"Lowest: {detail}"
        return f"{controller_label} · {detail}", ((percentage + 24) // 25, level)
    if any(row["charging"] for row in current):
        return f"{controller_label} · Charging", (0, "charging")
    return f"{controller_label} · Battery unavailable", (0, "unknown")


def _icon_resource(cells: int, state: str) -> bytes:
    """Draw a 32-bit Windows icon resource with a 32-pixel battery glyph."""
    size = 32
    colors = {"critical": "ff8a9e", "low": "ffc078", "unknown": "a5aec3", "charging": "80e6b3"}
    accent = colors.get(state, "b7a3ff")
    pixels = bytearray(size * size * 4)

    def rectangle(left: int, top: int, right: int, bottom: int, color: str) -> None:
        red, green, blue = bytes.fromhex(color)
        pixel = bytes((blue, green, red, 255))
        for y in range(top, bottom):
            offset = ((size - y - 1) * size + left) * 4
            pixels[offset:offset + (right - left) * 4] = pixel * (right - left)

    rectangle(3, 8, 27, 24, accent)
    rectangle(27, 12, 31, 20, accent)
    rectangle(5, 10, 25, 22, "171b2a")
    for cell in range(cells):
        rectangle(6 + cell * 5, 12, 10 + cell * 5, 20, accent)
    if state == "charging":
        rectangle(15, 11, 19, 14, accent)
        rectangle(11, 14, 19, 17, accent)
        rectangle(11, 17, 15, 21, accent)

    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(pixels), 0, 0, 0, 0)
    and_mask = bytes(size * 4)
    return header + pixels + and_mask


def _shell_text(text: str, capacity: int) -> str:
    return text.encode("utf-16-le")[: (capacity - 1) * 2].decode("utf-16-le", errors="ignore")


class Tray:
    """Own the Shell icon and menu on a dedicated native message-loop thread."""

    def __init__(self, *, on_open: Callable[[], None], on_refresh: Callable[[], None],
                 on_settings: Callable[[], None], on_exit: Callable[[], None]) -> None:
        self._menu_items = (
            ("Open DS3 Battery Monitor", on_open), ("Refresh", on_refresh),
            ("Settings", on_settings), ("Exit", on_exit),
        )
        self._state = _tray_state((), True)
        self._ready = threading.Event()
        self._stop_requested = threading.Event()
        self._thread: threading.Thread | None = None
        self._window = None
        self._available = False
        self._modern_events = False
        self._icons: dict[tuple[int, str], int] = {}
        self._notices: SimpleQueue[tuple[str, str]] = SimpleQueue()

    @property
    def available(self) -> bool:
        return self._available

    def start(self) -> bool:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="DS3 system tray", daemon=True)
            self._thread.start()
        self._ready.wait(timeout=3)
        return self.available

    def update(self, controllers: Iterable[Mapping[str, Any]], *, show_percentage: bool = True) -> None:
        state = _tray_state(controllers, show_percentage)
        if state != self._state:
            self._state = state
            window = self._window
            if window:
                self._api.post(window, WM_UPDATE_TRAY, 0, 0)

    def notify(self, title: str, message: str) -> None:
        window = self._window
        if window and self.available:
            self._notices.put((title, message))
            self._api.post(window, WM_NOTIFY, 0, 0)

    def stop(self) -> None:
        self._stop_requested.set()
        window = self._window
        if window:
            self._api.post(window, WM_CLOSE, 0, 0)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=3)

    def _run(self) -> None:
        try:
            self._api = api = _Win32()
            instance = api.module(None)
            class_name = f"DS3BatteryMonitorTray-{id(self)}"
            procedure = _WindowProcedure(self._route_message)
            window_class = _WindowClass(proc=procedure, instance=instance, class_name=class_name)
            self._taskbar_created = api.register_message("TaskbarCreated")
            if not api.register_class(ct.byref(window_class)):
                raise ct.WinError(ct.get_last_error())
            try:
                self._window = api.create(0, class_name, APP_NAME, 0, 0, 0, 0, 0, None, None, instance, None)
                if not self._window:
                    raise ct.WinError(ct.get_last_error())
                try:
                    self._add_icon()
                    self._ready.set()
                    message = _Message()
                    while not self._stop_requested.is_set():
                        result = api.get_message(ct.byref(message), None, 0, 0)
                        if result == -1:
                            raise ct.WinError(ct.get_last_error())
                        if not result:
                            break
                        api.translate(ct.byref(message))
                        api.dispatch(ct.byref(message))
                finally:
                    self._send(NIM_DELETE)
                    window, self._window = self._window, None
                    api.destroy(window)
                    for icon in self._icons.values():
                        api.destroy_icon(icon)
                    self._icons.clear()
            finally:
                api.unregister_class(class_name, instance)
        except Exception:
            LOGGER.exception("The Windows notification area could not be initialized or updated")
        finally:
            self._available = False
            self._ready.set()

    def _send(self, action: int, **fields: Any) -> bool:
        data = _NotifyIconData(size=ct.sizeof(_NotifyIconData), window=self._window, id=1, **fields)
        return bool(self._api.shell_notify(action, ct.byref(data)))

    def _icon_fields(self) -> dict[str, Any]:
        label, variant = self._state
        if variant not in self._icons:
            resource = ct.create_string_buffer(_icon_resource(*variant))
            icon = self._api.create_icon(resource, len(resource) - 1, True, 0x00030000, 32, 32, 0)
            if not icon:
                raise ct.WinError(ct.get_last_error())
            self._icons[variant] = icon
        return {"icon": self._icons[variant], "tip": _shell_text(f"{APP_NAME} · {label}", 128)}

    def _add_icon(self) -> None:
        self._available = self._send(
            NIM_ADD, flags=NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP,
            callback=WM_TRAY, **self._icon_fields(),
        )
        if self.available:
            self._modern_events = self._send(NIM_SETVERSION, version=4)
        else:
            LOGGER.warning("Explorer did not accept the notification-area icon (Win32 error %s)", ct.get_last_error())

    def _route_message(self, window, message, wparam, lparam):
        try:
            if message == WM_CLOSE or message == WM_DESTROY:
                self._api.quit(0)
            elif message and message == self._taskbar_created:
                self._add_icon()
            elif message == WM_UPDATE_TRAY:
                if self.available:
                    self._send(NIM_MODIFY, flags=NIF_ICON | NIF_TIP | NIF_SHOWTIP, **self._icon_fields())
            elif message == WM_NOTIFY:
                try:
                    title, text = self._notices.get_nowait()
                except Empty:
                    return 0
                self._send(NIM_MODIFY, flags=NIF_INFO, info=_shell_text(text, 256),
                           title=_shell_text(title, 64), info_flags=NIIF_INFO | NIIF_RESPECT_QUIET_TIME)
            elif message == WM_TRAY:
                self._tray_action(window, lparam & 0xFFFF)
            else:
                return self._api.default_proc(window, message, wparam, lparam)
        except Exception:
            LOGGER.exception("A Windows tray operation failed")
        return 0

    def _tray_action(self, window, event: int) -> None:
        if event in (NIN_SELECT, NIN_KEYSELECT, NIN_BALLOONUSERCLICK, WM_LBUTTONUP):
            self._dispatch(self._menu_items[0][1])
        elif event == WM_CONTEXTMENU or (event == WM_RBUTTONUP and not self._modern_events):
            icon = _NotifyIconIdentifier(size=ct.sizeof(_NotifyIconIdentifier), window=window, id=1)
            bounds = win.RECT()
            point = win.POINT()
            # Mouse and keyboard menus both anchor to the icon, even when it is in overflow.
            if self._api.tray_rect(ct.byref(icon), ct.byref(bounds)) == 0:
                point.x, point.y = bounds.left, bounds.top
            else:
                self._api.cursor(ct.byref(point))
            self._show_menu(window, point)

    def _show_menu(self, window, point: win.POINT) -> None:
        api = self._api
        menu = api.new_menu()
        if not menu:
            raise ct.WinError(ct.get_last_error())
        try:
            api.append_menu(menu, MF_STRING | MF_GRAYED, 0, self._state[0])
            api.append_menu(menu, MF_SEPARATOR, 0, None)
            for index, (label, _) in enumerate(self._menu_items, 1):
                api.append_menu(menu, MF_STRING, index, label)
            api.default_item(menu, 1, False)
            api.foreground(window)
            choice = api.show_menu(menu, TPM_RIGHTBUTTON | TPM_NONOTIFY | TPM_RETURNCMD,
                                   point.x, point.y, 0, window, None)
            api.post(window, 0, 0, 0)
        finally:
            api.destroy_menu(menu)
        if 1 <= choice <= len(self._menu_items):
            self._dispatch(self._menu_items[choice - 1][1])
        else:
            self._send(NIM_SETFOCUS)

    @staticmethod
    def _dispatch(handler: Callable[[], None]) -> None:
        threading.Thread(target=handler, name="DS3 tray command", daemon=True).start()
