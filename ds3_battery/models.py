"""Shared controller and diagnostic data for the desktop bridge."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


BatteryLevel = Literal["full", "high", "medium", "low", "critical", "unknown"]
ConnectionType = Literal["USB", "Bluetooth", "Unknown"]
ConnectionStatus = Literal["connected", "disconnected", "driver-error"]
Freshness = Literal["current", "stale", "unavailable"]


def _isoformat(timestamp: datetime | None) -> str | None:
    return timestamp.isoformat(timespec="seconds") if timestamp is not None else None


@dataclass(frozen=True)
class Controller:
    id: str
    name: str
    connection_type: ConnectionType
    connection_status: ConnectionStatus
    driver: str
    backend: str
    vendor_id: str | None = None
    product_id: str | None = None
    device_instance_path: str | None = None
    player: int | None = None
    battery_level: BatteryLevel = "unknown"
    approximate_percentage: int | None = None
    charging: bool = False
    fully_charged: bool = False
    raw_battery_status: int | None = None
    last_updated: datetime | None = None
    freshness: Freshness = "unavailable"
    diagnostic: str | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "vendorId": self.vendor_id,
            "productId": self.product_id,
            "deviceInstancePath": self.device_instance_path,
            "player": self.player,
            "connectionType": self.connection_type,
            "connectionStatus": self.connection_status,
            "batteryLevel": self.battery_level,
            "approximatePercentage": self.approximate_percentage,
            "charging": self.charging,
            "fullyCharged": self.fully_charged,
            "rawBatteryStatus": self.raw_battery_status,
            "driver": self.driver,
            "backend": self.backend,
            "lastUpdated": _isoformat(self.last_updated),
            "freshness": self.freshness,
            "diagnostic": self.diagnostic,
        }


@dataclass(frozen=True)
class ControllerSnapshot:
    backend: str
    demo: bool = False
    controllers: tuple[Controller, ...] = ()
    checked_at: datetime | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "controllers": [controller.to_dict() for controller in self.controllers],
            "checkedAt": _isoformat(self.checked_at),
            "error": self.error,
            "backend": self.backend,
            "demo": self.demo,
        }
