"""Tests for the Bluetooth compatibility test plugin."""

import unittest
from unittest.mock import patch, MagicMock

from src.framework.test_result import TestResult, TestStatus
from src.plugins.bluetooth_test import BluetoothTestPlugin


class TestBluetoothPluginIdentity(unittest.TestCase):
    """Plugin metadata tests."""

    def setUp(self):
        self.plugin = BluetoothTestPlugin()

    def test_name(self):
        self.assertEqual(self.plugin.name, "bluetooth_compatibility")

    def test_description_not_empty(self):
        self.assertTrue(len(self.plugin.description) > 0)

    def test_tags(self):
        self.assertIn("bluetooth", self.plugin.tags)
        self.assertIn("hardware", self.plugin.tags)

    def test_supported_device_types(self):
        types = self.plugin.supported_device_types
        self.assertIn("all", types)


class TestAdapterPresent(unittest.TestCase):
    """test_adapter_present with mocked data."""

    def test_adapter_found(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_adapters = [
            {"Name": "Intel Bluetooth 5.0", "Status": "OK", "DeviceID": "BT001"},
        ]
        result = plugin.test_adapter_present()
        self.assertEqual(result.status, TestStatus.PASS)
        self.assertIn("1", result.message)

    def test_no_adapter(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_adapters = []
        result = plugin.test_adapter_present()
        self.assertEqual(result.status, TestStatus.FAIL)
        self.assertIn("No Bluetooth", result.message)


class TestAdapterEnabled(unittest.TestCase):
    """test_adapter_enabled with mocked data."""

    def test_enabled_adapter(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_adapters = [
            {"Name": "Intel BT", "Status": "OK"},
        ]
        result = plugin.test_adapter_enabled()
        self.assertEqual(result.status, TestStatus.PASS)

    def test_disabled_adapter(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_adapters = [
            {"Name": "Intel BT", "Status": "Error"},
        ]
        result = plugin.test_adapter_enabled()
        self.assertEqual(result.status, TestStatus.FAIL)

    def test_no_adapters_skips(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_adapters = []
        result = plugin.test_adapter_enabled()
        self.assertEqual(result.status, TestStatus.SKIP)


class TestBluetoothVersion(unittest.TestCase):
    """test_bluetooth_version with mocked radio info."""

    def test_version_from_lmp(self):
        plugin = BluetoothTestPlugin(min_bluetooth_version=4.0)
        plugin._bt_adapters = []
        plugin._bt_radio_info = {"LmpVersion": "9"}  # LMP 9 -> BT 5.0
        result = plugin.test_bluetooth_version()
        self.assertEqual(result.status, TestStatus.PASS)
        self.assertIn("5.0", result.message)

    def test_version_too_low(self):
        plugin = BluetoothTestPlugin(min_bluetooth_version=5.0)
        plugin._bt_adapters = []
        plugin._bt_radio_info = {"LmpVersion": "6"}  # LMP 6 -> BT 4.0
        result = plugin.test_bluetooth_version()
        self.assertEqual(result.status, TestStatus.FAIL)

    def test_version_unavailable_skips(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_adapters = []
        plugin._bt_radio_info = {}
        result = plugin.test_bluetooth_version()
        self.assertEqual(result.status, TestStatus.SKIP)

    def test_version_from_device_id_fallback(self):
        plugin = BluetoothTestPlugin(min_bluetooth_version=4.0)
        plugin._bt_radio_info = {}
        plugin._bt_adapters = [
            {"Name": "BT Adapter", "Status": "OK",
             "DeviceID": "BTHUSB\\BthUsb&Ver5.0", "InstanceId": ""},
        ]
        result = plugin.test_bluetooth_version()
        self.assertEqual(result.status, TestStatus.PASS)
        self.assertIn("5.0", result.message)


class TestPairedDevices(unittest.TestCase):
    """test_paired_devices with mocked data."""

    def test_devices_found_no_expectation(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_paired = [
            {"Name": "AirPods Pro", "DeviceID": "BTH01", "Status": "OK"},
            {"Name": "Mouse", "DeviceID": "BTH02", "Status": "OK"},
        ]
        result = plugin.test_paired_devices()
        self.assertEqual(result.status, TestStatus.PASS)
        self.assertIn("2", result.message)

    def test_devices_below_expected(self):
        plugin = BluetoothTestPlugin(expected_paired_count=3)
        plugin._bt_paired = [
            {"Name": "AirPods Pro", "DeviceID": "BTH01", "Status": "OK"},
        ]
        result = plugin.test_paired_devices()
        self.assertEqual(result.status, TestStatus.FAIL)

    def test_devices_meets_expected(self):
        plugin = BluetoothTestPlugin(expected_paired_count=1)
        plugin._bt_paired = [
            {"Name": "AirPods Pro", "DeviceID": "BTH01", "Status": "OK"},
        ]
        result = plugin.test_paired_devices()
        self.assertEqual(result.status, TestStatus.PASS)


class TestDiscoverable(unittest.TestCase):
    """test_discoverable with mocked data."""

    def test_discoverable_true(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_radio_info = {"IsDiscoverable": "True"}
        result = plugin.test_discoverable()
        self.assertEqual(result.status, TestStatus.PASS)
        self.assertIn("discoverable", result.message.lower())

    def test_discoverable_false(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_radio_info = {"IsDiscoverable": "False"}
        result = plugin.test_discoverable()
        self.assertEqual(result.status, TestStatus.FAIL)

    def test_discoverable_unknown_skips(self):
        plugin = BluetoothTestPlugin()
        plugin._bt_radio_info = {}
        result = plugin.test_discoverable()
        self.assertEqual(result.status, TestStatus.SKIP)


class TestFullLifecycle(unittest.TestCase):
    """Test the full execute() lifecycle with mocked system queries."""

    @patch.object(BluetoothTestPlugin, "_query_bt_adapters")
    @patch.object(BluetoothTestPlugin, "_query_paired_devices")
    @patch.object(BluetoothTestPlugin, "_query_radio_info")
    def test_execute_returns_five_results(
        self, mock_radio, mock_paired, mock_adapters
    ):
        mock_adapters.return_value = [
            {"Name": "Intel BT 5.0", "Status": "OK", "DeviceID": "BT001", "InstanceId": ""},
        ]
        mock_paired.return_value = [
            {"Name": "Mouse", "DeviceID": "BTH01", "Status": "OK"},
        ]
        mock_radio.return_value = {
            "Name": "BT Radio",
            "IsDiscoverable": "True",
            "LmpVersion": "9",
        }

        plugin = BluetoothTestPlugin()
        results = plugin.execute()
        self.assertEqual(len(results), 5)
        # All should be PASS for this mock data
        for r in results:
            self.assertIn(
                r.status, (TestStatus.PASS, TestStatus.SKIP),
                f"Unexpected status for {r.test_name}: {r.status}",
            )


class TestCSVParser(unittest.TestCase):
    """Test the internal CSV parser."""

    def test_valid_csv(self):
        raw = '"Name","Status"\n"Device1","OK"\n"Device2","Error"'
        rows = BluetoothTestPlugin._parse_csv(raw)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["Name"], "Device1")
        self.assertEqual(rows[1]["Status"], "Error")

    def test_empty_csv(self):
        rows = BluetoothTestPlugin._parse_csv("")
        self.assertEqual(rows, [])

    def test_header_only(self):
        rows = BluetoothTestPlugin._parse_csv('"Name","Status"')
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
