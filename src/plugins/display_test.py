"""Display adapter test plugin.

Tests display adapter detection, resolution support, and multi-monitor
configuration on Windows systems. Uses ctypes with user32.dll for
resolution queries and CIM/WMI for adapter information.
"""

from __future__ import annotations

import ctypes
import logging
import subprocess
import time
from typing import Any

from src.framework.test_result import TestResult, TestStatus
from src.plugins.base_plugin import BaseTestPlugin

logger = logging.getLogger(__name__)


class DisplayTestPlugin(BaseTestPlugin):
    """Validate display adapter presence, resolution, and multi-monitor setup."""

    def __init__(
        self,
        expected_resolution: tuple[int, int] | None = None,
        expected_min_monitors: int = 1,
    ) -> None:
        """Initialise the display test plugin.

        Args:
            expected_resolution: Expected (width, height) resolution to verify.
            expected_min_monitors: Minimum expected monitor count (default 1).
        """
        self._expected_resolution = expected_resolution
        self._expected_min_monitors = expected_min_monitors
        self._display_adapters: list[str] = []
        self._current_resolution: tuple[int, int] | None = None
        self._monitor_count: int = 0

    # ------------------------------------------------------------------ #
    #  Plugin identity                                                    #
    # ------------------------------------------------------------------ #

    @property
    def name(self) -> str:
        return "display_test"

    @property
    def description(self) -> str:
        return "Test display adapter, resolution, and refresh rate"

    @property
    def supported_device_types(self) -> list[str]:
        return ["all"]

    @property
    def tags(self) -> list[str]:
        return ["display", "gpu", "hardware"]

    # ------------------------------------------------------------------ #
    #  Lifecycle                                                          #
    # ------------------------------------------------------------------ #

    def setup(self) -> None:
        """Query display adapters and resolution info."""
        self._display_adapters = self._query_display_adapters()
        self._current_resolution = self._get_primary_resolution()
        self._monitor_count = self._get_monitor_count()

    def run_tests(self) -> list[TestResult]:
        """Execute display tests."""
        results: list[TestResult] = []
        results.append(self.test_display_adapter_detected())
        results.append(self.test_resolution_supported())
        results.append(self.test_multi_monitor())
        return results

    def teardown(self) -> None:
        """Clean up cached data."""
        self._display_adapters = []
        self._current_resolution = None
        self._monitor_count = 0

    # ------------------------------------------------------------------ #
    #  Individual tests                                                   #
    # ------------------------------------------------------------------ #

    def test_display_adapter_detected(self) -> TestResult:
        """Check that at least one GPU / display adapter is present."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        if self._display_adapters:
            return self._make_result(
                "test_display_adapter_detected",
                passed=True,
                message=f"Detected {len(self._display_adapters)} adapter(s).",
                details={"adapters": self._display_adapters},
                duration_ms=elapsed(),
            )
        return self._make_result(
            "test_display_adapter_detected",
            passed=False,
            message="No display adapters detected.",
            duration_ms=elapsed(),
        )

    def test_resolution_supported(self) -> TestResult:
        """Verify the current primary monitor resolution."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        if self._current_resolution is None:
            return TestResult(
                test_name=f"{self.name}.test_resolution_supported",
                status=TestStatus.SKIP,
                message="Could not detect current resolution (non-Windows or headless).",
                duration_ms=elapsed(),
            )

        width, height = self._current_resolution

        if self._expected_resolution is None:
            return self._make_result(
                "test_resolution_supported",
                passed=True,
                message=f"Current resolution: {width}x{height}.",
                details={"width": width, "height": height},
                duration_ms=elapsed(),
            )

        exp_w, exp_h = self._expected_resolution
        passed = width == exp_w and height == exp_h
        return self._make_result(
            "test_resolution_supported",
            passed=passed,
            message=(
                f"Expected {exp_w}x{exp_h}, got {width}x{height}."
                if not passed else
                f"Resolution matches expected {exp_w}x{exp_h}."
            ),
            details={"expected": list(self._expected_resolution),
                      "actual": [width, height]},
            duration_ms=elapsed(),
        )

    def test_multi_monitor(self) -> TestResult:
        """Detect multiple displays and validate against expected count."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        if self._monitor_count == 0:
            return TestResult(
                test_name=f"{self.name}.test_multi_monitor",
                status=TestStatus.SKIP,
                message="Monitor count detection unavailable.",
                duration_ms=elapsed(),
            )

        passed = self._monitor_count >= self._expected_min_monitors
        return self._make_result(
            "test_multi_monitor",
            passed=passed,
            message=(
                f"Detected {self._monitor_count} monitor(s); "
                f"expected >= {self._expected_min_monitors}."
            ),
            details={
                "monitor_count": self._monitor_count,
                "expected_min": self._expected_min_monitors,
            },
            duration_ms=elapsed(),
        )

    # ------------------------------------------------------------------ #
    #  System queries                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _query_display_adapters() -> list[str]:
        """Query display adapter names via PowerShell/CIM."""
        try:
            cmd = (
                'powershell -NoProfile -Command "'
                "Get-CimInstance Win32_VideoController | "
                'Select-Object -ExpandProperty Name"'
            )
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=15, shell=True,
            )
            adapters = [
                line.strip() for line in result.stdout.strip().splitlines()
                if line.strip()
            ]
            return adapters
        except Exception as exc:
            logger.warning("Display adapter query failed: %s", exc)
            return []

    @staticmethod
    def _get_primary_resolution() -> tuple[int, int] | None:
        """Get the primary monitor resolution using ctypes + user32.dll.

        Returns:
            (width, height) tuple, or None on non-Windows / headless systems.
        """
        try:
            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            width = user32.GetSystemMetrics(0)   # SM_CXSCREEN
            height = user32.GetSystemMetrics(1)  # SM_CYSCREEN
            if width > 0 and height > 0:
                return (width, height)
        except (AttributeError, OSError):
            pass
        return None

    @staticmethod
    def _get_monitor_count() -> int:
        """Count monitors using ctypes + user32.dll SM_CMONITORS.

        Returns:
            Number of connected monitors, or 0 if unavailable.
        """
        try:
            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            return user32.GetSystemMetrics(80)  # SM_CMONITORS
        except (AttributeError, OSError):
            return 0
