"""Core framework modules for test execution, discovery, and device detection."""

from .test_result import TestResult, TestStatus, TestSuiteResult, TestReport
from .test_runner import TestRunner
from .test_discovery import TestDiscovery
from .device_detector import DeviceDetector, DeviceInfo
from .config_manager import ConfigManager

__all__ = [
    "TestResult",
    "TestStatus",
    "TestSuiteResult",
    "TestReport",
    "TestRunner",
    "TestDiscovery",
    "DeviceDetector",
    "DeviceInfo",
    "ConfigManager",
]
