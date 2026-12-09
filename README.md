# DS3 Battery Monitor

A Windows desktop app that automatically finds DualShock 3 controllers and displays their approximate battery level and charging status. It supports multiple controllers, a system tray menu, battery alerts, and device diagnostics. Monitoring uses read-only Windows device properties and runs offline.

![DS3 Battery Monitor in demo mode with two controllers shown](docs/demo.png)

## Install on Windows

1. Use 64-bit Windows 10 version 1809 or later, or Windows 11. Install Microsoft Edge WebView2 Runtime if it is missing. [WebView2 download](https://developer.microsoft.com/microsoft-edge/webview2/)
2. Install DsHidMini v3 for battery readings. For wireless use, follow the Bluetooth setup with BthPS3. [Official DsHidMini setup guide](https://docs.nefarius.at/projects/DsHidMini/v3/How-to-Install/) · [BthPS3](https://github.com/nefarius/BthPS3)
3. Download `DS3-Battery-Monitor-Portable.zip` and extract the whole archive. Open `DS3BatteryMonitor.exe` and keep its `_internal` folder beside it. [Latest release](https://github.com/parranoic/ds3-battery-monitor/releases/latest)
4. Connect your controller with a mini-USB data cable, or connect a controller already paired through BthPS3. The app scans automatically.

Python is bundled in the portable release. A controller connected through Windows' generic USB driver may still appear with an **Unsupported** battery status. Install DsHidMini to make the battery property available.

## Run from source

Install 64-bit CPython 3.11 through 3.15 and run `launch.bat`. It creates a local `.venv` and installs pinned dependencies on first use. Later launches work offline. Use `setup.bat` to repair the environment. The source release and repository include the compiled frontend for launching without Node.js.

## Battery, tray, and settings

The controller reports battery tiers rather than exact percentages. Critical, Low, Medium, High, and Full display as approximately 1%, 25%, 50%, 75%, and 100%. Charging can show without a percentage. Fully charged displays 100%. An unknown, unsupported, or disconnected controller shows no current percentage. With DsHidMini, Bluetooth battery property changes may take about a minute to appear.

The notification-area icon and tooltip use the lowest known current charge across connected controllers. If none has a known level and one is charging, the icon shows charging. Right-click for Open, Refresh, Settings, and Exit. Settings control startup, tray behavior, notifications, theme, animation, percentage visibility, and polling. The default polling interval is five seconds. Windows notification settings determine whether native battery alerts are visible.

The diagnostics panel can copy the current snapshot, including device instance paths. Settings and rotating logs are stored under `%LOCALAPPDATA%\DS3BatteryMonitor`. Demo settings are stored separately. Enable Windows startup for the copy of the app you intend to keep in place.

## Diagnose and rebuild

From the source folder in Command Prompt or PowerShell:

~~~powershell
.venv\Scripts\python.exe main.py --diagnostics
.venv\Scripts\python.exe main.py --demo
.venv\Scripts\python.exe -m unittest discover -s tests -v
.\build.bat
~~~

`build.bat` prepares the pinned build dependencies, packages the existing frontend export, and writes both ZIPs to `dist/`. Regenerate `frontend/out` before packaging any frontend changes. [Frontend development instructions](frontend/README.md)

## Credits and licensing

- **DsHidMini** by Benjamin Höglinger-Stelzer (Nefarius) provided the device discovery approach, Windows property definitions, and battery states. The app adapts these from the ControlApp and SDK in v3.28.0 at commit `b9f9dcba719b1c70261236fb6f37113a84dc38f5`. The adaptation retains the upstream BSD 3-Clause notice. [Upstream release](https://github.com/nefarius/DsHidMini/releases/tag/setup-v3.28.0) · [BSD 3-Clause notice](licenses/DsHidMini.txt)
- **BthPS3** provides Bluetooth transport when installed separately. The app reads DsHidMini's Windows device properties for both USB and Bluetooth. [BthPS3 project](https://github.com/nefarius/BthPS3)
- **Desktop and frontend** use Python, pywebview with Microsoft Edge WebView2, and the supplied v0 React interface and artwork. Next.js builds the offline frontend with Tailwind CSS and Lucide icons. PyInstaller packages the portable app.

The original application code is MIT-licensed. Third-party components retain their own licenses. [MIT license](LICENSE) · [Third-party notices and artwork attribution](THIRD_PARTY_NOTICES.md)

## Hardware verification

| Path | Status |
| --- | --- |
| USB device identification via Windows SetupAPI | Verified on Windows 11 with the device using HidUsb |
| USB battery, charging, and reconnect with DsHidMini | Implemented and tested with driver fixtures. Physical verification requires DsHidMini |
| Bluetooth battery with DsHidMini and BthPS3 | Implemented and tested with driver fixtures. Physical verification requires a paired controller |
| Windows 10 and concurrent controller input in a game | Physical verification pending |

For a hardware check, follow the official setup guide, connect the controller by USB, and run `launch.bat --diagnostics`. Confirm the DsHidMini backend, USB transport, and a raw battery byte. With a partially charged controller, confirm that Charging has a blank percentage and that Fully charged appears when the driver reports completion. Unplug and reconnect it. Confirm that the monitor updates while the controller continues to work in a game or the Windows Game Controllers panel. For Bluetooth, use the upstream BthPS3 setup, unplug USB, press PS to reconnect and verify the Bluetooth transport. Allow up to a minute for the Bluetooth battery property to update.

See [DEVELOPMENT.md](DEVELOPMENT.md) for implementation and verification details and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for redistribution notices. DS3 Battery Monitor is an independent project. PlayStation, DualShock, and SIXAXIS are Sony marks.
