"""Bluetooth device compatibility test plugin.

Validates Bluetooth adapter presence, version, paired devices,
and basic connectivity on Windows systems using PowerShell / CIM
commands.
"""

from __future__ import annotations

import logging
import subprocess
import time
from typing import Any

from src.framework.test_result import TestResult, TestStatus
from src.plugins.base_plugin import BaseTestPlugin

logger = logging.getLogger(__name__)


class BluetoothTestPlugin(BaseTestPlugin):
    """Validate Bluetooth subsystem: adapter, version, paired devices."""

    def __init__(
        self,
        min_bluetooth_version: float = 4.0,
        expected_paired_count: int | None = None,
    ) -> None:
        """Initialise the Bluetooth compatibility plugin.

        Args:
            min_bluetooth_version: Minimum acceptable Bluetooth version
                (e.g. ``4.0``, ``5.0``).  Used in
                :meth:`test_bluetooth_version`.
            expected_paired_count: If set, verify at least this many
                paired devices are present.
        """
        self._min_bt_version = min_bluetooth_version
        self._expected_paired_count = expected_paired_count
        self._bt_adapters: list[dict[str, str]] = []
        self._bt_paired: list[dict[str, str]] = []
        self._bt_radio_info: dict[str, str] = {}

    # ------------------------------------------------------------------ #
    #  Plugin identity                                                    #
    # ------------------------------------------------------------------ #

    @property
    def name(self) -> str:
        return "bluetooth_compatibility"

    @property
    def description(self) -> str:
        return (
            "Test Bluetooth adapter presence, version, paired devices, "
            "and discoverability"
        )

    @property
    def supported_device_types(self) -> list[str]:
        return ["laptop", "desktop", "all"]

    @property
    def tags(self) -> list[str]:
        return ["bluetooth", "hardware", "wireless", "compatibility"]

    # ------------------------------------------------------------------ #
    #  Lifecycle                                                          #
    # ------------------------------------------------------------------ #

    def setup(self) -> None:
        """Query Bluetooth adapters, paired devices, and radio info."""
        self._bt_adapters = self._query_bt_adapters()
        self._bt_paired = self._query_paired_devices()
        self._bt_radio_info = self._query_radio_info()

    def run_tests(self) -> list[TestResult]:
        """Execute all Bluetooth compatibility tests."""
        results: list[TestResult] = []
        results.append(self.test_adapter_present())
        results.append(self.test_adapter_enabled())
        results.append(self.test_bluetooth_version())
        results.append(self.test_paired_devices())
        results.append(self.test_discoverable())
        return results

    def teardown(self) -> None:
        """Clean up cached data."""
        self._bt_adapters = []
        self._bt_paired = []
        self._bt_radio_info = {}

    # ------------------------------------------------------------------ #
    #  Individual tests                                                   #
    # ------------------------------------------------------------------ #

    def test_adapter_present(self) -> TestResult:
        """Check whether at least one Bluetooth adapter is detected."""
        start = time.perf_counter()
        adapter_names = [
            d.get("Name", "Unknown") for d in self._bt_adapters
        ]
        elapsed = (time.perf_counter() - start) * 1000

        if self._bt_adapters:
            return self._make_result(
                "test_adapter_present",
                passed=True,
                message=(
                    f"Found {len(self._bt_adapters)} Bluetooth adapter(s)."
                ),
                details={"adapters": adapter_names},
                duration_ms=elapsed,
            )
        return self._make_result(
            "test_adapter_present",
            passed=False,
            message="No Bluetooth adapter detected.",
            duration_ms=elapsed,
        )

    def test_adapter_enabled(self) -> TestResult:
        """Verify that at least one Bluetooth adapter is enabled (Status=OK)."""
        start = time.perf_counter()
        enabled: list[str] = []
        disabled: list[str] = []

        for adapter in self._bt_adapters:
            status = adapter.get("Status", "").strip().upper()
            name = adapter.get("Name", "Unknown")
            if status == "OK":
                enabled.append(name)
            else:
                disabled.append(f"{name} (status={status})")

        elapsed = (time.perf_counter() - start) * 1000

        if not self._bt_adapters:
            return TestResult(
                test_name=f"{self.name}.test_adapter_enabled",
                status=TestStatus.SKIP,
                message="No Bluetooth adapters found; skipping.",
                duration_ms=elapsed,
            )

        if enabled:
            return self._make_result(
                "test_adapter_enabled",
                passed=True,
                message=f"{len(enabled)} adapter(s) enabled.",
                details={"enabled": enabled, "disabled": disabled},
                duration_ms=elapsed,
            )

        return self._make_result(
            "test_adapter_enabled",
            passed=False,
            message="All Bluetooth adapters are disabled or in error state.",
            details={"disabled": disabled},
            duration_ms=elapsed,
        )

    def test_bluetooth_version(self) -> TestResult:
        """Check that the Bluetooth adapter meets the minimum version.

        Version is extracted from the ``HardwareID`` reported by the
        driver — entries like ``BTHUSB\\BthUsb&Ver5.0`` or the radio's
        LMP version.
        """
        start = time.perf_counter()
        version = self._parse_bt_version()
        elapsed = (time.perf_counter() - start) * 1000

        if version is None:
            return TestResult(
                test_name=f"{self.name}.test_bluetooth_version",
                status=TestStatus.SKIP,
                message="Could not determine Bluetooth version.",
                duration_ms=elapsed,
            )

        passed = version >= self._min_bt_version
        return self._make_result(
            "test_bluetooth_version",
            passed=passed,
            message=(
                f"Bluetooth version {version:.1f} detected "
                f"(minimum required: {self._min_bt_version:.1f})."
            ),
            details={
                "detected_version": version,
                "required_version": self._min_bt_version,
            },
            duration_ms=elapsed,
        )

    def test_paired_devices(self) -> TestResult:
        """List paired Bluetooth devices and optionally verify count."""
        start = time.perf_counter()
        device_names = [
            d.get("Name", "Unknown") for d in self._bt_paired
        ]
        actual = len(device_names)
        elapsed = (time.perf_counter() - start) * 1000

        if self._expected_paired_count is None:
            # Informational — always pass, just report what was found
            return self._make_result(
                "test_paired_devices",
                passed=True,
                message=f"Found {actual} paired Bluetooth device(s).",
                details={"devices": device_names},
                duration_ms=elapsed,
            )

        passed = actual >= self._expected_paired_count
        return self._make_result(
            "test_paired_devices",
            passed=passed,
            message=(
                f"Expected >= {self._expected_paired_count} paired device(s), "
                f"found {actual}."
            ),
            details={
                "expected": self._expected_paired_count,
                "actual": actual,
                "devices": device_names,
            },
            duration_ms=elapsed,
        )

    def test_discoverable(self) -> TestResult:
        """Check whether the Bluetooth radio is in discoverable mode.

        Uses the ``IsDiscoverable`` property from the Bluetooth radio
        info query.
        """
        start = time.perf_counter()
        discoverable_str = self._bt_radio_info.get("IsDiscoverable", "").strip()
        elapsed = (time.perf_counter() - start) * 1000

        if not discoverable_str:
            return TestResult(
                test_name=f"{self.name}.test_discoverable",
                status=TestStatus.SKIP,
                message="Could not determine discoverability state.",
                duration_ms=elapsed,
            )

        is_discoverable = discoverable_str.lower() in ("true", "1", "yes")
        return self._make_result(
            "test_discoverable",
            passed=is_discoverable,
            message=(
                "Bluetooth is discoverable."
                if is_discoverable
                else "Bluetooth is NOT discoverable."
            ),
            details={"is_discoverable": is_discoverable},
            duration_ms=elapsed,
        )

    # ------------------------------------------------------------------ #
    #  System queries                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _query_bt_adapters() -> list[dict[str, str]]:
        """Query Bluetooth adapters via PowerShell Get-PnpDevice."""
        try:
            cmd = (
                'powershell -NoProfile -Command "'
                "Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | "
                "Select-Object Name, Status, DeviceID, InstanceId | "
                'ConvertTo-Csv -NoTypeInformation"'
            )
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=20, shell=True,
            )
            return BluetoothTestPlugin._parse_csv(result.stdout)
        except Exception as exc:
            logger.warning("Bluetooth adapter query failed: %s", exc)
            return []

    @staticmethod
    def _query_paired_devices() -> list[dict[str, str]]:
        """Query paired Bluetooth devices via PowerShell/CIM."""
        try:
            cmd = (
                'powershell -NoProfile -Command "'
                "Get-CimInstance -Namespace root/cimv2 "
                "-ClassName Win32_PnPEntity "
                "-Filter \\\"DeviceID LIKE ''BTH%''\\\" "
                "-ErrorAction SilentlyContinue | "
                "Where-Object { $_.Status -eq ''OK'' } | "
                "Select-Object Name, DeviceID, Status | "
                'ConvertTo-Csv -NoTypeInformation"'
            )
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=20, shell=True,
            )
            return BluetoothTestPlugin._parse_csv(result.stdout)
        except Exception as exc:
            logger.warning("Paired device query failed: %s", exc)
            return []

    @staticmethod
    def _query_radio_info() -> dict[str, str]:
        """Query Bluetooth radio properties (name, discoverable, etc.)."""
        try:
            cmd = (
                'powershell -NoProfile -Command "'
                "Get-CimInstance -Namespace root/StandardCimv2 "
                "-ClassName MSFT_BTRadio "
                "-ErrorAction SilentlyContinue | "
                "Select-Object Name, IsDiscoverable, LmpVersion | "
                'ConvertTo-Csv -NoTypeInformation"'
            )
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=20, shell=True,
            )
            rows = BluetoothTestPlugin._parse_csv(result.stdout)
            return rows[0] if rows else {}
        except Exception as exc:
            logger.warning("Bluetooth radio info query failed: %s", exc)
            return {}

    # ------------------------------------------------------------------ #
    #  Helpers                                                             #
    # ------------------------------------------------------------------ #

    def _parse_bt_version(self) -> float | None:
        """Attempt to extract BT version from radio info or adapter IDs.

        Returns:
            Bluetooth version as a float (e.g. ``5.0``), or *None*.
        """
        # Try LmpVersion from radio info first
        lmp = self._bt_radio_info.get("LmpVersion", "")
        if lmp:
            try:
                lmp_int = int(lmp)
                # LMP version mapping (approximate)
                lmp_map = {
                    6: 4.0, 7: 4.1, 8: 4.2, 9: 5.0,
                    10: 5.1, 11: 5.2, 12: 5.3, 13: 5.4,
                }
                return lmp_map.get(lmp_int, float(lmp_int))
            except (ValueError, TypeError):
                pass

        # Fallback: scan adapter DeviceIDs for version patterns
        for adapter in self._bt_adapters:
            device_id = adapter.get("DeviceID", "") + adapter.get("InstanceId", "")
            # Look for patterns like "Ver5.0" or "BT5"
            upper = device_id.upper()
            for token in upper.replace("\\", " ").replace("&", " ").split():
                if token.startswith("VER") and len(token) > 3:
                    try:
                        return float(token[3:])
                    except ValueError:
                        pass
        return None

    @staticmethod
    def _parse_csv(raw: str) -> list[dict[str, str]]:
        """Parse CSV text (with quoted fields) into list of dicts."""
        lines = raw.strip().splitlines()
        if len(lines) < 2:
            return []
        headers = [h.strip('"') for h in lines[0].split(",")]
        rows: list[dict[str, str]] = []
        for line in lines[1:]:
            values = [v.strip('"') for v in line.split(",")]
            if len(values) == len(headers):
                rows.append(dict(zip(headers, values)))
        return rows
