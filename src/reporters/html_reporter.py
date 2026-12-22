"""HTML report generator.

Produces a self-contained HTML file with embedded CSS, a summary section with
a CSS-only pie chart, detailed results table, and device information.
"""

from __future__ import annotations

import html
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.framework.test_result import TestReport, TestStatus


class HTMLReporter:
    """Generate a standalone HTML test report.

    Usage::

        reporter = HTMLReporter(output_dir="./reports")
        filepath = reporter.report(test_report)
    """

    def __init__(self, output_dir: str = "./reports") -> None:
        self._output_dir = Path(output_dir)

    def report(self, report: TestReport, filename: str | None = None) -> str:
        """Generate the HTML report and write it to disk.

        Args:
            report: Completed :class:`TestReport`.
            filename: Optional output filename. Defaults to a timestamped name.

        Returns:
            Absolute path to the generated HTML file.
        """
        self._output_dir.mkdir(parents=True, exist_ok=True)

        if filename is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"report_{ts}.html"

        filepath = self._output_dir / filename
        html_content = self._render(report)
        filepath.write_text(html_content, encoding="utf-8")
        return str(filepath.resolve())

    # ------------------------------------------------------------------ #
    #  Rendering                                                         #
    # ------------------------------------------------------------------ #

    def _render(self, report: TestReport) -> str:
        total = report.total_tests or 1  # avoid division by zero
        passed = report.total_passed
        failed = report.total_failed
        skipped = report.total_skipped

        pass_pct = round(passed / total * 100, 1) if total else 0
        fail_pct = round(failed / total * 100, 1) if total else 0
        skip_pct = round(skipped / total * 100, 1) if total else 0

        # Conic-gradient angles for CSS pie chart.
        pass_deg = round(pass_pct * 3.6)
        fail_deg = round(fail_pct * 3.6)

        status_class = "pass" if report.overall_status == TestStatus.PASS else "fail"

        # Build detailed rows.
        rows_html = ""
        for suite in report.suite_results:
            for r in suite.results:
                detail_str = html.escape(str(r.details)) if r.details else ""
                rows_html += (
                    f"<tr class='{r.status.value.lower()}'>"
                    f"<td>{html.escape(suite.suite_name)}</td>"
                    f"<td>{html.escape(r.test_name)}</td>"
                    f"<td class='status'>{r.status.value}</td>"
                    f"<td>{r.duration_ms:.1f}</td>"
                    f"<td>{html.escape(r.message)}</td>"
                    f"<td><details><summary>details</summary>"
                    f"<pre>{detail_str}</pre></details></td>"
                    f"</tr>\n"
                )

        # System info section.
        sys_info_html = ""
        if report.system_info:
            for key, value in report.system_info.items():
                if isinstance(value, (list, dict)):
                    continue
                sys_info_html += (
                    f"<tr><td>{html.escape(str(key))}</td>"
                    f"<td>{html.escape(str(value))}</td></tr>\n"
                )

        return _HTML_TEMPLATE.format(
            title="Device Compatibility Test Report",
            overall_status=report.overall_status.value,
            status_class=status_class,
            total=report.total_tests,
            passed=passed,
            failed=failed,
            skipped=skipped,
            pass_pct=pass_pct,
            fail_pct=fail_pct,
            skip_pct=skip_pct,
            pass_deg=pass_deg,
            fail_deg=fail_deg,
            duration=f"{report.total_duration_ms:.0f}",
            start_time=(
                report.start_time.strftime("%Y-%m-%d %H:%M:%S")
                if report.start_time else "N/A"
            ),
            end_time=(
                report.end_time.strftime("%Y-%m-%d %H:%M:%S")
                if report.end_time else "N/A"
            ),
            rows=rows_html,
            system_info_rows=sys_info_html,
        )


# -- Self-contained HTML template ------------------------------------------ #

_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  :root {{
    --pass: #27ae60;
    --fail: #e74c3c;
    --skip: #f39c12;
    --bg: #f5f6fa;
    --card: #ffffff;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: var(--bg); color: #2d3436; padding: 24px; }}
  h1 {{ text-align: center; margin-bottom: 8px; }}
  .meta {{ text-align: center; color: #636e72; margin-bottom: 24px; }}
  .cards {{ display: flex; gap: 16px; flex-wrap: wrap; justify-content: center; margin-bottom: 32px; }}
  .card {{ background: var(--card); border-radius: 8px; padding: 20px 28px; box-shadow: 0 2px 8px rgba(0,0,0,0.07); min-width: 140px; text-align: center; }}
  .card .label {{ font-size: 0.85em; color: #636e72; margin-bottom: 4px; }}
  .card .value {{ font-size: 1.8em; font-weight: 700; }}
  .card.pass .value {{ color: var(--pass); }}
  .card.fail .value {{ color: var(--fail); }}
  .card.skip .value {{ color: var(--skip); }}
  .pie {{ width: 120px; height: 120px; border-radius: 50%; margin: 0 auto 24px;
    background: conic-gradient(var(--pass) 0deg {pass_deg}deg, var(--fail) {pass_deg}deg {fail_deg}deg, var(--skip) {fail_deg}deg 360deg);
  }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 32px; background: var(--card); border-radius: 8px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.07); }}
  th {{ background: #dfe6e9; padding: 10px 12px; text-align: left; font-size: 0.9em; }}
  td {{ padding: 8px 12px; border-bottom: 1px solid #eee; font-size: 0.88em; }}
  tr.pass td.status {{ color: var(--pass); font-weight: 700; }}
  tr.fail td.status {{ color: var(--fail); font-weight: 700; }}
  tr.skip td.status {{ color: var(--skip); font-weight: 700; }}
  tr.error td.status {{ color: var(--fail); font-weight: 700; }}
  details summary {{ cursor: pointer; color: #0984e3; }}
  pre {{ white-space: pre-wrap; word-break: break-all; font-size: 0.82em; margin-top: 4px; }}
  .section-title {{ margin: 24px 0 12px; font-size: 1.1em; }}
</style>
</head>
<body>
<h1>{title}</h1>
<p class="meta">Run: {start_time} &mdash; {end_time} | Duration: {duration} ms</p>

<div class="pie"></div>

<div class="cards">
  <div class="card {status_class}"><div class="label">Overall</div><div class="value">{overall_status}</div></div>
  <div class="card"><div class="label">Total</div><div class="value">{total}</div></div>
  <div class="card pass"><div class="label">Passed</div><div class="value">{passed}</div></div>
  <div class="card fail"><div class="label">Failed</div><div class="value">{failed}</div></div>
  <div class="card skip"><div class="label">Skipped</div><div class="value">{skipped}</div></div>
</div>

<h2 class="section-title">Detailed Results</h2>
<table>
<thead><tr><th>Suite</th><th>Test</th><th>Status</th><th>Duration (ms)</th><th>Message</th><th>Details</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>

<h2 class="section-title">System Information</h2>
<table>
<thead><tr><th>Property</th><th>Value</th></tr></thead>
<tbody>
{system_info_rows}
</tbody>
</table>

</body>
</html>
"""
