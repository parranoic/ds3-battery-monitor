"""Manage this application's per-user Windows startup registration."""

import subprocess
import sys
from pathlib import Path


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "DS3BatteryMonitor"


def _startup_command() -> str:
    executable = Path(sys.executable)
    if getattr(sys, "frozen", False):
        arguments = [str(executable)]
    else:
        pythonw = executable.with_name("pythonw.exe")
        main_script = Path(__file__).resolve().parent.parent / "main.py"
        arguments = [str(pythonw if pythonw.is_file() else executable), str(main_script)]
    return subprocess.list2cmdline(arguments)


def start_with_windows_enabled() -> bool:
    """Return whether the current executable or source folder is registered."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            command, value_type = winreg.QueryValueEx(key, VALUE_NAME)
    except FileNotFoundError:
        return False
    return value_type == winreg.REG_SZ and command.casefold() == _startup_command().casefold()


def set_start_with_windows(enabled: bool) -> None:
    """Change this application's Run entry. Let callers show registration errors."""
    import winreg

    if enabled:
        command = _startup_command()
        if len(command.encode("utf-16-le")) // 2 > 260:
            raise ValueError("Windows startup registration requires a shorter application path.")
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)
        return

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except FileNotFoundError:
        pass
