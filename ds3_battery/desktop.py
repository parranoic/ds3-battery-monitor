"""Native desktop window, controller polling worker and WebView bridge."""

import ctypes
from ctypes import wintypes
import logging
from pathlib import Path
import threading
from urllib.parse import urlsplit
import webbrowser

from . import __version__
from .controller_manager import create_manager
from .diagnostics import diagnostics_text
from .settings import SettingsStore


APP_NAME = "DS3 Battery Monitor"
ASSET_ROOT = Path(__file__).resolve().parent.parent / "frontend" / "out"
APP_HOST = "ds3-battery-monitor.example"
APP_URL = f"https://{APP_HOST}/index.html"
WEBVIEW_GUIDE = "https://developer.microsoft.com/microsoft-edge/webview2/"
DRIVER_GUIDE = "https://docs.nefarius.at/projects/DsHidMini/v3/How-to-Install/"
logger = logging.getLogger(__name__)


def _enable_resize_border(handle):
    """Keep the custom title bar while restoring the native resize edges."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *([ctypes.c_int] * 4), wintypes.UINT]
    style_index = -16
    thick_frame = 0x00040000
    flags = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020
    style = user32.GetWindowLongW(handle, style_index)
    user32.SetWindowLongW(handle, style_index, style | thick_frame)
    user32.SetWindowPos(handle, None, 0, 0, 0, 0, flags)


class MonitorWorker:
    def __init__(self, manager, settings, on_reading):
        self.manager = manager
        self.settings = settings
        self.on_reading = on_reading
        self.scanning = True
        self.error = None
        self._changed = threading.Event()
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._poll, name="DS3 controller monitor", daemon=True)

    def start(self):
        self._thread.start()

    def refresh(self):
        self._changed.set()

    def stop(self):
        self._stopped.set()
        self._changed.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1)

    def _poll(self):
        unexpected_error = None
        previous_error = None
        while not self._stopped.is_set():
            self._changed.clear()
            self.scanning = True
            try:
                snapshot = self.manager.refresh()
            except Exception as error:
                self.error = f"Controller scan failed. {error}"
                if self.error != previous_error:
                    logger.exception("Error while polling controllers")
                    previous_error = self.error
            else:
                self.error = None
                if snapshot.error != previous_error:
                    if snapshot.error:
                        logger.warning("%s", snapshot.error)
                    else:
                        logger.info("Controller enumeration recovered")
                    previous_error = snapshot.error
                try:
                    self.on_reading(snapshot)
                    unexpected_error = None
                except Exception as error:
                    if str(error) != unexpected_error:
                        logger.exception("Could not update the Windows tray")
                        unexpected_error = str(error)
            finally:
                self.scanning = False
            self._changed.wait(self.settings.snapshot().refreshInterval)


class DesktopBridge:
    """The only methods exposed to the bundled frontend."""

    def __init__(self, host):
        self._host = host

    def get_snapshot(self):
        host = self._host
        snapshot = host.manager.snapshot().to_dict()
        if host.worker.error:
            snapshot["error"] = host.worker.error
            for controller in snapshot["controllers"]:
                controller.update(approximatePercentage=None, freshness="stale", charging=False, fullyCharged=False,
                                  batteryLevel="unknown", rawBatteryStatus=None)
        return {
            **snapshot, "version": __version__, "scanning": host.worker.scanning,
            "settings": host.settings.snapshot().to_dict(), "settingsRequest": host.settings_request,
        }

    def update_settings(self, changes):
        settings = self._host.settings.update(changes)
        if {"refreshInterval", "showPercentage"} & changes.keys():
            self._host.worker.refresh()
        return settings.to_dict()

    def reset_settings(self):
        settings = self._host.settings.reset()
        self._host.worker.refresh()
        return settings.to_dict()

    def action(self, name):
        host = self._host
        actions = {
            "minimize": host.minimize,
            "maximize": host.maximize,
            "close": host.close,
            "refresh": host.worker.refresh,
            "exit": host.exit,
            "open_driver_guide": lambda: webbrowser.open(DRIVER_GUIDE),
        }
        if name not in actions:
            raise ValueError("Unknown desktop action.")
        actions[name]()
        return True

    def copy_diagnostics(self):
        return self._host.copy_diagnostics()


class _ExplicitApiOnly:
    # pywebview can resolve names against js_api as well as exposed functions.
    # Supply an object with no readable attributes and register explicit functions.
    def __dir__(self):
        return []

    def __getattribute__(self, _name):
        raise AttributeError


class DesktopHost:
    def __init__(self, demo, profile):
        from .notifications import NotificationTracker
        from .startup import set_start_with_windows, start_with_windows_enabled
        from .tray import Tray

        self.demo = demo
        self.profile = profile
        self.manager = create_manager(demo=demo)
        self.settings = SettingsStore(
            profile / ("demo-settings.json" if demo else "settings.json"),
            set_startup=None if demo else set_start_with_windows,
            get_startup=None if demo else start_with_windows_enabled,
        )
        self.tray = Tray(on_open=self.show, on_refresh=self._refresh, on_settings=self.show_settings, on_exit=self.exit)
        self.notifications = NotificationTracker()
        self.worker = MonitorWorker(self.manager, self.settings, self._publish)
        self.window = None
        self.settings_request = 0
        self._exiting = False
        self._maximized = False
        self._power_events = None
        self._startup_error = None

    def _refresh(self):
        self.worker.refresh()

    def _publish(self, snapshot):
        controllers = [item.to_dict() for item in snapshot.controllers]
        settings = self.settings.snapshot()
        if self.tray.available:
            self.tray.update(controllers, show_percentage=settings.showPercentage)
            if not self.demo and not snapshot.error:
                self.notifications.update(controllers, settings.to_dict(), self.tray.notify)

    def show(self):
        if self.window is not None and not self._exiting:
            self.window.show()
            self.window.restore()
            self._activate()

    def _activate(self):
        from System import Action

        native = self.window.native
        if native is not None and not native.IsDisposed:
            native.BeginInvoke(Action(native.Activate))

    def show_settings(self):
        self.settings_request += 1
        self.show()

    def minimize(self):
        if self.tray.available and self.settings.snapshot().minimizeToTray:
            self.window.hide()
        else:
            self.window.minimize()

    def maximize(self):
        if self._maximized:
            self.window.restore()
        else:
            self.window.maximize()

    def close(self):
        if self.tray.available and self.settings.snapshot().closeToTray:
            self.window.hide()
        else:
            self.exit()

    def exit(self):
        if self.window is not None and not self._exiting:
            self._exiting = True
            self.window.destroy()

    def _on_native_close(self):
        if not self._exiting and self.tray.available and self.settings.snapshot().closeToTray:
            self.window.hide()
            return False  # Cancel WinForms closing while it remains in the tray.
        self._exiting = True
        return True

    def _on_native_minimize(self):
        if self.tray.available and self.settings.snapshot().minimizeToTray and not self._exiting:
            self.window.hide()

    def _set_maximized(self):
        self._maximized = True

    def _set_restored(self):
        self._maximized = False

    def _resume(self, _sender, event):
        if str(event.Mode) == "Resume":
            self.worker.refresh()

    def copy_diagnostics(self):
        from System import Action
        from System.Windows.Forms import Clipboard

        text = diagnostics_text(self.manager.snapshot())
        try:
            self.window.native.Invoke(Action(lambda: Clipboard.SetText(text)))
        except Exception:
            logger.exception("Could not copy diagnostics to the Windows clipboard")
            return False
        return True

    def _secure_window(self):
        from Microsoft.Win32 import SystemEvents

        native = self.window.native
        _enable_resize_border(native.Handle.ToInt64())
        native.FormClosing += self._permit_system_exit
        control = native.webview
        control.NavigationStarting += self._permit_local_navigation
        # Map the bundled folder before pywebview issues its first navigation.
        self._initialize_webview = native.browser.on_webview_ready
        control.CoreWebView2InitializationCompleted -= self._initialize_webview
        control.CoreWebView2InitializationCompleted += self._map_assets
        SystemEvents.PowerModeChanged += self._resume
        self._power_events = SystemEvents

    def _map_assets(self, control, event):
        from Microsoft.Web.WebView2.Core import CoreWebView2HostResourceAccessKind
        from System import Action

        try:
            if not event.IsSuccess:
                raise RuntimeError(str(event.InitializationException))
            core = control.CoreWebView2
            core.SetVirtualHostNameToFolderMapping(APP_HOST, str(ASSET_ROOT), CoreWebView2HostResourceAccessKind.Deny)
            self._initialize_webview(control, event)
            core.WebResourceRequested += self._permit_local_resource
        except Exception as error:
            logger.exception("WebView2 could not initialize the application frontend")
            self._startup_error = f"Could not open the WebView2 frontend. Check the installed runtime and local profile. {error}"
            self.window.native.BeginInvoke(Action(self.exit))

    def _permit_system_exit(self, _sender, event):
        if str(event.CloseReason) in ("WindowsShutDown", "TaskManagerClosing", "ApplicationExitCall"):
            self._exiting = True
            event.Cancel = False

    def _permit_local_resource(self, core, event):
        uri = urlsplit(str(event.Request.Uri))
        if (uri.scheme, uri.netloc) != ("https", APP_HOST) and uri.scheme not in ("data", "about"):
            event.Response = core.Environment.CreateWebResourceResponse(None, 403, "Blocked", "")

    def _permit_local_navigation(self, _sender, event):
        uri = urlsplit(str(event.Uri))
        if (uri.scheme, uri.netloc) != ("https", APP_HOST) and str(event.Uri) != "about:blank":
            event.Cancel = True

    def run(self, webview):
        initial = self.settings.snapshot()
        tray_ready = self.tray.start()
        bridge = DesktopBridge(self)
        try:
            self.window = webview.create_window(
                APP_NAME, APP_URL, js_api=_ExplicitApiOnly(),
                width=860, height=650, min_size=(360, 390), background_color="#1b1e23",
                frameless=True, easy_drag=False, text_select=True,
                hidden=initial.startMinimized and initial.minimizeToTray and tray_ready,
                minimized=initial.startMinimized and not (initial.minimizeToTray and tray_ready),
            )
            self.window.expose(
                bridge.get_snapshot, bridge.update_settings, bridge.reset_settings, bridge.action, bridge.copy_diagnostics,
            )
            self.window.events.before_show += self._secure_window
            self.window.events.closing += self._on_native_close
            self.window.events.minimized += self._on_native_minimize
            self.window.events.maximized += self._set_maximized
            self.window.events.restored += self._set_restored
            self.worker.start()
            webview.start(gui="edgechromium", storage_path=str(self.profile / "WebView2"), private_mode=False)
            if self._startup_error:
                raise RuntimeError(self._startup_error)
        finally:
            if self._power_events is not None:
                self._power_events.PowerModeChanged -= self._resume
            self.worker.stop()
            self.tray.stop()


def run_desktop(demo, profile):
    if not (ASSET_ROOT / "index.html").is_file():
        raise RuntimeError("The compiled frontend is missing. Restore frontend/out from the source ZIP or rebuild it.")
    import webview
    from webview.platforms import winforms

    if not winforms.is_chromium:
        raise RuntimeError(f"Microsoft Edge WebView2 Runtime is required. Install it from {WEBVIEW_GUIDE}")
    webview.settings["ALLOW_DOWNLOADS"] = False
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    DesktopHost(demo, profile).run(webview)
