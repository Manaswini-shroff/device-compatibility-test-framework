"""Unit tests for the DriverValidationPlugin."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from src.framework.test_result import TestStatus
from src.plugins.driver_validation import DriverValidationPlugin


class TestDriverValidationPlugin:
    """Tests with mocked driverquery output."""

    MOCK_DRIVER_DATA = [
        {
            "Module Name": "e1dexpress",
            "Display Name": "Intel(R) PRO/1000 Adapter",
            "Driver Type": "Kernel",
            "Link Date": "2023-05-10",
            "State": "Running",
            "Is Signed": "TRUE",
        },
        {
            "Module Name": "nvlddmkm",
            "Display Name": "NVIDIA GeForce GTX 1080",
            "Driver Type": "Kernel",
            "Link Date": "2023-07-20",
            "State": "Running",
            "Is Signed": "TRUE",
        },
        {
            "Module Name": "ksthunk",
            "Display Name": "Kernel Streaming Thunks",
            "Driver Type": "Kernel",
            "Link Date": "",
            "State": "Stopped",
            "Is Signed": "FALSE",
        },
    ]

    def _make_plugin(self, expected: list[str] | None = None) -> DriverValidationPlugin:
        plugin = DriverValidationPlugin(expected_drivers=expected)
        plugin._driver_data = list(self.MOCK_DRIVER_DATA)
        return plugin

    # -- test_driver_installed -------------------------------------------- #

    def test_driver_installed_all_present(self):
        """Expected drivers that exist should produce PASS."""
        plugin = self._make_plugin(expected=["Intel(R) PRO", "NVIDIA GeForce"])
        result = plugin.test_driver_installed()
        assert result.status == TestStatus.PASS

    def test_driver_installed_missing(self):
        """Missing expected driver should produce FAIL."""
        plugin = self._make_plugin(expected=["Realtek PCIe"])
        result = plugin.test_driver_installed()
        assert result.status == TestStatus.FAIL
        assert "Realtek PCIe" in result.message

    def test_driver_installed_no_expected(self):
        """When no expected drivers are set, should produce PASS with count."""
        plugin = self._make_plugin(expected=None)
        result = plugin.test_driver_installed()
        assert result.status == TestStatus.PASS
        assert "general scan" in result.message.lower() or "no specific" in result.message.lower()

    # -- test_driver_signed ----------------------------------------------- #

    def test_driver_signed_detects_unsigned(self):
        """Unsigned driver should cause FAIL."""
        plugin = self._make_plugin()
        result = plugin.test_driver_signed()
        assert result.status == TestStatus.FAIL
        assert "unsigned" in result.message.lower() or "1" in result.message

    def test_driver_signed_all_signed(self):
        """When all drivers are signed, should produce PASS."""
        plugin = self._make_plugin()
        # Remove the unsigned driver for this test.
        plugin._driver_data = [
            d for d in plugin._driver_data
            if d["Is Signed"] == "TRUE"
        ]
        result = plugin.test_driver_signed()
        assert result.status == TestStatus.PASS

    # -- test_driver_status ----------------------------------------------- #

    def test_driver_status_detects_stopped(self):
        """A stopped driver should cause FAIL."""
        plugin = self._make_plugin()
        result = plugin.test_driver_status()
        assert result.status == TestStatus.FAIL

    def test_driver_status_all_running(self):
        """When all drivers are running, should produce PASS."""
        plugin = self._make_plugin()
        plugin._driver_data = [
            d for d in plugin._driver_data if d["State"] == "Running"
        ]
        result = plugin.test_driver_status()
        assert result.status == TestStatus.PASS

    # -- test_driver_version ---------------------------------------------- #

    def test_driver_version_missing_link_date(self):
        """Driver matching expected without a link date should produce FAIL."""
        plugin = self._make_plugin(expected=["Kernel Streaming"])
        result = plugin.test_driver_version()
        assert result.status == TestStatus.FAIL

    def test_driver_version_all_have_dates(self):
        """When expected drivers have link dates, should produce PASS."""
        plugin = self._make_plugin(expected=["Intel(R) PRO"])
        result = plugin.test_driver_version()
        assert result.status == TestStatus.PASS

    # -- execute() lifecycle ---------------------------------------------- #

    @patch.object(DriverValidationPlugin, "_query_drivers")
    def test_execute_lifecycle(self, mock_query):
        """execute() should call setup -> run_tests -> teardown."""
        mock_query.return_value = self.MOCK_DRIVER_DATA
        plugin = DriverValidationPlugin(expected_drivers=["Intel(R) PRO"])
        results = plugin.execute()
        assert isinstance(results, list)
        assert len(results) >= 3  # installed + signed + status + version
