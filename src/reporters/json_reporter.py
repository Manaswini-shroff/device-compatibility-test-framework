"""JSON report generator.

Serialises the full :class:`TestReport` to a JSON file for programmatic
consumption by dashboards, analytics pipelines, or downstream tools.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from src.framework.test_result import TestReport


class JSONReporter:
    """Generate a JSON test report file.

    Usage::

        reporter = JSONReporter(output_dir="./reports")
        filepath = reporter.report(test_report)
    """

    def __init__(self, output_dir: str = "./reports") -> None:
        self._output_dir = Path(output_dir)

    def report(self, report: TestReport, filename: str | None = None) -> str:
        """Serialize the report to JSON and write to disk.

        Args:
            report: Completed :class:`TestReport`.
            filename: Optional output filename.

        Returns:
            Absolute path to the generated JSON file.
        """
        self._output_dir.mkdir(parents=True, exist_ok=True)

        if filename is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"report_{ts}.json"

        filepath = self._output_dir / filename
        data = report.to_dict()
        filepath.write_text(
            json.dumps(data, indent=2, default=str),
            encoding="utf-8",
        )
        return str(filepath.resolve())

    @staticmethod
    def generate_json_string(report: TestReport) -> str:
        """Return the report as a JSON string (useful for testing).

        Args:
            report: Completed :class:`TestReport`.

        Returns:
            Pretty-printed JSON string.
        """
        return json.dumps(report.to_dict(), indent=2, default=str)
