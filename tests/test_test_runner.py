"""Unit tests for the TestRunner execution engine."""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest

from src.framework.config_manager import ConfigManager
from src.framework.test_discovery import TestDiscovery
from src.framework.test_result import TestReport, TestResult, TestStatus, TestSuiteResult
from src.framework.test_runner import TestRunner
from src.plugins.base_plugin import BaseTestPlugin


# --------------------------------------------------------------------------- #
#  Helpers / Stubs                                                            #
# --------------------------------------------------------------------------- #

class _StubPlugin(BaseTestPlugin):
    """Minimal concrete plugin for testing the runner."""

    def __init__(self, plugin_name: str = "stub", results: list[TestResult] | None = None):
        self._plugin_name = plugin_name
        self._results = results or [
            TestResult(
                test_name=f"{plugin_name}.test_ok",
                status=TestStatus.PASS,
                message="ok",
                duration_ms=1.0,
            )
        ]

    @property
    def name(self) -> str:
        return self._plugin_name

    @property
    def description(self) -> str:
        return "Stub plugin"

    @property
    def tags(self) -> list[str]:
        return ["stub"]

    def setup(self) -> None:
        pass

    def run_tests(self) -> list[TestResult]:
        return self._results

    def teardown(self) -> None:
        pass


class _SlowPlugin(BaseTestPlugin):
    """Plugin that sleeps for a given duration."""

    def __init__(self, sleep_seconds: float = 0.5):
        self._sleep = sleep_seconds

    @property
    def name(self) -> str:
        return "slow_plugin"

    @property
    def description(self) -> str:
        return "Slow plugin for timeout tests"

    def setup(self) -> None:
        pass

    def run_tests(self) -> list[TestResult]:
        time.sleep(self._sleep)
        return [
            TestResult(
                test_name="slow_plugin.test_delayed",
                status=TestStatus.PASS,
                message="Finished after delay",
            )
        ]

    def teardown(self) -> None:
        pass


class _FailingPlugin(BaseTestPlugin):
    """Plugin whose run_tests raises an exception."""

    @property
    def name(self) -> str:
        return "failing_plugin"

    @property
    def description(self) -> str:
        return "Fails during execution"

    def setup(self) -> None:
        pass

    def run_tests(self) -> list[TestResult]:
        raise RuntimeError("Intentional failure")

    def teardown(self) -> None:
        pass


# --------------------------------------------------------------------------- #
#  Tests                                                                      #
# --------------------------------------------------------------------------- #

class TestTestRunnerSequential:
    """Tests for sequential execution mode."""

    @patch.object(TestDiscovery, "discover")
    @patch("src.framework.test_runner.DeviceDetector")
    def test_run_all_sequential(self, mock_detector_cls, mock_discover):
        """run_all() should execute discovered plugins and return a report."""
        mock_detector = MagicMock()
        mock_detector.detect_all.return_value = MagicMock(to_dict=lambda: {"os": "test"})
        mock_detector_cls.return_value = mock_detector

        plugin_a = _StubPlugin("plugin_a")
        plugin_b = _StubPlugin("plugin_b")
        mock_discover.return_value = [plugin_a, plugin_b]

        config = ConfigManager()
        config.load_dict({"framework": {"parallel": False}})
        runner = TestRunner(config_manager=config)

        report = runner.run_all()

        assert isinstance(report, TestReport)
        assert len(report.suite_results) == 2
        assert report.total_tests == 2
        assert report.total_passed == 2
        assert report.overall_status == TestStatus.PASS

    @patch.object(TestDiscovery, "discover")
    @patch("src.framework.test_runner.DeviceDetector")
    def test_run_plugin_by_name(self, mock_detector_cls, mock_discover):
        """run_plugin() should run only the named plugin."""
        mock_detector = MagicMock()
        mock_detector.detect_all.return_value = MagicMock(to_dict=lambda: {})
        mock_detector_cls.return_value = mock_detector

        target = _StubPlugin("target_plugin")
        mock_discover.return_value = [_StubPlugin("other"), target]

        config = ConfigManager()
        config.load_dict({"framework": {"parallel": False}})
        runner = TestRunner(config_manager=config)

        report = runner.run_plugin("target_plugin")

        assert len(report.suite_results) == 1
        assert report.suite_results[0].suite_name == "target_plugin"

    @patch.object(TestDiscovery, "discover")
    @patch("src.framework.test_runner.DeviceDetector")
    def test_run_plugin_not_found(self, mock_detector_cls, mock_discover):
        """run_plugin() should raise ValueError for unknown plugin."""
        mock_detector = MagicMock()
        mock_detector.detect_all.return_value = MagicMock(to_dict=lambda: {})
        mock_detector_cls.return_value = mock_detector

        mock_discover.return_value = []

        config = ConfigManager()
        runner = TestRunner(config_manager=config)

        with pytest.raises(ValueError, match="not found"):
            runner.run_plugin("nonexistent")


class TestTestRunnerParallel:
    """Tests for parallel execution mode."""

    @patch.object(TestDiscovery, "discover")
    @patch("src.framework.test_runner.DeviceDetector")
    def test_run_all_parallel(self, mock_detector_cls, mock_discover):
        """Parallel run_all() should produce same aggregate results."""
        mock_detector = MagicMock()
        mock_detector.detect_all.return_value = MagicMock(to_dict=lambda: {})
        mock_detector_cls.return_value = mock_detector

        plugins = [_StubPlugin(f"p{i}") for i in range(5)]
        mock_discover.return_value = plugins

        config = ConfigManager()
        config.load_dict({"framework": {"parallel": True, "max_workers": 3}})
        runner = TestRunner(config_manager=config)

        report = runner.run_all()

        assert report.total_tests == 5
        assert report.total_passed == 5

    @patch.object(TestDiscovery, "discover")
    @patch("src.framework.test_runner.DeviceDetector")
    def test_failing_plugin_captured(self, mock_detector_cls, mock_discover):
        """A plugin that raises should produce an ERROR result, not crash."""
        mock_detector = MagicMock()
        mock_detector.detect_all.return_value = MagicMock(to_dict=lambda: {})
        mock_detector_cls.return_value = mock_detector

        mock_discover.return_value = [_FailingPlugin()]

        config = ConfigManager()
        config.load_dict({"framework": {"parallel": False}})
        runner = TestRunner(config_manager=config)

        report = runner.run_all()

        assert report.total_tests >= 1
        error_results = [
            r for s in report.suite_results for r in s.results
            if r.status == TestStatus.ERROR
        ]
        assert len(error_results) >= 1


class TestTestRunnerTimeout:
    """Tests for timeout behaviour."""

    @patch.object(TestDiscovery, "discover")
    @patch("src.framework.test_runner.DeviceDetector")
    def test_slow_plugin_completes(self, mock_detector_cls, mock_discover):
        """A slow plugin should still complete when timeout is generous."""
        mock_detector = MagicMock()
        mock_detector.detect_all.return_value = MagicMock(to_dict=lambda: {})
        mock_detector_cls.return_value = mock_detector

        mock_discover.return_value = [_SlowPlugin(sleep_seconds=0.1)]

        config = ConfigManager()
        config.load_dict({"framework": {"parallel": False, "timeout_per_test": 10}})
        runner = TestRunner(config_manager=config)

        report = runner.run_all()

        assert report.total_passed >= 1
