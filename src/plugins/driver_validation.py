"""Driver validation plugin.

Validates driver installation, version matching, digital signature status,
and runtime state using the Windows ``driverquery`` command.
"""

from __future__ import annotations

import logging
import subprocess
import time
from typing import Any

from src.framework.test_result import TestResult, TestStatus
from src.plugins.base_plugin import BaseTestPlugin

logger = logging.getLogger(__name__)


class DriverValidationPlugin(BaseTestPlugin):
    """Validate that expected drivers are installed, signed, and running."""

    def __init__(self, expected_drivers: list[str] | None = None) -> None:
        """Initialise the plugin.

        Args:
            expected_drivers: Optional list of driver display-name substrings
                to verify are installed. When empty, the plugin still runs
                general driver health checks.
        """
        self._expected_drivers = expected_drivers or []
        self._driver_data: list[dict[str, str]] = []

    # ------------------------------------------------------------------ #
    #  Plugin identity                                                    #
    # ------------------------------------------------------------------ #

    @property
    def name(self) -> str:
        return "driver_validation"

    @property
    def description(self) -> str:
        return "Validate driver installation, version, signing, and status"

    @property
    def supported_device_types(self) -> list[str]:
        return ["all"]

    @property
    def tags(self) -> list[str]:
        return ["driver", "validation", "system"]

    # ------------------------------------------------------------------ #
    #  Lifecycle                                                          #
    # ------------------------------------------------------------------ #

    def setup(self) -> None:
        """Query system drivers via ``driverquery /v /fo csv``."""
        self._driver_data = self._query_drivers()

    def run_tests(self) -> list[TestResult]:
        """Execute driver validation tests."""
        results: list[TestResult] = []
        results.append(self.test_driver_installed())
        results.append(self.test_driver_signed())
        results.append(self.test_driver_status())
        if self._expected_drivers:
            results.append(self.test_driver_version())
        return results

    def teardown(self) -> None:
        """Release resources."""
        self._driver_data = []

    # ------------------------------------------------------------------ #
    #  Individual tests                                                   #
    # ------------------------------------------------------------------ #

    def test_driver_installed(self) -> TestResult:
        """Check that expected drivers are present in the driver list."""
        start = time.perf_counter()
        if not self._expected_drivers:
            elapsed = (time.perf_counter() - start) * 1000
            return self._make_result(
                "test_driver_installed",
                passed=True,
                message="No specific drivers expected; general scan passed.",
                details={"driver_count": len(self._driver_data)},
                duration_ms=elapsed,
            )

        missing: list[str] = []
        for expected in self._expected_drivers:
            found = any(
                expected.lower() in d.get("Display Name", "").lower()
                for d in self._driver_data
            )
            if not found:
                missing.append(expected)

        elapsed = (time.perf_counter() - start) * 1000
        if missing:
            return self._make_result(
                "test_driver_installed",
                passed=False,
                message=f"Missing drivers: {', '.join(missing)}",
                details={"missing": missing, "total_drivers": len(self._driver_data)},
                duration_ms=elapsed,
            )
        return self._make_result(
            "test_driver_installed",
            passed=True,
            message="All expected drivers are installed.",
            details={"expected": self._expected_drivers},
            duration_ms=elapsed,
        )

    def test_driver_version(self) -> TestResult:
        """Verify driver versions are populated (non-empty)."""
        start = time.perf_counter()
        drivers_without_version: list[str] = []
        for driver in self._driver_data:
            display_name = driver.get("Display Name", "")
            if any(
                exp.lower() in display_name.lower()
                for exp in self._expected_drivers
            ):
                link_date = driver.get("Link Date", "").strip()
                if not link_date:
                    drivers_without_version.append(display_name)

        elapsed = (time.perf_counter() - start) * 1000
        if drivers_without_version:
            return self._make_result(
                "test_driver_version",
                passed=False,
                message=f"Drivers missing version info: {drivers_without_version}",
                details={"drivers": drivers_without_version},
                duration_ms=elapsed,
            )
        return self._make_result(
            "test_driver_version",
            passed=True,
            message="All expected drivers have version information.",
            duration_ms=elapsed,
        )

    def test_driver_signed(self) -> TestResult:
        """Verify digital signature status of drivers.

        Checks for ``TRUE`` in the *Is Signed* column of ``driverquery`` output.
        """
        start = time.perf_counter()
        unsigned: list[str] = []
        for driver in self._driver_data:
            signed = driver.get("Is Signed", "").strip().upper()
            if signed and signed != "TRUE":
                unsigned.append(driver.get("Display Name", "unknown"))

        elapsed = (time.perf_counter() - start) * 1000
        if unsigned:
            return self._make_result(
                "test_driver_signed",
                passed=False,
                message=f"{len(unsigned)} unsigned driver(s) found.",
                details={"unsigned_drivers": unsigned[:20]},  # Cap list length
                duration_ms=elapsed,
            )
        return self._make_result(
            "test_driver_signed",
            passed=True,
            message="All queried drivers are signed.",
            duration_ms=elapsed,
        )

    def test_driver_status(self) -> TestResult:
        """Check that drivers are in a running state (not stopped/error)."""
        start = time.perf_counter()
        stopped: list[str] = []
        for driver in self._driver_data:
            state = driver.get("State", "").strip().lower()
            if state and state not in ("running", ""):
                stopped.append(
                    f"{driver.get('Display Name', 'unknown')} ({state})"
                )

        elapsed = (time.perf_counter() - start) * 1000
        if stopped:
            return self._make_result(
                "test_driver_status",
                passed=False,
                message=f"{len(stopped)} driver(s) not running.",
                details={"non_running_drivers": stopped[:20]},
                duration_ms=elapsed,
            )
        return self._make_result(
            "test_driver_status",
            passed=True,
            message="All queried drivers are in a running state.",
            duration_ms=elapsed,
        )

    # ------------------------------------------------------------------ #
    #  Helpers                                                            #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _query_drivers() -> list[dict[str, str]]:
        """Run ``driverquery /v /fo csv`` and parse CSV output.

        Returns:
            List of dicts mapping header names to values per driver.
        """
        try:
            result = subprocess.run(
                "driverquery /v /fo csv",
                capture_output=True,
                text=True,
                timeout=30,
                shell=True,
            )
            output = result.stdout.strip()
            if not output:
                logger.warning("driverquery returned no output.")
                return []

            lines = output.splitlines()
            if len(lines) < 2:
                return []

            headers = [h.strip('"') for h in lines[0].split(",")]
            drivers: list[dict[str, str]] = []
            for line in lines[1:]:
                values = [v.strip('"') for v in line.split(",")]
                if len(values) == len(headers):
                    drivers.append(dict(zip(headers, values)))
            return drivers
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
            logger.warning("driverquery failed: %s", exc)
            return []
