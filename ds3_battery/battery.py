"""Battery states adapted from DsHidMini. See licenses/DsHidMini.txt."""

from typing import NamedTuple

from .models import BatteryLevel


class BatteryState(NamedTuple):
    level: BatteryLevel
    percentage: int | None
    charging: bool = False
    fully_charged: bool = False


# The DsHidMini property already contains the driver's normalized enum.
# Percentages represent charge bands and are not measurements.
_DSHIDMINI_STATES: dict[int | None, BatteryState] = {
    0x01: BatteryState("critical", 1),
    0x02: BatteryState("low", 25),
    0x03: BatteryState("medium", 50),
    0x04: BatteryState("high", 75),
    0x05: BatteryState("full", 100),
    0xEE: BatteryState("unknown", None, charging=True),
    0xEF: BatteryState("full", 100, fully_charged=True),
}
_UNKNOWN_STATE = BatteryState("unknown", None)


def normalize_dshidmini(raw: int | None) -> BatteryState:
    return _DSHIDMINI_STATES.get(raw, _UNKNOWN_STATE)
