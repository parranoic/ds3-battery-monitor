"""Translate observed controller transitions into native notification requests."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any


@dataclass
class _DeviceState:
    label: str
    severity: int = 0
    charging: bool = False


class NotificationTracker:
    """Track each active controller separately across successive polls."""

    def __init__(self) -> None:
        self._active: dict[str, _DeviceState] = {}

    def update(
        self,
        controllers: Iterable[Mapping[str, Any]],
        settings: Mapping[str, Any],
        notify: Callable[[str, str], None],
    ) -> None:
        active = {}
        notifications = []
        for controller in controllers:
            key = controller["id"]
            previous = self._active.get(key)
            connection = controller["connectionStatus"]
            if connection == "disconnected":
                continue
            if connection == "driver-error":
                if previous is not None:
                    active[key] = previous
                continue

            label = controller["name"]
            player = controller.get("player")
            transport = controller.get("connectionType")
            if player is not None:
                label += f" (player {player})"
            elif transport in ("USB", "Bluetooth"):
                label += f" ({transport})"
            state = previous or _DeviceState(label)
            state.label = label
            active[key] = state
            if controller["freshness"] != "current":
                continue

            charging = controller["charging"]
            if state.charging and controller["fullyCharged"] and settings.get("chargedNotifications", True):
                notifications.append(("Charging complete", f"{label} is fully charged."))
            state.charging = charging

            percentage = controller["approximatePercentage"]
            severity = 0
            if not charging and percentage is not None:
                if controller["batteryLevel"] == "critical":
                    severity = 2
                elif percentage <= settings.get("lowThreshold", 25):
                    severity = 1
            if severity > state.severity and settings.get("lowNotifications", True):
                title = "Critical battery" if severity == 2 else "Low battery"
                if settings.get("showPercentage", True):
                    message = f"{label} has approximately {percentage}% remaining."
                else:
                    message = f"{label} battery level is {'critical' if severity == 2 else 'low'}."
                notifications.append((title, message))
            state.severity = severity

        if settings.get("disconnectNotifications", False):
            for key, state in self._active.items():
                if key not in active:
                    notifications.append(("Controller disconnected", f"{state.label} disconnected."))

        self._active = active
        for title, message in notifications:
            notify(title, message)
