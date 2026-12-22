"""Abstract base class for all test plugins.

Every test plugin must subclass :class:`BaseTestPlugin` and implement the
abstract methods for setup, test execution, and teardown.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Any

from src.framework.test_result import TestResult, TestStatus

logger = logging.getLogger(__name__)


class BaseTestPlugin(ABC):
    """Abstract base class that defines the contract for test plugins.

    Subclasses must implement:
        - :pyattr:`name` — unique identifier for the plugin.
        - :pyattr:`description` — human-readable description.
        - :meth:`setup` — pre-test initialisation.
        - :meth:`run_tests` — execute test cases and return results.
        - :meth:`teardown` — post-test cleanup.

    The concrete :meth:`execute` method orchestrates the lifecycle with
    proper error handling so that individual plugins do not need to
    worry about exception safety.
    """

    # ------------------------------------------------------------------ #
    #  Abstract properties                                                #
    # ------------------------------------------------------------------ #

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the unique name identifier for this plugin."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Return a human-readable description of this plugin."""
        ...

    @property
    def supported_device_types(self) -> list[str]:
        """Return device types this plugin is relevant to.

        Override in subclasses to restrict discovery to specific device
        categories (e.g., ``['laptop', 'desktop']``).
        """
        return ["all"]

    @property
    def tags(self) -> list[str]:
        """Return tags for filtering during discovery.

        Override in subclasses to add tags like ``['driver', 'hardware']``.
        """
        return []

    # ------------------------------------------------------------------ #
    #  Abstract lifecycle methods                                        #
    # ------------------------------------------------------------------ #

    @abstractmethod
    def setup(self) -> None:
        """Prepare resources needed by the test cases.

        Called once before :meth:`run_tests`. Override to initialise
        connections, files, or state.
        """
        ...

    @abstractmethod
    def run_tests(self) -> list[TestResult]:
        """Execute all test cases and return results.

        Returns:
            List of :class:`TestResult` instances, one per test case.
        """
        ...

    @abstractmethod
    def teardown(self) -> None:
        """Clean up resources after tests complete.

        Called once after :meth:`run_tests`, even if tests raised exceptions.
        """
        ...

    # ------------------------------------------------------------------ #
    #  Concrete lifecycle orchestration                                   #
    # ------------------------------------------------------------------ #

    def execute(self) -> list[TestResult]:
        """Run the full plugin lifecycle: setup -> run_tests -> teardown.

        Wraps each phase with error handling so that:
        - A setup failure records an ERROR result and skips tests.
        - Exceptions during run_tests are caught and recorded.
        - Teardown always runs (even after earlier failures).

        Returns:
            List of :class:`TestResult` instances produced by the plugin.
        """
        results: list[TestResult] = []

        # ---- Setup --------------------------------------------------- #
        try:
            logger.info("Plugin '%s': running setup ...", self.name)
            self.setup()
        except Exception as exc:
            logger.error("Plugin '%s': setup failed: %s", self.name, exc)
            results.append(
                TestResult(
                    test_name=f"{self.name}.setup",
                    status=TestStatus.ERROR,
                    message=f"Setup failed: {exc}",
                )
            )
            # Attempt teardown even after setup failure.
            self._safe_teardown()
            return results

        # ---- Run tests ----------------------------------------------- #
        try:
            logger.info("Plugin '%s': running tests ...", self.name)
            results = self.run_tests()
        except Exception as exc:
            logger.error("Plugin '%s': run_tests failed: %s", self.name, exc)
            results.append(
                TestResult(
                    test_name=f"{self.name}.run_tests",
                    status=TestStatus.ERROR,
                    message=f"Test execution error: {exc}",
                )
            )

        # ---- Teardown ------------------------------------------------ #
        self._safe_teardown()

        return results

    def _safe_teardown(self) -> None:
        """Call teardown, logging any exceptions instead of propagating."""
        try:
            logger.info("Plugin '%s': running teardown ...", self.name)
            self.teardown()
        except Exception as exc:
            logger.error("Plugin '%s': teardown failed: %s", self.name, exc)

    # ------------------------------------------------------------------ #
    #  Utility helpers for subclass use                                   #
    # ------------------------------------------------------------------ #

    def _make_result(
        self,
        test_name: str,
        passed: bool,
        message: str = "",
        details: dict[str, Any] | None = None,
        duration_ms: float = 0.0,
    ) -> TestResult:
        """Convenience factory for creating a TestResult.

        Args:
            test_name: Short test name (will be prefixed with plugin name).
            passed: Whether the test passed.
            message: Human-readable outcome message.
            details: Optional extra metadata.
            duration_ms: Execution time in ms.

        Returns:
            Populated :class:`TestResult`.
        """
        return TestResult(
            test_name=f"{self.name}.{test_name}",
            status=TestStatus.PASS if passed else TestStatus.FAIL,
            message=message,
            details=details or {},
            duration_ms=duration_ms,
        )

    @staticmethod
    def _timed(func):
        """Decorator-style timer.  Returns (result, elapsed_ms) tuple."""
        start = time.perf_counter()
        result = func()
        elapsed = (time.perf_counter() - start) * 1000
        return result, round(elapsed, 2)
