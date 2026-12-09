# Third-party notices

## Controller integration

`ds3_battery/windows.py` and the DsHidMini normalization in `ds3_battery/battery.py` adapt the discovery, driver property definitions, and battery states in DsHidMini ControlApp and SDK. The upstream author is Benjamin Höglinger-Stelzer (Nefarius). The reference release is v3.28.0 at `b9f9dcba719b1c70261236fb6f37113a84dc38f5`. The adaptation uses Python ctypes, Windows SetupAPI, a read-only USB discovery fallback, and this application's model. It retains the upstream BSD-3-Clause notice and disclaimer. [License](licenses/DsHidMini.txt) · [Release](https://github.com/nefarius/DsHidMini/releases/tag/setup-v3.28.0) · [SDK property definitions](https://github.com/nefarius/DsHidMini/blob/master/SDK/Nefarius.DsHidMini.IPC/Models/Drivers/DsHidMiniDriver.cs)

DsHidMini and BthPS3 are separately installed system drivers. Their Windows installers are distributed by their respective projects. [DsHidMini](https://github.com/nefarius/DsHidMini) · [BthPS3](https://github.com/nefarius/BthPS3)

## Frontend and artwork

The React components, CSS, design, controller illustration, and web icons come from the supplied v0 archive. The archive identifies the image as `public/dualshock-3.png` and contains no separate artwork credit or license. The MIT license for application code does not grant rights to Sony marks or any rights that a redistributor may need for the provided image. The executable battery icon and tray artwork were created for this application. The interface uses Windows system fonts and Lucide icons. Frontend manifests and dependency notices are included with the source and build.

## Desktop runtime

The portable ZIP includes CPython under its Python Software Foundation licenses, pywebview under the BSD 3-Clause License, Python.NET under the MIT license, and their runtime dependencies. The release includes the relevant notices under `licenses/`, plus a PyInstaller bootloader exception notice. The Microsoft WebView2 SDK redistributable loader is included under Microsoft's terms. The WebView2 Runtime itself is supplied by Microsoft and uses Microsoft's separate distribution terms. [Python](https://docs.python.org/3/license.html) · [pywebview](https://github.com/r0x0r/pywebview) · [Python.NET](https://github.com/pythonnet/pythonnet) · [PyInstaller license](https://pyinstaller.org/en/stable/license.html) · [WebView2 distribution](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution)
