"""Storage device test plugin.

Tests drive detection, free space, SMART health status, and basic read/write
throughput on Windows systems using psutil and temporary file I/O.
"""

from __future__ import annotations

import logging
import os
import tempfile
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


class StorageDevicePlugin(BaseTestPlugin):
    """Validate storage drive presence, health, space, and throughput."""

    def __init__(
        self,
        min_free_gb: float = 10.0,
        expected_drives: list[str] | None = None,
        write_test_size_mb: int = 10,
    ) -> None:
        """Initialise the storage device plugin.

        Args:
            min_free_gb: Minimum free disk space required (in GB).
            expected_drives: List of mount points (e.g., ``['C:\\\\']``) that
                must be present.
            write_test_size_mb: Size of temporary file for read/write benchmark.
        """
        self._min_free_gb = min_free_gb
        self._expected_drives = expected_drives or []
        self._write_test_size_mb = write_test_size_mb
        self._partitions: list[Any] = []

    # ------------------------------------------------------------------ #
    #  Plugin identity                                                    #
    # ------------------------------------------------------------------ #

    @property
    def name(self) -> str:
        return "storage_device"

    @property
    def description(self) -> str:
        return "Test storage device SMART status, throughput, and capacity"

    @property
    def supported_device_types(self) -> list[str]:
        return ["all"]

    @property
    def tags(self) -> list[str]:
        return ["storage", "hardware", "disk"]

    # ------------------------------------------------------------------ #
    #  Lifecycle                                                          #
    # ------------------------------------------------------------------ #

    def setup(self) -> None:
        """Cache partition information from psutil."""
        if _HAS_PSUTIL:
            self._partitions = psutil.disk_partitions(all=False)
        else:
            logger.warning("psutil unavailable; storage tests limited.")

    def run_tests(self) -> list[TestResult]:
        """Execute storage tests."""
        results: list[TestResult] = []
        results.append(self.test_drive_detected())
        results.append(self.test_drive_space())
        results.append(self.test_drive_health())
        results.append(self.test_read_write())
        return results

    def teardown(self) -> None:
        """Clean up."""
        self._partitions = []

    # ------------------------------------------------------------------ #
    #  Individual tests                                                   #
    # ------------------------------------------------------------------ #

    def test_drive_detected(self) -> TestResult:
        """Check that expected drives / partitions are present."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        if not self._partitions:
            return self._make_result(
                "test_drive_detected",
                passed=False,
                message="No partitions detected (psutil may be unavailable).",
                duration_ms=elapsed(),
            )

        mount_points = [p.mountpoint for p in self._partitions]

        if not self._expected_drives:
            return self._make_result(
                "test_drive_detected",
                passed=True,
                message=f"Detected {len(mount_points)} drive(s).",
                details={"drives": mount_points},
                duration_ms=elapsed(),
            )

        missing = [
            d for d in self._expected_drives if d not in mount_points
        ]
        return self._make_result(
            "test_drive_detected",
            passed=len(missing) == 0,
            message=(
                "All expected drives present."
                if not missing else
                f"Missing drives: {missing}"
            ),
            details={"expected": self._expected_drives, "found": mount_points,
                      "missing": missing},
            duration_ms=elapsed(),
        )

    def test_drive_space(self) -> TestResult:
        """Verify minimum free disk space on all partitions."""
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        if not _HAS_PSUTIL:
            return TestResult(
                test_name=f"{self.name}.test_drive_space",
                status=TestStatus.SKIP,
                message="psutil unavailable; disk space check skipped.",
                duration_ms=elapsed(),
            )

        low_space: list[dict[str, Any]] = []
        all_drives: list[dict[str, Any]] = []

        for part in self._partitions:
            try:
                usage = psutil.disk_usage(part.mountpoint)
                free_gb = round(usage.free / (1024 ** 3), 2)
                info = {
                    "mount": part.mountpoint,
                    "free_gb": free_gb,
                    "total_gb": round(usage.total / (1024 ** 3), 2),
                }
                all_drives.append(info)
                if free_gb < self._min_free_gb:
                    low_space.append(info)
            except (PermissionError, OSError):
                continue

        if low_space:
            return self._make_result(
                "test_drive_space",
                passed=False,
                message=(
                    f"{len(low_space)} drive(s) below "
                    f"{self._min_free_gb} GB free."
                ),
                details={"low_space_drives": low_space, "all_drives": all_drives},
                duration_ms=elapsed(),
            )

        return self._make_result(
            "test_drive_space",
            passed=True,
            message=f"All drives have >= {self._min_free_gb} GB free.",
            details={"drives": all_drives},
            duration_ms=elapsed(),
        )

    def test_drive_health(self) -> TestResult:
        """Basic SMART health status check (if available via wmic).

        Falls back to SKIP if the SMART query is unsupported.
        """
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        try:
            import subprocess
            result = subprocess.run(
                'wmic diskdrive get Status /value',
                capture_output=True,
                text=True,
                timeout=15,
                shell=True,
            )
            statuses: list[str] = []
            for line in result.stdout.splitlines():
                if line.startswith("Status="):
                    statuses.append(line.split("=", 1)[1].strip())

            if not statuses:
                return TestResult(
                    test_name=f"{self.name}.test_drive_health",
                    status=TestStatus.SKIP,
                    message="SMART status not available.",
                    duration_ms=elapsed(),
                )

            unhealthy = [s for s in statuses if s.upper() != "OK"]
            return self._make_result(
                "test_drive_health",
                passed=len(unhealthy) == 0,
                message=(
                    "All drives report OK status."
                    if not unhealthy else
                    f"Unhealthy drive(s): {unhealthy}"
                ),
                details={"statuses": statuses},
                duration_ms=elapsed(),
            )
        except Exception as exc:
            return TestResult(
                test_name=f"{self.name}.test_drive_health",
                status=TestStatus.SKIP,
                message=f"SMART check unavailable: {exc}",
                duration_ms=elapsed(),
            )

    def test_read_write(self) -> TestResult:
        """Basic sequential read/write benchmark using a temporary file.

        Writes ``write_test_size_mb`` of data, then reads it back, measuring
        throughput in MB/s.
        """
        start = time.perf_counter()
        elapsed = lambda: (time.perf_counter() - start) * 1000  # noqa: E731

        size_bytes = self._write_test_size_mb * 1024 * 1024
        data = os.urandom(size_bytes)

        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".tmp") as tmp:
                tmp_path = tmp.name

                # Write benchmark
                w_start = time.perf_counter()
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())
                w_elapsed = time.perf_counter() - w_start

            # Read benchmark
            r_start = time.perf_counter()
            with open(tmp_path, "rb") as fh:
                read_data = fh.read()
            r_elapsed = time.perf_counter() - r_start

            os.unlink(tmp_path)

            write_mbps = (self._write_test_size_mb / w_elapsed) if w_elapsed > 0 else 0
            read_mbps = (self._write_test_size_mb / r_elapsed) if r_elapsed > 0 else 0
            integrity = (read_data == data)

            return self._make_result(
                "test_read_write",
                passed=integrity,
                message=(
                    f"Write: {write_mbps:.1f} MB/s, Read: {read_mbps:.1f} MB/s, "
                    f"Integrity: {'OK' if integrity else 'MISMATCH'}"
                ),
                details={
                    "write_mbps": round(write_mbps, 2),
                    "read_mbps": round(read_mbps, 2),
                    "size_mb": self._write_test_size_mb,
                    "integrity": integrity,
                },
                duration_ms=elapsed(),
            )
        except Exception as exc:
            return self._make_result(
                "test_read_write",
                passed=False,
                message=f"Read/write test failed: {exc}",
                duration_ms=elapsed(),
            )
