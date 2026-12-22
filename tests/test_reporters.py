"""Unit tests for all reporter modules."""

from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from src.framework.test_result import TestReport, TestResult, TestStatus, TestSuiteResult
from src.reporters.console_reporter import ConsoleReporter
from src.reporters.html_reporter import HTMLReporter
from src.reporters.json_reporter import JSONReporter
from src.reporters.junit_reporter import JUnitReporter


# --------------------------------------------------------------------------- #
#  Fixtures                                                                   #
# --------------------------------------------------------------------------- #

def _make_report() -> TestReport:
    """Build a sample TestReport for testing reporters."""
    now = datetime.now()
    results_a = [
        TestResult(
            test_name="driver_validation.test_installed",
            status=TestStatus.PASS,
            message="All drivers installed.",
            duration_ms=12.3,
            timestamp=now,
        ),
        TestResult(
            test_name="driver_validation.test_signed",
            status=TestStatus.FAIL,
            message="1 unsigned driver.",
            duration_ms=5.1,
            details={"unsigned": ["TestDriver"]},
            timestamp=now,
        ),
    ]
    results_b = [
        TestResult(
            test_name="network_adapter.test_connectivity",
            status=TestStatus.SKIP,
            message="No network config.",
            duration_ms=0.5,
            timestamp=now,
        ),
    ]
    suite_a = TestSuiteResult(
        suite_name="driver_validation",
        results=results_a,
        total_duration_ms=17.4,
        device_info={"os": "Windows"},
    )
    suite_b = TestSuiteResult(
        suite_name="network_adapter",
        results=results_b,
        total_duration_ms=0.5,
    )
    return TestReport(
        suite_results=[suite_a, suite_b],
        system_info={"os_name": "Windows", "os_version": "10.0.22621"},
        start_time=now,
        end_time=now + timedelta(seconds=1),
    )


# --------------------------------------------------------------------------- #
#  Console Reporter                                                           #
# --------------------------------------------------------------------------- #

class TestConsoleReporter:
    """Tests for the Rich console reporter."""

    def test_report_does_not_raise(self):
        """ConsoleReporter.report() should run without errors."""
        from rich.console import Console
        from io import StringIO

        buffer = StringIO()
        console = Console(file=buffer, force_terminal=True)
        reporter = ConsoleReporter(console=console)
        report = _make_report()

        reporter.report(report)  # Should not raise.

        output = buffer.getvalue()
        assert "driver_validation" in output
        assert "PASS" in output or "FAIL" in output


# --------------------------------------------------------------------------- #
#  HTML Reporter                                                              #
# --------------------------------------------------------------------------- #

class TestHTMLReporter:
    """Tests for the HTML report generator."""

    def test_generates_html_file(self, tmp_path: Path):
        """HTMLReporter should write a valid HTML file."""
        reporter = HTMLReporter(output_dir=str(tmp_path))
        report = _make_report()
        filepath = reporter.report(report, filename="test_report.html")

        assert os.path.exists(filepath)
        content = Path(filepath).read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in content
        assert "driver_validation" in content
        assert "PASS" in content
        assert "FAIL" in content

    def test_html_contains_system_info(self, tmp_path: Path):
        """HTML report should include system info section."""
        reporter = HTMLReporter(output_dir=str(tmp_path))
        report = _make_report()
        filepath = reporter.report(report, filename="sys_info.html")
        content = Path(filepath).read_text(encoding="utf-8")
        assert "os_name" in content or "Windows" in content


# --------------------------------------------------------------------------- #
#  JUnit XML Reporter                                                         #
# --------------------------------------------------------------------------- #

class TestJUnitReporter:
    """Tests for the JUnit XML report generator."""

    def test_generates_valid_xml(self, tmp_path: Path):
        """JUnitReporter should produce parseable XML."""
        reporter = JUnitReporter(output_dir=str(tmp_path))
        report = _make_report()
        filepath = reporter.report(report, filename="junit.xml")

        assert os.path.exists(filepath)
        tree = ET.parse(filepath)
        root = tree.getroot()
        assert root.tag == "testsuites"

    def test_xml_structure(self):
        """JUnit XML should contain testsuite/testcase elements."""
        reporter = JUnitReporter()
        report = _make_report()
        xml_str = reporter.generate_xml_string(report)

        root = ET.fromstring(xml_str)
        suites = root.findall("testsuite")
        assert len(suites) == 2

        # First suite has 2 test cases.
        cases = suites[0].findall("testcase")
        assert len(cases) == 2

        # Second test has a <failure> element.
        failure = cases[1].find("failure")
        assert failure is not None
        assert "unsigned" in failure.get("message", "").lower()

    def test_xml_skipped_element(self):
        """Skipped tests should produce <skipped/> element."""
        reporter = JUnitReporter()
        report = _make_report()
        xml_str = reporter.generate_xml_string(report)

        root = ET.fromstring(xml_str)
        # Find network_adapter suite.
        net_suite = [s for s in root.findall("testsuite") if s.get("name") == "network_adapter"]
        assert len(net_suite) == 1
        skip_el = net_suite[0].find(".//skipped")
        assert skip_el is not None


# --------------------------------------------------------------------------- #
#  JSON Reporter                                                              #
# --------------------------------------------------------------------------- #

class TestJSONReporter:
    """Tests for the JSON report generator."""

    def test_generates_json_file(self, tmp_path: Path):
        """JSONReporter should write valid JSON to disk."""
        reporter = JSONReporter(output_dir=str(tmp_path))
        report = _make_report()
        filepath = reporter.report(report, filename="report.json")

        assert os.path.exists(filepath)
        with open(filepath, "r", encoding="utf-8") as fh:
            data = json.load(fh)

        assert data["total_tests"] == 3
        assert data["total_passed"] == 1
        assert data["total_failed"] == 1
        assert data["total_skipped"] == 1

    def test_json_string(self):
        """generate_json_string() should return parseable JSON."""
        report = _make_report()
        json_str = JSONReporter.generate_json_string(report)
        data = json.loads(json_str)
        assert "suite_results" in data
        assert len(data["suite_results"]) == 2

    def test_json_contains_system_info(self):
        """JSON output should include system_info dict."""
        report = _make_report()
        json_str = JSONReporter.generate_json_string(report)
        data = json.loads(json_str)
        assert data["system_info"]["os_name"] == "Windows"
