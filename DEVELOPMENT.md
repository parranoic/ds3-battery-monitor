# Development record

## Implementation plan

1. Review the supplied v0 archive and the existing Python monitor. Confirm local controller and WebView2 availability.
2. Expand the read-only SetupAPI backend, standardize its data contract, and test transitions with fixtures.
3. Keep the v0 React interface and static assets. Connect it to a Python desktop host through a limited WebView2 bridge.
4. Implement per-user settings, a Windows notification-area icon, notifications, diagnostics, and source setup.
5. Test the frontend and executable, assemble both releases, and record the hardware test coverage.

## Workspace and architecture

- The supplied archive contains a Next.js static export and React/TypeScript source, with CSS, local icons, a local DualShock 3 illustration, a settings dialog, a mocked controller provider, and a preview tray menu.
- The existing monitor has a read-only SetupAPI backend and a working fallback for identifying the wired USB hardware ID. The production entry point moves to the v0 React frontend.
- The development PC runs Windows 11 with x64 Python 3.13 and the Microsoft Edge WebView2 runtime. Windows enumerates a wired device with Sony VID `054C` and PID `0268`, using `input.inf` and `HidUsb`. DsHidMini battery data is currently unavailable. USB identification can be checked locally, while the supported-driver USB battery and Bluetooth paths need hardware verification.
- pywebview with Edge Chromium keeps the React and CSS implementation, uses the installed WebView2 runtime, and avoids redistributing another Chromium engine. QtWebEngine would offer an alternative with its own browser runtime and a larger redistribution footprint. WebView2 maps the bundled assets directly to a private virtual origin. This avoids Node and a listening HTTP port. The bridge exposes the desktop methods needed by the supplied interface. [WebView2 virtual host mapping](https://learn.microsoft.com/microsoft-edge/webview2/concepts/working-with-local-content)
- Settings and rotating logs use the current user's local application data. Hardware polling runs on a worker and defaults to five seconds. The React interface reads the cached snapshot separately.

## Upstream research

- DsHidMini is the selected interface. Its physical device interface and read-only battery property work independently of the chosen HID emulation mode. The Python backend adapts the official ControlApp and SDK's device discovery and battery-state definitions from release v3.28.0 at `b9f9dcba719b1c70261236fb6f37113a84dc38f5`. [Release](https://github.com/nefarius/DsHidMini/releases/tag/setup-v3.28.0) · [SDK property definitions](https://github.com/nefarius/DsHidMini/blob/master/SDK/Nefarius.DsHidMini.IPC/Models/Drivers/DsHidMiniDriver.cs)
- BthPS3 supplies the Bluetooth transport for DsHidMini. The user installs it independently when required. [BthPS3](https://github.com/nefarius/BthPS3)
- DS3 Input & Report Inspector is an MIT-licensed direct USB tool built on PyUSB. SDL's zlib-licensed PS3 driver also uses direct HID I/O and expects a compatible Windows driver. Neither supplies a simpler non-interfering battery path for this setup. Generic XInput slots may refer to other physical or virtual controllers. [DS3 Input & Report Inspector](https://github.com/lewy20041/DS3_Input_And_Report_Inspector) · [SDL PS3 HID implementation](https://github.com/libsdl-org/SDL/blob/main/src/joystick/hidapi/SDL_hidapi_ps3.c)

## Verification

- All 31 Python unit tests passed. They cover battery normalization, multiple devices, duplicate interfaces, unknown status, missing drivers, disconnection and recovery, cached snapshots, settings validation and persistence, desktop bridge serialization, notifications, tray aggregation, and per-user startup registration.
- The Next.js production build passed its TypeScript check. WebView2 checks on Windows 11 covered the live USB driver message, the explicit demo, controller selection, charging without a percentage, applying and resetting the theme, diagnostics, and a narrow window. The screenshots were visually inspected.
- Both ZIPs were built with PyInstaller 6.22.3 and checked for archive integrity and required files. The portable package carries Python and the application libraries. It uses Microsoft's separately installed WebView2 Runtime.
- Live SetupAPI diagnostics detected the physical USB controller on the generic Windows driver. This driver does not publish the DsHidMini battery property. Physical battery, charging, Bluetooth, reconnection, and concurrent game input checks remain outstanding. See the README for the manual checks.
- Explorer denied notification-area registration inside the test sandbox. The notification and tray logic passed automated checks, and the window remained accessible using ordinary minimize and close. Visible tray registration and native notification display still need an ordinary Explorer session for verification.
