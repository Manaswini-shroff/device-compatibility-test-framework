"""JUnit XML report generator.

Produces JUnit XML output compatible with CI systems such as Jenkins,
GitHub Actions, and Azure DevOps.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from src.framework.test_result import TestReport, TestStatus, TestSuiteResult


class JUnitReporter:
    """Generate a JUnit XML report file.

    Usage::

        reporter = JUnitReporter(output_dir="./reports")
        filepath = reporter.report(test_report)
    """

    def __init__(self, output_dir: str = "./reports") -> None:
        self._output_dir = Path(output_dir)

    def report(self, report: TestReport, filename: str | None = None) -> str:
        """Generate JUnit XML and write to disk.

        Args:
            report: Completed :class:`TestReport`.
            filename: Optional output filename.

        Returns:
            Absolute path to the generated XML file.
        """
        self._output_dir.mkdir(parents=True, exist_ok=True)

        if filename is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"junit_{ts}.xml"

        filepath = self._output_dir / filename
        root = self._build_xml(report)
        tree = ET.ElementTree(root)
        ET.indent(tree, space="  ")
        tree.write(str(filepath), encoding="unicode", xml_declaration=True)
        return str(filepath.resolve())

    def generate_xml_string(self, report: TestReport) -> str:
        """Return JUnit XML as a string (useful for testing).

        Args:
            report: Completed :class:`TestReport`.

        Returns:
            XML string.
        """
        root = self._build_xml(report)
        ET.indent(root, space="  ")
        return ET.tostring(root, encoding="unicode", xml_declaration=True)

    # ------------------------------------------------------------------ #
    #  XML construction                                                  #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _build_xml(report: TestReport) -> ET.Element:
        """Build the XML element tree from a TestReport.

        Structure::

            <testsuites>
              <testsuite name="..." tests="..." failures="..." ...>
                <testcase name="..." classname="..." time="...">
                  [<failure .../>]
                  [<skipped/>]
                  [<error .../>]
                </testcase>
                ...
              </testsuite>
              ...
            </testsuites>
        """
        testsuites_el = ET.Element("testsuites")
        testsuites_el.set("tests", str(report.total_tests))
        testsuites_el.set("failures", str(report.total_failed))
        testsuites_el.set(
            "time",
            f"{report.total_duration_ms / 1000:.3f}",
        )

        for suite in report.suite_results:
            suite_el = JUnitReporter._build_suite_element(suite)
            testsuites_el.append(suite_el)

        return testsuites_el

    @staticmethod
    def _build_suite_element(suite: TestSuiteResult) -> ET.Element:
        """Build a <testsuite> element."""
        suite_el = ET.SubElement(ET.Element("_placeholder"), "testsuite")
        suite_el = ET.Element("testsuite")
        suite_el.set("name", suite.suite_name)
        suite_el.set("tests", str(suite.total))
        suite_el.set("failures", str(suite.failed))
        suite_el.set("errors", str(suite.errors))
        suite_el.set("skipped", str(suite.skipped))
        suite_el.set(
            "time", f"{suite.total_duration_ms / 1000:.3f}"
        )

        for result in suite.results:
            tc_el = ET.SubElement(suite_el, "testcase")
            tc_el.set("name", result.test_name)
            tc_el.set("classname", suite.suite_name)
            tc_el.set("time", f"{result.duration_ms / 1000:.3f}")

            if result.status == TestStatus.FAIL:
                fail_el = ET.SubElement(tc_el, "failure")
                fail_el.set("message", result.message)
                fail_el.text = str(result.details) if result.details else ""

            elif result.status == TestStatus.ERROR:
                err_el = ET.SubElement(tc_el, "error")
                err_el.set("message", result.message)
                err_el.text = str(result.details) if result.details else ""

            elif result.status == TestStatus.SKIP:
                skip_el = ET.SubElement(tc_el, "skipped")
                skip_el.set("message", result.message)

        return suite_el
