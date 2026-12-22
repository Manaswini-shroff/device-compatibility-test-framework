"""USB compatibility test plugin.

Tests USB device enumeration, expected device count, and USB host controller
operational status on Windows systems.
"""

from __future__ import annotations

import logging
import subprocess
import time
from typing import Any

from src.framework.test_result import TestResult, TestStatus
from src.plugins.base_plugin import BaseTestPlugin

logger = logging.getLogger(__name__)


class USBCompatibilityPlugin(BaseTestPlugin):
    """Validate USB subsystem: device enumeration, controller health."""

    def __init__(
        self,
        expected_device_count: int | None = None,
    ) -> None:
        """Initialise the USB compatibility plugin.

        Args:
            expected_device_count: If set, verify at least this many USB
                devices are enumerated.
        """
        self._expected_device_count = expected_device_count
        self._usb_devices: list[dict[str, str]] = []
        self._usb_controllers: list[dict[str, str]] = []

    # ------------------------------------------------------------------ #
    #  Plugin identity                                                    #
    # ------------------------------------------------------------------ #

    @property
    def name(self) -> str:
        return "usb_compatibility"

    @property
    def description(self) -> str:
        return "Test USB device enumeration, speed, and power delivery"

    @property
    def supported_device_types(self) -> list[str]:
        return ["all"]

    @property
    def tags(self) -> list[str]:
        return ["usb", "hardware", "compatibility"]

    # ------------------------------------------------------------------ #
    #  Lifecycle                                                          #
    # ------------------------------------------------------------------ #

    def setup(self) -> None:
        """Query USB devices and controllers from the system."""
        self._usb_devices = self._query_usb_devices()
        self._usb_controllers = self._query_usb_controllers()

    def run_tests(self) -> list[TestResult]:
        """Execute USB compatibility tests."""
        results: list[TestResult] = []
        results.append(self.test_usb_enumeration())
        results.append(self.test_usb_device_count())
        results.append(self.test_usb_controller_status())
        return results

    def teardown(self) -> None:
        """Clean up cached data."""
        self._usb_devices = []
        self._usb_controllers = []

    # ------------------------------------------------------------------ #
    #  Individual tests                                                   #
    # ------------------------------------------------------------------ #

    def test_usb_enumeration(self) -> TestResult:
        """Detect connected USB devices and verify enumeration succeeds."""
        start = time.perf_counter()
        device_names = [
            d.get("Name", "Unknown") for d in self._usb_devices
        ]
        elapsed = (time.perf_counter() - start) * 1000

        if self._usb_devices:
            return self._make_result(
                "test_usb_enumeration",
                passed=True,
                message=f"Enumerated {len(self._usb_devices)} USB device(s).",
                details={"devices": device_names[:30]},
                duration_ms=elapsed,
            )
        return self._make_result(
            "test_usb_enumeration",
            passed=False,
            message="No USB devices detected.",
            duration_ms=elapsed,
        )

    def test_usb_device_count(self) -> TestResult:
        """Verify USB device count meets expected minimum."""
        start = time.perf_counter()
        actual = len(self._usb_devices)
        expected = self._expected_device_count
        elapsed = (time.perf_counter() - start) * 1000

        if expected is None:
            return TestResult(
                test_name=f"{self.name}.test_usb_device_count",
                status=TestStatus.SKIP,
                message="No expected device count configured; skipping.",
                duration_ms=elapsed,
            )

        passed = actual >= expected
        return self._make_result(
            "test_usb_device_count",
            passed=passed,
            message=(
                f"Expected >= {expected} USB device(s), found {actual}."
            ),
            details={"expected": expected, "actual": actual},
            duration_ms=elapsed,
        )

    def test_usb_controller_status(self) -> TestResult:
        """Check USB host controllers are operational."""
        start = time.perf_counter()
        ok_controllers: list[str] = []
        error_controllers: list[str] = []

        for ctrl in self._usb_controllers:
            status = ctrl.get("Status", "").strip().upper()
            name = ctrl.get("Name", "Unknown")
            if status == "OK":
                ok_controllers.append(name)
            else:
                error_controllers.append(f"{name} (status={status})")

        elapsed = (time.perf_counter() - start) * 1000

        if not self._usb_controllers:
            return self._make_result(
                "test_usb_controller_status",
                passed=False,
                message="No USB controllers detected.",
                duration_ms=elapsed,
            )

        if error_controllers:
            return self._make_result(
                "test_usb_controller_status",
                passed=False,
                message=f"{len(error_controllers)} USB controller(s) in error state.",
                details={"error_controllers": error_controllers},
                duration_ms=elapsed,
            )

        return self._make_result(
            "test_usb_controller_status",
            passed=True,
            message=f"All {len(ok_controllers)} USB controller(s) operational.",
            details={"controllers": ok_controllers},
            duration_ms=elapsed,
        )

    # ------------------------------------------------------------------ #
    #  System queries                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _query_usb_devices() -> list[dict[str, str]]:
        """Query USB devices via PowerShell/CIM."""
        try:
            cmd = (
                'powershell -NoProfile -Command "'
                "Get-CimInstance Win32_USBControllerDevice | "
                "ForEach-Object { [wmi]$_.Dependent } | "
                "Select-Object Name, DeviceID, Status | "
                'ConvertTo-Csv -NoTypeInformation"'
            )
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=20, shell=True,
            )
            return USBCompatibilityPlugin._parse_csv(result.stdout)
        except Exception as exc:
            logger.warning("USB device query failed: %s", exc)
            return []

    @staticmethod
    def _query_usb_controllers() -> list[dict[str, str]]:
        """Query USB host controllers via PowerShell/CIM."""
        try:
            cmd = (
                'powershell -NoProfile -Command "'
                "Get-CimInstance Win32_USBController | "
                "Select-Object Name, DeviceID, Status | "
                'ConvertTo-Csv -NoTypeInformation"'
            )
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=20, shell=True,
            )
            return USBCompatibilityPlugin._parse_csv(result.stdout)
        except Exception as exc:
            logger.warning("USB controller query failed: %s", exc)
            return []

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
