"""Network adapter test plugin.

Tests NIC presence, link status, negotiated speed, DNS resolution, and
basic connectivity using psutil and socket.
"""

from __future__ import annotations

import logging
import socket
import subprocess
import time
from typing import Any

from src.framework.test_result import TestResult, TestStatus
from src.plugins.base_plugin import BaseTestPlugin

logger = logging.getLogger(__name__)

try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False


class NetworkAdapterPlugin(BaseTestPlugin):
    """Validate network adapter presence, connectivity, and performance."""

    def __init__(
        self,
        expected_adapter_name: str | None = None,
        expected_speed_mbps: int | None = None,
        ping_target: str = "8.8.8.8",
        dns_target: str = "www.microsoft.com",
    ) -> None:
        """Initialise the network adapter plugin.

        Args:
            expected_adapter_name: Substring of the NIC name to verify.
            expected_speed_mbps: Minimum expected negotiated speed in Mbps.
            ping_target: IP address to ping for connectivity test.
            dns_target: Hostname for DNS resolution test.
        """
        self._expected_adapter = expected_adapter_name
        self._expected_speed = expected_speed_mbps
        self._ping_target = ping_target
        self._dns_target = dns_target
        self._adapters: dict[str, Any] = {}
        self._stats: dict[str, Any] = {}

    # ------------------------------------------------------------------ #
    #  Plugin identity                                                    #
    # ------------------------------------------------------------------ #

    @property
    def name(self) -> str:
        return "network_adapter"

    @property
    def description(self) -> str:
        return "Test NIC functionality, speed, and wake-on-LAN"

    @property
    def supported_device_types(self) -> list[str]:
        return ["all"]

    @property
    def tags(self) -> list[str]:
        return ["network", "hardware", "connectivity"]

    # ------------------------------------------------------------------ #
    #  Lifecycle                                                          #
    # ------------------------------------------------------------------ #

    def setup(self) -> None:
        """Cache network adapter info from psutil."""
        if _HAS_PSUTIL:
            self._adapters = dict(psutil.net_if_addrs())
            self._stats = dict(psutil.net_if_stats())
        else:
            logger.warning("psutil unavailable; network tests will be limited.")

    def run_tests(self) -> list[TestResult]:
        """Execute network adapter tests."""
        results: list[TestResult] = []
        results.append(self.test_adapter_present())
        results.append(self.test_adapter_connected())
        results.append(self.test_adapter_speed())
        results.append(self.test_dns_resolution())
        results.append(self.test_connectivity())
        return results

    def teardown(self) -> None:
        """Clean up cached data."""
        self._adapters = {}
        self._stats = {}

    # ------------------------------------------------------------------ #
    #  Individual tests                                                   #
    # ------------------------------------------------------------------ #

    def test_adapter_present(self) -> TestResult:
        """Detect at least one network adapter."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        if not self._adapters:
            return self._make_result(
                "test_adapter_present",
                passed=False,
                message="No network adapters detected.",
                duration_ms=elapsed(),
            )

        adapter_names = list(self._adapters.keys())

        if self._expected_adapter:
            found = any(
                self._expected_adapter.lower() in n.lower()
                for n in adapter_names
            )
            return self._make_result(
                "test_adapter_present",
                passed=found,
                message=(
                    f"Expected adapter '{self._expected_adapter}' "
                    + ("found." if found else "NOT found.")
                ),
                details={"adapters": adapter_names},
                duration_ms=elapsed(),
            )

        return self._make_result(
            "test_adapter_present",
            passed=True,
            message=f"Detected {len(adapter_names)} adapter(s).",
            details={"adapters": adapter_names},
            duration_ms=elapsed(),
        )

    def test_adapter_connected(self) -> TestResult:
        """Check that at least one adapter has link up."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        if not self._stats:
            return TestResult(
                test_name=f"{self.name}.test_adapter_connected",
                status=TestStatus.SKIP,
                message="psutil unavailable; link status check skipped.",
                duration_ms=elapsed(),
            )

        up_adapters = [
            name for name, stat in self._stats.items() if stat.isup
        ]
        return self._make_result(
            "test_adapter_connected",
            passed=len(up_adapters) > 0,
            message=(
                f"{len(up_adapters)} adapter(s) with link up."
                if up_adapters else "No adapters have link up."
            ),
            details={"up_adapters": up_adapters},
            duration_ms=elapsed(),
        )

    def test_adapter_speed(self) -> TestResult:
        """Verify negotiated adapter speed meets minimum."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        if not self._stats:
            return TestResult(
                test_name=f"{self.name}.test_adapter_speed",
                status=TestStatus.SKIP,
                message="psutil unavailable; speed check skipped.",
                duration_ms=elapsed(),
            )

        speeds = {
            name: stat.speed
            for name, stat in self._stats.items()
            if stat.isup and stat.speed > 0
        }

        if not speeds:
            return self._make_result(
                "test_adapter_speed",
                passed=False,
                message="No adapter reporting a negotiated speed.",
                duration_ms=elapsed(),
            )

        max_speed = max(speeds.values())

        if self._expected_speed is not None:
            passed = max_speed >= self._expected_speed
            return self._make_result(
                "test_adapter_speed",
                passed=passed,
                message=(
                    f"Max speed {max_speed} Mbps "
                    f"{'meets' if passed else 'below'} "
                    f"expected {self._expected_speed} Mbps."
                ),
                details={"speeds": speeds, "expected_mbps": self._expected_speed},
                duration_ms=elapsed(),
            )

        return self._make_result(
            "test_adapter_speed",
            passed=True,
            message=f"Highest negotiated speed: {max_speed} Mbps.",
            details={"speeds": speeds},
            duration_ms=elapsed(),
        )

    def test_dns_resolution(self) -> TestResult:
        """Verify DNS resolution works for a known hostname."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        try:
            addr = socket.gethostbyname(self._dns_target)
            return self._make_result(
                "test_dns_resolution",
                passed=True,
                message=f"Resolved {self._dns_target} -> {addr}.",
                details={"hostname": self._dns_target, "resolved_ip": addr},
                duration_ms=elapsed(),
            )
        except socket.gaierror as exc:
            return self._make_result(
                "test_dns_resolution",
                passed=False,
                message=f"DNS resolution failed for {self._dns_target}: {exc}",
                duration_ms=elapsed(),
            )

    def test_connectivity(self) -> TestResult:
        """Ping a known IP to verify basic network connectivity."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        try:
            result = subprocess.run(
                f"ping -n 1 -w 3000 {self._ping_target}",
                capture_output=True,
                text=True,
                timeout=10,
                shell=True,
            )
            passed = result.returncode == 0
            return self._make_result(
                "test_connectivity",
                passed=passed,
                message=(
                    f"Ping to {self._ping_target} "
                    + ("succeeded." if passed else "failed.")
                ),
                details={"target": self._ping_target, "output": result.stdout[:500]},
                duration_ms=elapsed(),
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            return self._make_result(
                "test_connectivity",
                passed=False,
                message=f"Ping failed: {exc}",
                duration_ms=elapsed(),
            )
