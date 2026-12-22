"""Core test execution engine.

Orchestrates the full lifecycle: discover plugins -> filter by configuration ->
setup -> execute -> teardown -> collect results. Supports both sequential and
parallel execution via ``concurrent.futures.ThreadPoolExecutor``.
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError
from datetime import datetime
from typing import Any, Optional

from src.framework.config_manager import ConfigManager
from src.framework.device_detector import DeviceDetector
from src.framework.test_discovery import TestDiscovery
from src.framework.test_result import (
    TestReport,
    TestResult,
    TestStatus,
    TestSuiteResult,
)
from src.plugins.base_plugin import BaseTestPlugin

logger = logging.getLogger(__name__)


class TestRunner:
    """Execute test plugins and collect results.

    Usage::

        runner = TestRunner(config_manager=config_mgr)
        report = runner.run_all()
        report = runner.run_suite("quick")
        report = runner.run_plugin("driver_validation")
    """

    def __init__(
        self,
        config_manager: Optional[ConfigManager] = None,
        discovery: Optional[TestDiscovery] = None,
        detector: Optional[DeviceDetector] = None,
    ) -> None:
        self._config = config_manager or ConfigManager()
        self._discovery = discovery or TestDiscovery()
        self._detector = detector or DeviceDetector()
        self._plugins: list[BaseTestPlugin] = []
        self._report: Optional[TestReport] = None

    # ------------------------------------------------------------------ #
    #  Public execution methods                                           #
    # ------------------------------------------------------------------ #

    def run_all(self, config: Optional[dict[str, Any]] = None) -> TestReport:
        """Discover and run all available test plugins.

        Args:
            config: Optional configuration dict override.

        Returns:
            Completed :class:`TestReport`.
        """
        if config:
            self._config.load_dict(config)

        self._plugins = self._discovery.discover()
        return self._execute_plugins(self._plugins, suite_name="all")

    def run_suite(self, suite_name: str) -> TestReport:
        """Run a named test suite as defined in the configuration.

        Args:
            suite_name: Suite name from ``test_suites`` config section.

        Returns:
            Completed :class:`TestReport`.

        Raises:
            KeyError: If the suite is not defined in config.
        """
        plugin_names = self._config.get_suite_plugins(suite_name)
        all_plugins = self._discovery.discover()
        selected = TestDiscovery.filter_by_name(all_plugins, plugin_names)

        if not selected:
            logger.warning(
                "No plugins matched suite '%s'. Requested: %s",
                suite_name, plugin_names,
            )

        return self._execute_plugins(selected, suite_name=suite_name)

    def run_plugin(
        self,
        plugin_name: str,
        config: Optional[dict[str, Any]] = None,
    ) -> TestReport:
        """Run a single plugin by name.

        Args:
            plugin_name: Name property of the plugin to execute.
            config: Optional configuration dict override.

        Returns:
            Completed :class:`TestReport`.

        Raises:
            ValueError: If the named plugin cannot be found.
        """
        if config:
            self._config.load_dict(config)

        all_plugins = self._discovery.discover()
        plugin = TestDiscovery.get_plugin_by_name(all_plugins, plugin_name)
        if plugin is None:
            raise ValueError(f"Plugin '{plugin_name}' not found.")

        return self._execute_plugins([plugin], suite_name=plugin_name)

    @property
    def last_report(self) -> Optional[TestReport]:
        """Return the report from the most recent execution."""
        return self._report

    # ------------------------------------------------------------------ #
    #  Private execution logic                                            #
    # ------------------------------------------------------------------ #

    def _execute_plugins(
        self, plugins: list[BaseTestPlugin], suite_name: str
    ) -> TestReport:
        """Run a list of plugins and build a TestReport.

        Uses parallel execution if ``framework.parallel`` is ``True``.

        Args:
            plugins: Plugin instances to execute.
            suite_name: Logical name for the aggregated suite.

        Returns:
            Populated :class:`TestReport`.
        """
        report = TestReport(start_time=datetime.now())

        # Detect device info once per run.
        try:
            device_info = self._detector.detect_all()
            report.system_info = device_info.to_dict()
        except Exception as exc:
            logger.warning("Device detection failed: %s", exc)
            report.system_info = {"error": str(exc)}

        parallel = self._config.get("framework.parallel", False)
        max_workers = self._config.get("framework.max_workers", 4)
        timeout = self._config.get("framework.timeout_per_test", 30)

        if parallel and len(plugins) > 1:
            suite_results = self._run_parallel(
                plugins, max_workers=max_workers, timeout=timeout,
                device_info=report.system_info,
            )
        else:
            suite_results = self._run_sequential(
                plugins, timeout=timeout,
                device_info=report.system_info,
            )

        report.suite_results = suite_results
        report.end_time = datetime.now()
        self._report = report
        return report

    def _run_sequential(
        self,
        plugins: list[BaseTestPlugin],
        timeout: float,
        device_info: Optional[dict[str, Any]] = None,
    ) -> list[TestSuiteResult]:
        """Execute plugins one at a time.

        Args:
            plugins: Plugins to run.
            timeout: Per-test timeout in seconds.
            device_info: System info dict attached to each suite result.

        Returns:
            List of :class:`TestSuiteResult` objects.
        """
        suite_results: list[TestSuiteResult] = []
        for plugin in plugins:
            suite_result = self._run_single_plugin(plugin, timeout, device_info)
            suite_results.append(suite_result)
        return suite_results

    def _run_parallel(
        self,
        plugins: list[BaseTestPlugin],
        max_workers: int,
        timeout: float,
        device_info: Optional[dict[str, Any]] = None,
    ) -> list[TestSuiteResult]:
        """Execute plugins concurrently using a thread pool.

        Args:
            plugins: Plugins to run.
            max_workers: Maximum concurrent threads.
            timeout: Per-test timeout in seconds.
            device_info: System info dict attached to each suite result.

        Returns:
            List of :class:`TestSuiteResult` objects.
        """
        suite_results: list[TestSuiteResult] = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_plugin = {
                executor.submit(
                    self._run_single_plugin, plugin, timeout, device_info
                ): plugin
                for plugin in plugins
            }
            for future in as_completed(future_to_plugin):
                plugin = future_to_plugin[future]
                try:
                    suite_result = future.result(timeout=timeout * 10)
                    suite_results.append(suite_result)
                except TimeoutError:
                    suite_results.append(
                        TestSuiteResult(
                            suite_name=plugin.name,
                            results=[
                                TestResult(
                                    test_name=f"{plugin.name}.timeout",
                                    status=TestStatus.ERROR,
                                    message=f"Plugin '{plugin.name}' timed out.",
                                )
                            ],
                            device_info=device_info,
                        )
                    )
                except Exception as exc:
                    suite_results.append(
                        TestSuiteResult(
                            suite_name=plugin.name,
                            results=[
                                TestResult(
                                    test_name=f"{plugin.name}.error",
                                    status=TestStatus.ERROR,
                                    message=str(exc),
                                )
                            ],
                            device_info=device_info,
                        )
                    )
        return suite_results

    @staticmethod
    def _run_single_plugin(
        plugin: BaseTestPlugin,
        timeout: float,
        device_info: Optional[dict[str, Any]] = None,
    ) -> TestSuiteResult:
        """Execute a single plugin's full lifecycle.

        Calls ``execute()`` on the plugin (which wraps setup/run_tests/teardown)
        and captures timing data.

        Args:
            plugin: Plugin instance to execute.
            timeout: Timeout for the plugin in seconds (informational; actual
                     timeout enforcement is handled by the thread pool).
            device_info: System info dict.

        Returns:
            :class:`TestSuiteResult` for the plugin.
        """
        start = time.perf_counter()
        try:
            results = plugin.execute()
        except Exception as exc:
            logger.error("Plugin '%s' raised an exception: %s", plugin.name, exc)
            results = [
                TestResult(
                    test_name=f"{plugin.name}.unhandled_error",
                    status=TestStatus.ERROR,
                    message=str(exc),
                )
            ]
        elapsed_ms = (time.perf_counter() - start) * 1000

        return TestSuiteResult(
            suite_name=plugin.name,
            results=results,
            device_info=device_info,
            total_duration_ms=round(elapsed_ms, 2),
        )
