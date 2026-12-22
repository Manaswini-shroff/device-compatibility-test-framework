"""Test result data structures for capturing and aggregating test outcomes.

Provides dataclasses for individual test results, suite-level aggregation,
and full test reports with system metadata.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional


class TestStatus(enum.Enum):
    """Possible statuses for a test case execution."""

    PASS = "PASS"
    FAIL = "FAIL"
    SKIP = "SKIP"
    ERROR = "ERROR"


@dataclass
class TestResult:
    """Represents the outcome of a single test case.

    Attributes:
        test_name: Fully qualified name of the test (e.g., 'driver_validation.test_driver_signed').
        status: Pass, fail, skip, or error status.
        duration_ms: Execution time in milliseconds.
        message: Human-readable summary of the result.
        details: Arbitrary key-value metadata (stack traces, expected/actual values, etc.).
        timestamp: When the test was executed.
    """

    test_name: str
    status: TestStatus
    duration_ms: float = 0.0
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)

    @property
    def passed(self) -> bool:
        """Return True if the test passed."""
        return self.status == TestStatus.PASS

    @property
    def failed(self) -> bool:
        """Return True if the test failed."""
        return self.status == TestStatus.FAIL

    def to_dict(self) -> dict[str, Any]:
        """Serialize the test result to a dictionary."""
        return {
            "test_name": self.test_name,
            "status": self.status.value,
            "duration_ms": self.duration_ms,
            "message": self.message,
            "details": self.details,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class TestSuiteResult:
    """Aggregated results for a test suite (a group of related tests).

    Attributes:
        suite_name: Name of the test suite (e.g., 'driver_validation').
        results: List of individual test results.
        device_info: Optional device metadata captured during the run.
        total_duration_ms: Total wall-clock time for the suite in milliseconds.
    """

    suite_name: str
    results: list[TestResult] = field(default_factory=list)
    device_info: Optional[dict[str, Any]] = None
    total_duration_ms: float = 0.0

    @property
    def total(self) -> int:
        """Total number of tests in the suite."""
        return len(self.results)

    @property
    def passed(self) -> int:
        """Number of tests that passed."""
        return sum(1 for r in self.results if r.status == TestStatus.PASS)

    @property
    def failed(self) -> int:
        """Number of tests that failed."""
        return sum(1 for r in self.results if r.status == TestStatus.FAIL)

    @property
    def skipped(self) -> int:
        """Number of tests that were skipped."""
        return sum(1 for r in self.results if r.status == TestStatus.SKIP)

    @property
    def errors(self) -> int:
        """Number of tests that encountered errors."""
        return sum(1 for r in self.results if r.status == TestStatus.ERROR)

    @property
    def pass_rate(self) -> float:
        """Pass rate as a percentage (0-100)."""
        if self.total == 0:
            return 0.0
        return (self.passed / self.total) * 100.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize the suite result to a dictionary."""
        return {
            "suite_name": self.suite_name,
            "total": self.total,
            "passed": self.passed,
            "failed": self.failed,
            "skipped": self.skipped,
            "errors": self.errors,
            "pass_rate": round(self.pass_rate, 2),
            "total_duration_ms": self.total_duration_ms,
            "device_info": self.device_info,
            "results": [r.to_dict() for r in self.results],
        }


@dataclass
class TestReport:
    """Top-level test report aggregating all suite results.

    Attributes:
        suite_results: List of suite-level result aggregations.
        system_info: Detected system information at the time of the run.
        start_time: When the overall test run started.
        end_time: When the overall test run ended.
    """

    suite_results: list[TestSuiteResult] = field(default_factory=list)
    system_info: Optional[dict[str, Any]] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

    @property
    def overall_status(self) -> TestStatus:
        """Determine overall status across all suites.

        Returns PASS only if every test passed; FAIL if any test failed;
        ERROR if any test errored; SKIP if all were skipped.
        """
        all_results = [r for suite in self.suite_results for r in suite.results]
        if not all_results:
            return TestStatus.SKIP
        if any(r.status == TestStatus.ERROR for r in all_results):
            return TestStatus.ERROR
        if any(r.status == TestStatus.FAIL for r in all_results):
            return TestStatus.FAIL
        if all(r.status == TestStatus.SKIP for r in all_results):
            return TestStatus.SKIP
        return TestStatus.PASS

    @property
    def total_duration_ms(self) -> float:
        """Total duration across all suites in milliseconds."""
        return sum(s.total_duration_ms for s in self.suite_results)

    @property
    def total_tests(self) -> int:
        """Total number of tests across all suites."""
        return sum(s.total for s in self.suite_results)

    @property
    def total_passed(self) -> int:
        """Total number of passed tests across all suites."""
        return sum(s.passed for s in self.suite_results)

    @property
    def total_failed(self) -> int:
        """Total number of failed tests across all suites."""
        return sum(s.failed for s in self.suite_results)

    @property
    def total_skipped(self) -> int:
        """Total number of skipped tests across all suites."""
        return sum(s.skipped for s in self.suite_results)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the full report to a dictionary."""
        return {
            "overall_status": self.overall_status.value,
            "total_tests": self.total_tests,
            "total_passed": self.total_passed,
            "total_failed": self.total_failed,
            "total_skipped": self.total_skipped,
            "total_duration_ms": self.total_duration_ms,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "system_info": self.system_info,
            "suite_results": [s.to_dict() for s in self.suite_results],
        }
