import ctypes
import json
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Event, Thread
from unittest.mock import patch
from uuid import UUID

from ds3_battery.battery import BatteryState, normalize_dshidmini
from ds3_battery.controller_manager import ControllerManager, DemoBackend, select_backend
from ds3_battery.models import Controller
from ds3_battery.windows import (
    BATTERY_PROPERTY,
    DEVICE_INTERFACE,
    DEVICE_TYPE_PROPERTY,
    DRIVER_VERSION_PROPERTY,
    DSHIDMINI_INTERFACE,
    SERVICE_PROPERTY,
    WindowsMonitor,
)


USB = r"USB\VID_054C&PID_0268\first"
BLUETOOTH = r"BTHPS3BUS\{53F88889-1AAF-4353-A047-556B69EC6DA6}&Dev&VID_054C&PID_0268\second"
NAVIGATION = r"USB\VID_054C&PID_042F\navigation"
ADAPTER = r"USB\VID_054C&PID_0268\adapter"
HID_CHILD = r"HID\VID_054C&PID_0268\first"
GENERIC_USB = r"USB\VID_054C&PID_0268\generic"


class FixtureWindowsMonitor(WindowsMonitor):
    def __init__(self) -> None:
        self.managed = [USB, USB.lower(), BLUETOOTH, NAVIGATION, ADAPTER]
        self.usb = [USB, GENERIC_USB, NAVIGATION, ADAPTER, HID_CHILD]
        self.bluetooth = [BLUETOOTH]
        self.types = {USB: 1, BLUETOOTH: 1, NAVIGATION: 2, ADAPTER: 6}
        self.batteries = {USB: 0xEE, BLUETOOTH: 0x04, ADAPTER: 0x05}
        self.enumerations: list[tuple[str | None, int]] = []
        self.property_reads: list[tuple[str, int]] = []

    def _devices(self, class_guid, enumerator, flags):
        self.enumerations.append((enumerator, flags))
        if flags == DEVICE_INTERFACE:
            nodes = self.managed
        elif enumerator == "USB":
            nodes = self.usb
        else:
            nodes = self.bluetooth
        return ((1, node, node) for node in nodes)

    def _byte_property(self, handle, info, key):
        self.property_reads.append((info, key.pid))
        if key is DEVICE_TYPE_PROPERTY:
            return self.types.get(info)
        if key is BATTERY_PROPERTY:
            result = self.batteries.get(info)
            if isinstance(result, OSError):
                raise result
            return result
        raise AssertionError(f"Unexpected byte property: {key.pid}")

    def _text_property(self, handle, info, key):
        if key is SERVICE_PROPERTY and info == GENERIC_USB:
            return "HidUsb"
        if key is DRIVER_VERSION_PROPERTY:
            return "3.28.0" if info in self.managed else "10.0.26100.1"
        return None


class FixtureBackend:
    name = "Fixture"
    demo = False

    def __init__(self, rows=()) -> None:
        self.rows = rows
        self.error = None

    def scan(self):
        if self.error:
            raise self.error
        return self.rows


def _controller(key: str = "first") -> Controller:
    return Controller(
        id=key, name="DualShock 3", connection_type="USB", connection_status="connected",
        driver="DsHidMini", backend="Fixture", vendor_id="054C", product_id="0268",
        device_instance_path=USB, battery_level="medium", approximate_percentage=50,
        raw_battery_status=0x03,
    )


class TestBattery(unittest.TestCase):
    def test_driver_property_codes(self):
        expected = {
            0x01: BatteryState("critical", 1),
            0x02: BatteryState("low", 25),
            0x03: BatteryState("medium", 50),
            0x04: BatteryState("high", 75),
            0x05: BatteryState("full", 100),
            0xEE: BatteryState("unknown", None, charging=True),
            0xEF: BatteryState("full", 100, fully_charged=True),
        }
        for raw, state in expected.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_dshidmini(raw), state)

    def test_missing_and_unexpected_values_are_never_empty_charge(self):
        for raw in (None, 0x00, 0x06, 0xF1, 0xFF):
            with self.subTest(raw=raw):
                self.assertEqual(normalize_dshidmini(raw), BatteryState("unknown", None))


class TestWindowsBackend(unittest.TestCase):
    def test_uses_the_driver_property_abi(self):
        self.assertEqual(ctypes.sizeof(DSHIDMINI_INTERFACE), 16)
        self.assertEqual(bytes(DSHIDMINI_INTERFACE), UUID("16f3fe42-b710-4f67-b6ee-9a8d249c9ce5").bytes_le)
        self.assertEqual(bytes(BATTERY_PROPERTY.fmtid), UUID("3fecf510-cc94-4fbe-8839-738201f84d59").bytes_le)
        self.assertEqual(BATTERY_PROPERTY.pid, 2)

    def test_enumerates_physical_controllers_across_transports_once(self):
        backend = FixtureWindowsMonitor()
        rows = {row.id: row for row in backend.scan()}
        usb = rows[USB.casefold()]
        wireless = rows[BLUETOOTH.casefold()]

        self.assertEqual(len(rows), 3)
        self.assertTrue(usb.charging)
        self.assertIsNone(usb.approximate_percentage)
        self.assertEqual((usb.connection_type, wireless.connection_type), ("USB", "Bluetooth"))
        self.assertEqual((wireless.approximate_percentage, wireless.raw_battery_status), (75, 4))
        self.assertEqual((wireless.vendor_id, wireless.product_id), ("054C", "0268"))
        self.assertEqual(usb.driver, "DsHidMini 3.28.0")
        self.assertIsNone(wireless.player)
        self.assertEqual(backend.property_reads.count((USB, BATTERY_PROPERTY.pid)), 1)
        self.assertNotIn((ADAPTER, BATTERY_PROPERTY.pid), backend.property_reads)

    def test_missing_driver_is_diagnostic_only(self):
        row = next(row for row in FixtureWindowsMonitor().scan() if row.id == GENERIC_USB.casefold())
        self.assertEqual(row.connection_status, "driver-error")
        self.assertEqual(row.driver, "HidUsb 10.0.26100.1")
        self.assertIn("compatible", row.name)
        self.assertIn("Install DsHidMini v3", row.diagnostic)
        self.assertIsNone(row.raw_battery_status)
        self.assertIsNone(row.approximate_percentage)

    def test_older_dshidmini_without_device_type_uses_exact_physical_hardware_id(self):
        backend = FixtureWindowsMonitor()
        del backend.types[USB]
        backend.managed.append(HID_CHILD)
        rows = {row.id: row for row in backend.scan()}
        self.assertTrue(rows[USB.casefold()].charging)
        self.assertIn("compatible", rows[USB.casefold()].name)
        self.assertNotIn(HID_CHILD.casefold(), rows)

    def test_unknown_byte_and_per_controller_error_are_visible_without_losing_other_rows(self):
        backend = FixtureWindowsMonitor()
        backend.batteries[USB] = OSError("Temporary access failure")
        backend.batteries[BLUETOOTH] = 0x10
        rows = {row.id: row for row in backend.scan()}
        self.assertIn("Temporary access failure", rows[USB.casefold()].diagnostic)
        self.assertIsNone(rows[USB.casefold()].approximate_percentage)
        self.assertEqual(rows[BLUETOOTH.casefold()].raw_battery_status, 0x10)
        self.assertIn("0x10", rows[BLUETOOTH.casefold()].diagnostic)
        self.assertIsNone(rows[BLUETOOTH.casefold()].approximate_percentage)


class TestManager(unittest.TestCase):
    def setUp(self):
        self.time = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
        self.tick = 100.0
        self.backend = FixtureBackend()
        self.manager = ControllerManager(self.backend, utc_now=lambda: self.time, tick=lambda: self.tick)

    def test_selects_live_backend_for_windows_and_demo_only_explicitly(self):
        with patch("ds3_battery.windows.WindowsMonitor") as windows_monitor:
            self.assertIs(select_backend(platform="win32"), windows_monitor.return_value)
            demo = select_backend(demo=True, platform="win32")
            self.assertIsInstance(demo, DemoBackend)
            self.assertEqual(windows_monitor.call_count, 1)

    def test_unsupported_platform_reports_unavailable_with_no_sample_rows(self):
        manager = ControllerManager(select_backend(platform="linux"))
        result = manager.refresh()
        self.assertEqual(result.controllers, ())
        self.assertFalse(result.demo)
        self.assertIn("requires Windows", result.error)

    def test_deduplicates_case_insensitive_instance_ids_without_merging_different_devices(self):
        first = _controller("First")
        unsupported = replace(first, id="first", connection_status="driver-error", approximate_percentage=None)
        self.backend.rows = (unsupported, first, _controller("second"))
        report = self.manager.refresh()
        self.assertEqual([row.id for row in report.controllers], ["first", "second"])
        self.assertTrue(all(row.connection_status == "connected" for row in report.controllers))
        self.assertEqual(report.controllers[0].approximate_percentage, 50)

    def test_disconnect_reconnect_and_timeout_keep_active_readings_current(self):
        self.backend.rows = (_controller(), _controller("second"))
        self.manager.refresh()
        self.backend.rows = (_controller("second"),)
        current, disconnected = self.manager.refresh().controllers
        self.assertEqual(current.id, "second")
        self.assertEqual(disconnected.connection_status, "disconnected")
        self.assertEqual(disconnected.freshness, "stale")
        self.assertEqual(disconnected.last_updated, self.time)
        self.assertIsNone(disconnected.approximate_percentage)
        self.assertIsNone(disconnected.raw_battery_status)

        self.backend.rows = (_controller(), _controller("second"))
        self.assertTrue(all(row.freshness == "current" for row in self.manager.refresh().controllers))
        self.backend.rows = ()
        self.assertEqual(len(self.manager.refresh().controllers), 2)
        self.tick += 21
        self.assertEqual(self.manager.refresh().controllers, ())

    def test_scan_failure_marks_readings_stale_and_next_scan_recovers(self):
        self.backend.rows = (_controller(),)
        successful = self.manager.refresh()
        self.backend.error = OSError("SetupAPI temporarily unavailable")
        self.time += timedelta(seconds=5)
        failed = self.manager.refresh()
        self.assertIn("temporarily unavailable", failed.error)
        self.assertEqual(failed.controllers[0].connection_status, "connected")
        self.assertEqual(failed.controllers[0].freshness, "stale")
        self.assertIsNone(failed.controllers[0].approximate_percentage)
        self.assertEqual(failed.controllers[0].last_updated, successful.checked_at)

        self.backend.error = None
        recovered = self.manager.refresh()
        self.assertIsNone(recovered.error)
        self.assertEqual(recovered.controllers[0].last_updated, self.time)
        self.assertEqual(recovered.controllers[0].approximate_percentage, 50)

    def test_unknown_status_retains_timestamp_without_inventing_a_level(self):
        self.backend.rows = (_controller(),)
        self.manager.refresh()
        last_good = self.time
        self.time += timedelta(seconds=5)
        self.backend.rows = (replace(
            _controller(), battery_level="unknown", approximate_percentage=None, raw_battery_status=0,
        ),)
        row = self.manager.refresh().controllers[0]
        self.assertEqual(row.freshness, "stale")
        self.assertEqual(row.last_updated, last_good)
        self.assertIsNone(row.approximate_percentage)
        self.assertEqual(row.raw_battery_status, 0)

    def test_snapshot_is_accessible_while_refresh_waits_on_hardware(self):
        started = Event()
        resumed = Event()

        def delayed_scan():
            started.set()
            resumed.wait(2)
            return (_controller(),)

        with patch.object(self.backend, "scan", delayed_scan):
            worker = Thread(target=self.manager.refresh)
            worker.start()
            try:
                self.assertTrue(started.wait(1))
                self.assertIsNone(self.manager.snapshot().checked_at)
            finally:
                resumed.set()
                worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.manager.snapshot().controllers[0].id, "first")

    def test_snapshot_is_json_serializable_and_keeps_charging_percentage_null(self):
        payload = json.loads(json.dumps(ControllerManager(DemoBackend(), utc_now=lambda: self.time).refresh().to_dict()))
        self.assertTrue(payload["demo"])
        self.assertEqual(payload["checkedAt"], "2026-12-09T12:00:00+00:00")
        charging = next(row for row in payload["controllers"] if row["charging"])
        self.assertEqual(charging["rawBatteryStatus"], 0xEE)
        self.assertEqual(charging["lastUpdated"], payload["checkedAt"])
        self.assertEqual(charging["freshness"], "current")
        self.assertIsNone(charging["approximatePercentage"])
        self.assertIsNone(charging["player"])


if __name__ == "__main__":
    unittest.main()
