"""Start the desktop host or run a one-time diagnostics scan."""

import argparse
import ctypes
import logging
import sys

from . import __version__
from .controller_manager import create_manager
from .diagnostics import configure_logging, diagnostics_text
from .settings import profile_path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Monitor PlayStation 3 controller batteries on Windows.")
    parser.add_argument("--diagnostics", "--scan", action="store_true", help="print a one-time JSON scan and exit")
    parser.add_argument("--demo", action="store_true", help="explicitly use demonstration controllers")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    if args.diagnostics:
        snapshot = create_manager(demo=args.demo).refresh()
        report = diagnostics_text(snapshot)
        if sys.stdout is None and sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(None, report, "DS3 Battery Monitor Diagnostics", 0)
        else:
            print(report)
        return int(snapshot.error is not None)

    if sys.platform != "win32":
        parser.error("The desktop app requires Windows 10 or 11.")

    profile = profile_path()
    configure_logging(profile)
    try:
        from .desktop import run_desktop

        run_desktop(args.demo, profile)
    except Exception as error:
        logging.exception("The desktop app could not start")
        message = f"{error}\n\nLog location: {profile / 'monitor.log'}"
        if sys.stderr is not None:
            print(message, file=sys.stderr)
        ctypes.windll.user32.MessageBoxW(None, message, "DS3 Battery Monitor", 0x10)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
