import sys
import unittest
from unittest.mock import MagicMock, Mock, patch

from ds3_battery import startup
from ds3_battery.notifications import NotificationTracker
from ds3_battery.tray import _tray_state


def controller(key="one", *, level="medium", percentage=50, connection="connected",
               freshness="current", charging=False, full=False):
    return {
        "id": key, "name": "DualShock 3", "connectionType": "USB", "connectionStatus": connection,
        "batteryLevel": level, "approximatePercentage": percentage, "freshness": freshness,
        "charging": charging, "fullyCharged": full,
    }


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.tracker = NotificationTracker()
        self.settings = {"lowThreshold": 25, "lowNotifications": True, "chargedNotifications": True}
        self.notify = Mock()

    def update(self, *rows):
        self.tracker.update(rows, self.settings, self.notify)

    def titles(self):
        return [call.args[0] for call in self.notify.call_args_list]

    def test_low_and_critical_only_notify_on_escalation(self):
        low = controller(level="low", percentage=25)
        critical = controller(level="critical", percentage=1)
        self.update(controller())
        self.update(low)
        self.update(low)
        self.update(critical)
        self.update(critical)
        self.update(low)
        self.assertEqual(self.titles(), ["Low battery", "Critical battery"])

    def test_temporary_read_failure_preserves_notification_state(self):
        low = controller(level="low", percentage=25)
        self.update(low)
        self.update(controller(level="unknown", percentage=None, freshness="stale"))
        self.update(controller(level="unknown", percentage=None, connection="driver-error"))
        self.update(low)
        self.assertEqual(self.titles(), ["Low battery"])

    def test_charge_requires_observed_charging_and_reports_once(self):
        full = controller(level="full", percentage=100, full=True)
        self.update(full)
        self.update(controller(level="unknown", percentage=None, charging=True))
        self.update(controller(level="unknown", percentage=None, freshness="stale"))
        self.update(full)
        self.update(full)
        self.assertEqual(self.titles(), ["Charging complete"])

    def test_disconnect_and_reconnect_are_tracked_per_controller(self):
        self.settings["disconnectNotifications"] = True
        low = controller(level="low", percentage=25)
        second = controller("two")
        self.update(low, second)
        self.update(controller(connection="disconnected"), second)
        self.update(second)
        self.update(low, second)
        self.assertEqual(self.titles(), ["Low battery", "Controller disconnected", "Low battery"])

    def test_muted_notifications_do_not_replay_when_enabled(self):
        self.settings["lowNotifications"] = False
        low = controller(level="low", percentage=25)
        self.update(low)
        self.settings["lowNotifications"] = True
        self.update(low)
        self.assertEqual(self.titles(), [])

    def test_notification_respects_hidden_percentage(self):
        self.settings["showPercentage"] = False
        self.update(controller(level="critical", percentage=1))
        self.assertEqual(self.titles(), ["Critical battery"])
        self.assertNotIn("%", self.notify.call_args.args[1])


class TraySummaryTests(unittest.TestCase):
    def test_aggregate_uses_only_current_levels(self):
        rows = [controller(), controller("two", level="low", percentage=25),
                controller("three", level="critical", percentage=1, freshness="stale"),
                controller("four", level="critical", percentage=1, connection="disconnected")]
        label, icon = _tray_state(rows, True)
        self.assertEqual(label, "3 controllers · Lowest: Approx. 25%")
        self.assertEqual(icon, (1, "low"))
        self.assertEqual(_tray_state(rows, False)[0], "3 controllers · Lowest: Low")

    def test_charging_without_percentage_uses_separate_icon(self):
        row = controller(level="unknown", percentage=None, charging=True)
        self.assertEqual(_tray_state([row], True), ("1 controller · Charging", (0, "charging")))


@unittest.skipUnless(sys.platform == "win32", "Windows registry module required")
class StartupTests(unittest.TestCase):
    def test_source_registration_has_absolute_main_path(self):
        command = startup._startup_command()
        self.assertIn(str(startup.Path(startup.__file__).resolve().parent.parent / "main.py"), command)

    def test_frozen_registration_quotes_spaces_and_keeps_unicode(self):
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "executable", r"C:\Aplicații mele\DualShock3Battery.exe",
        ):
            self.assertEqual(startup._startup_command(), r'"C:\Aplicații mele\DualShock3Battery.exe"')

    def test_enable_query_and_disable_touch_only_this_application_value(self):
        import winreg

        command = r'"C:\Portable Apps\DS3 Battery Monitor.exe"'
        key = MagicMock()
        with patch.object(startup, "_startup_command", return_value=command), patch.object(
            winreg, "CreateKeyEx", return_value=key,
        ) as create, patch.object(winreg, "OpenKey", return_value=key) as open_key, patch.object(
            winreg, "QueryValueEx", return_value=(command, winreg.REG_SZ),
        ) as query, patch.object(winreg, "SetValueEx") as set_value, patch.object(
            winreg, "DeleteValue",
        ) as delete:
            startup.set_start_with_windows(True)
            self.assertTrue(startup.start_with_windows_enabled())
            startup.set_start_with_windows(False)

        handle = key.__enter__.return_value
        create.assert_called_once_with(winreg.HKEY_CURRENT_USER, startup.RUN_KEY, 0, winreg.KEY_SET_VALUE)
        self.assertEqual(open_key.call_count, 2)
        query.assert_called_once_with(handle, startup.VALUE_NAME)
        set_value.assert_called_once_with(handle, startup.VALUE_NAME, 0, winreg.REG_SZ, command)
        delete.assert_called_once_with(handle, startup.VALUE_NAME)
