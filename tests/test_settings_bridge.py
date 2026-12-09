from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from ds3_battery.controller_manager import create_manager
from ds3_battery.desktop import DesktopBridge, _ExplicitApiOnly
from ds3_battery.settings import DEFAULTS, SettingsStore


class SettingsAndBridgeTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temporary.cleanup)
        self.file = Path(temporary.name) / "settings.json"

    def test_persistence_and_reset(self):
        store = SettingsStore(self.file)
        self.assertEqual(store.snapshot(), DEFAULTS)
        changed = store.update({"refreshInterval": 15, "theme": "light", "startMinimized": True})
        self.assertEqual(SettingsStore(self.file).snapshot(), changed)
        store.reset()
        self.assertEqual(SettingsStore(self.file).snapshot(), DEFAULTS)

    def test_corrupt_and_old_settings_use_defaults(self):
        self.file.write_text("{", encoding="utf-8")
        with self.assertLogs("ds3_battery.settings", level="WARNING"):
            self.assertEqual(SettingsStore(self.file).snapshot(), DEFAULTS)
        self.file.write_text('{"theme":"system","refreshInterval":0,"old":true}', encoding="utf-8")
        with self.assertLogs("ds3_battery.settings", level="WARNING"):
            stored = SettingsStore(self.file).snapshot()
        self.assertEqual(stored.theme, "system")
        self.assertEqual(stored.refreshInterval, 5)

    def test_invalid_or_failed_startup_update_leaves_settings_unchanged(self):
        startup = Mock(side_effect=PermissionError("registry denied"))
        store = SettingsStore(self.file, set_startup=startup)
        with self.assertRaises(PermissionError):
            store.update({"startup": True, "theme": "light"})
        with self.assertRaises(ValueError):
            store.update({"showPercentage": "false"})
        self.assertFalse(self.file.exists())
        self.assertEqual(store.snapshot(), DEFAULTS)

    def test_failed_file_save_rolls_back_startup_update(self):
        startup = Mock()
        store = SettingsStore(self.file, set_startup=startup)
        with patch.object(store, "_save", side_effect=PermissionError("settings denied")):
            with self.assertRaises(PermissionError):
                store.update({"startup": True})
        self.assertEqual([call.args for call in startup.call_args_list], [(True,), (False,)])
        self.assertFalse(store.snapshot().startup)

    def test_bridge_serializes_live_shape_and_validated_actions(self):
        manager = create_manager(demo=True)
        manager.refresh()
        host = SimpleNamespace(
            manager=manager, worker=Mock(scanning=False, error=None), settings=SettingsStore(self.file),
            settings_request=2,
            minimize=Mock(), maximize=Mock(), close=Mock(), exit=Mock(), copy_diagnostics=Mock(return_value=True),
        )
        bridge = DesktopBridge(host)
        snapshot = bridge.get_snapshot()
        self.assertTrue(snapshot["demo"])
        self.assertEqual(snapshot["settingsRequest"], 2)
        self.assertEqual(snapshot["controllers"][0]["approximatePercentage"], 75)
        self.assertIsNone(snapshot["controllers"][1]["approximatePercentage"])
        self.assertEqual(bridge.update_settings({"refreshInterval": 10})["refreshInterval"], 10)
        host.worker.refresh.assert_called_once()
        self.assertTrue(bridge.action("minimize"))
        host.minimize.assert_called_once()
        self.assertTrue(bridge.copy_diagnostics())
        with self.assertRaises(ValueError):
            bridge.action("unknown")
        self.assertEqual(dir(_ExplicitApiOnly()), [])
