"""Backend selection, snapshots and reconnect handling."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone
import sys
from threading import Lock
from time import monotonic
from typing import Protocol

from .battery import normalize_dshidmini
from .models import ConnectionType, Controller, ControllerSnapshot


class ControllerBackend(Protocol):
    name: str
    demo: bool

    def scan(self) -> tuple[Controller, ...]: ...


class DemoBackend:
    name = "Demo"
    demo = True

    def scan(self) -> tuple[Controller, ...]:
        return (
            self._controller("demo-bluetooth", "Bluetooth", 0x04),
            self._controller("demo-usb", "USB", 0xEE),
        )

    def _controller(self, key: str, transport: ConnectionType, raw: int) -> Controller:
        state = normalize_dshidmini(raw)
        return Controller(
            id=key, name="DualShock 3", connection_type=transport, connection_status="connected",
            driver="Demo", backend=self.name, vendor_id="054C", product_id="0268",
            battery_level=state.level, approximate_percentage=state.percentage,
            charging=state.charging, fully_charged=state.fully_charged, raw_battery_status=raw,
        )


class UnavailableBackend:
    name = "Unavailable"
    demo = False

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def scan(self) -> tuple[Controller, ...]:
        raise OSError(self.reason)


def select_backend(*, demo: bool = False, platform: str | None = None) -> ControllerBackend:
    if demo:
        return DemoBackend()
    if (platform or sys.platform) == "win32":
        from .windows import WindowsMonitor

        try:
            return WindowsMonitor()
        except OSError as error:
            return UnavailableBackend(f"Could not load Windows SetupAPI. {error}")
    return UnavailableBackend("Controller detection requires Windows 10 or Windows 11.")


def create_manager(demo: bool = False) -> "ControllerManager":
    return ControllerManager(select_backend(demo=demo))


def _local_time() -> datetime:
    return datetime.now(timezone.utc)


def _without_battery(controller: Controller, diagnostic: str) -> Controller:
    return replace(
        controller, battery_level="unknown", approximate_percentage=None, charging=False,
        fully_charged=False, raw_battery_status=None, diagnostic=diagnostic,
        freshness="stale" if controller.last_updated is not None else "unavailable",
    )


class ControllerManager:
    def __init__(
        self,
        backend: ControllerBackend,
        *,
        utc_now: Callable[[], datetime] = _local_time,
        tick: Callable[[], float] = monotonic,
        disconnected_seconds: float = 20.0,
    ) -> None:
        self._backend = backend
        self._utc_now = utc_now
        self._tick = tick
        self._disconnected_seconds = disconnected_seconds
        self._disconnect_expiry: dict[str, float] = {}
        self._snapshot = ControllerSnapshot(backend=backend.name, demo=backend.demo)
        self._refresh_lock = Lock()

    def snapshot(self) -> ControllerSnapshot:
        """Return the last immutable snapshot without waiting for hardware I/O."""
        return self._snapshot

    def refresh(self) -> ControllerSnapshot:
        """Read the backend and publish a new snapshot. Call on a worker."""
        with self._refresh_lock:
            previous = {controller.id: controller for controller in self._snapshot.controllers}
            error = None
            try:
                scanned = self._backend.scan()
            except OSError as failure:
                error = f"Controller scan failed. {failure}"
                controllers = self._failed_scan(previous, error)
            else:
                controllers = self._update(scan=scanned, previous=previous)

            self._snapshot = replace(
                self._snapshot, checked_at=self._utc_now(), controllers=controllers, error=error,
            )
            return self._snapshot

    def _update(
        self, scan: tuple[Controller, ...], previous: dict[str, Controller],
    ) -> tuple[Controller, ...]:
        active: dict[str, Controller] = {}
        read_at = self._utc_now()
        tick = self._tick()
        for controller in scan:
            canonical_id = controller.id.casefold()
            controller = replace(controller, id=canonical_id)
            existing = active.get(canonical_id)
            if existing is not None and existing.connection_status == "connected":
                continue
            old = previous.get(canonical_id)
            has_battery = (
                controller.approximate_percentage is not None or controller.charging or controller.fully_charged
            )
            last_updated = read_at if has_battery else (old.last_updated if old else None)
            freshness = "current" if has_battery else ("stale" if last_updated else "unavailable")
            active[canonical_id] = replace(controller, last_updated=last_updated, freshness=freshness)
            self._disconnect_expiry.pop(canonical_id, None)

        disconnected = []
        for key, old in previous.items():
            if key in active:
                continue
            if old.connection_status != "disconnected":
                self._disconnect_expiry[key] = tick + self._disconnected_seconds
            if self._disconnect_expiry.get(key, 0) > tick:
                former = _without_battery(old, "The controller is no longer present in Windows.")
                disconnected.append(replace(former, connection_status="disconnected"))
            else:
                self._disconnect_expiry.pop(key, None)

        ordered = sorted(active.values(), key=lambda item: (item.connection_status != "connected", item.id))
        return tuple(ordered + disconnected)

    def _failed_scan(self, previous: dict[str, Controller], error: str) -> tuple[Controller, ...]:
        tick = self._tick()
        controllers = []
        for key, old in previous.items():
            if old.connection_status != "disconnected":
                controllers.append(_without_battery(old, error))
            elif self._disconnect_expiry.get(key, 0) > tick:
                controllers.append(old)
            else:
                self._disconnect_expiry.pop(key, None)
        return tuple(controllers)
