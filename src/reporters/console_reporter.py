"""Console reporter using the Rich library for real-time coloured output.

Displays individual test results as they are processed and a summary table
at the end of the run.
"""

from __future__ import annotations

from typing import Optional

from rich.console import Console
from rich.table import Table
from rich.text import Text

from src.framework.test_result import TestReport, TestStatus, TestSuiteResult


# Map statuses to Rich colour names.
_STATUS_COLOURS = {
    TestStatus.PASS: "green",
    TestStatus.FAIL: "red",
    TestStatus.SKIP: "yellow",
    TestStatus.ERROR: "bold red",
}


class ConsoleReporter:
    """Render test results to the terminal with Rich formatting.

    Usage::

        reporter = ConsoleReporter()
        reporter.report(test_report)
    """

    def __init__(self, console: Optional[Console] = None) -> None:
        self._console = console or Console()

    # ------------------------------------------------------------------ #
    #  Public API                                                        #
    # ------------------------------------------------------------------ #

    def report(self, report: TestReport) -> None:
        """Print the full test report to the console.

        Args:
            report: Completed :class:`TestReport` to render.
        """
        self._console.rule("[bold blue]Device Compatibility Test Report")
        self._print_system_info(report)

        for suite in report.suite_results:
            self._print_suite(suite)

        self._print_summary(report)
        self._console.rule("[bold blue]End of Report")

    # ------------------------------------------------------------------ #
    #  Private rendering helpers                                         #
    # ------------------------------------------------------------------ #

    def _print_system_info(self, report: TestReport) -> None:
        """Print system information if available."""
        if not report.system_info:
            return
        self._console.print()
        self._console.print("[bold]System Information:[/bold]")
        info = report.system_info
        for key in ("os_name", "os_version", "os_edition", "cpu_model",
                     "cpu_cores", "cpu_architecture", "ram_total_gb"):
            value = info.get(key)
            if value:
                label = key.replace("_", " ").title()
                self._console.print(f"  {label}: {value}")
        self._console.print()

    def _print_suite(self, suite: TestSuiteResult) -> None:
        """Print results for a single suite."""
        self._console.print(
            f"\n[bold cyan]Suite: {suite.suite_name}[/bold cyan] "
            f"({suite.total_duration_ms:.0f} ms)"
        )

        table = Table(show_header=True, header_style="bold")
        table.add_column("Test", style="dim", min_width=40)
        table.add_column("Status", justify="center", min_width=8)
        table.add_column("Duration (ms)", justify="right", min_width=14)
        table.add_column("Message", min_width=30)

        for result in suite.results:
            status_text = Text(result.status.value)
            status_text.stylize(_STATUS_COLOURS.get(result.status, "white"))
            table.add_row(
                result.test_name,
                status_text,
                f"{result.duration_ms:.1f}",
                result.message,
            )

        self._console.print(table)

    def _print_summary(self, report: TestReport) -> None:
        """Print the aggregate summary table."""
        self._console.print()
        self._console.rule("[bold]Summary")

        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Metric", min_width=20)
        table.add_column("Value", justify="right", min_width=10)

        total = report.total_tests
        passed = report.total_passed
        failed = report.total_failed
        skipped = report.total_skipped
        pass_rate = (passed / total * 100) if total > 0 else 0.0

        overall_colour = "green" if report.overall_status == TestStatus.PASS else "red"
        overall_text = Text(report.overall_status.value)
        overall_text.stylize(overall_colour)

        table.add_row("Total Tests", str(total))
        table.add_row("Passed", f"[green]{passed}[/green]")
        table.add_row("Failed", f"[red]{failed}[/red]")
        table.add_row("Skipped", f"[yellow]{skipped}[/yellow]")
        table.add_row("Pass Rate", f"{pass_rate:.1f}%")
        table.add_row("Duration", f"{report.total_duration_ms:.0f} ms")
        table.add_row("Overall Status", overall_text)

        self._console.print(table)
        self._console.print()
