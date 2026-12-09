"""Validate settings received from the UI and save them in the user profile."""

import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from threading import RLock


logger = logging.getLogger(__name__)


def profile_path() -> Path:
    override = os.environ.get("DS3_BATTERY_PROFILE")
    if override:
        return Path(override).resolve()
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "DS3BatteryMonitor"


@dataclass(frozen=True, slots=True)
class Settings:
    startup: bool = False
    startMinimized: bool = False
    minimizeToTray: bool = True
    closeToTray: bool = True
    refreshInterval: int = 5
    lowNotifications: bool = True
    lowThreshold: int = 25
    chargedNotifications: bool = True
    disconnectNotifications: bool = False
    theme: str = "dark"
    showPercentage: bool = True
    animations: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


DEFAULTS = Settings()
SETTING_KEYS = {field.name for field in fields(Settings)}


def validate_setting(name: str, value):
    if name not in SETTING_KEYS:
        raise ValueError(f"Unknown setting: {name}")
    if name == "theme":
        if value in ("dark", "light", "system"):
            return value
    elif name == "refreshInterval":
        if type(value) is int and 5 <= value <= 300:
            return value
    elif name == "lowThreshold":
        if type(value) is int and 1 <= value <= 100:
            return value
    elif type(value) is bool:
        return value
    raise ValueError(f"Invalid value for {name}.")


class SettingsStore:
    def __init__(self, path: Path, set_startup=None, get_startup=None):
        self.path = path
        self._lock = RLock()
        self._set_startup = set_startup
        self._settings = self._load()
        if get_startup is not None:
            try:
                self._settings = replace(self._settings, startup=get_startup())
            except OSError as error:
                logger.warning("Could not read Windows startup registration: %s", error)

    def _load(self) -> Settings:
        try:
            stored = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return DEFAULTS
        except (OSError, ValueError) as error:
            logger.warning("Could not read settings: %s", error)
            return DEFAULTS
        if not isinstance(stored, dict):
            return DEFAULTS
        valid = {}
        for key in SETTING_KEYS & stored.keys():
            try:
                valid[key] = validate_setting(key, stored[key])
            except ValueError:
                logger.warning("Using the default for invalid stored setting %s", key)
        return replace(DEFAULTS, **valid)

    def snapshot(self) -> Settings:
        with self._lock:
            return self._settings

    def update(self, changes: dict) -> Settings:
        if not isinstance(changes, dict):
            raise ValueError("Settings updates must be a mapping.")
        valid = {key: validate_setting(key, value) for key, value in changes.items()}
        with self._lock:
            previous = self._settings
            current = replace(previous, **valid)
            if current == previous:
                return previous
            startup_changed = self._set_startup is not None and current.startup != previous.startup
            if startup_changed:
                self._set_startup(current.startup)
            try:
                self._save(current)
            except OSError:
                if startup_changed:
                    try:
                        self._set_startup(previous.startup)
                    except OSError:
                        logger.exception("Could not restore Windows startup registration")
                raise
            self._settings = current
            return current

    def reset(self) -> Settings:
        return self.update(DEFAULTS.to_dict())

    def _save(self, settings: Settings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.path.parent, prefix="settings-", suffix=".tmp", delete=False,
        ) as file:
            pending = Path(file.name)
            try:
                json.dump(settings.to_dict(), file, indent=2)
                file.write("\n")
                file.close()
                pending.replace(self.path)
            finally:
                pending.unlink(missing_ok=True)
