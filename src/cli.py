"""Command-line interface for the Device Compatibility Test Framework.

Provides subcommands for running tests, detecting devices, and generating
reports from the terminal.

Usage::

    device-compat-test run --suite full
    device-compat-test run --plugin driver_validation
    device-compat-test detect
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from src.framework.config_manager import ConfigManager
from src.framework.device_detector import DeviceDetector
from src.framework.test_runner import TestRunner
from src.reporters.console_reporter import ConsoleReporter
from src.reporters.html_reporter import HTMLReporter
from src.reporters.json_reporter import JSONReporter
from src.reporters.junit_reporter import JUnitReporter


def main(argv: list[str] | None = None) -> int:
    """Entry point for the CLI.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Exit code (0 on success, 1 on failure).
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    # Configure logging.
    log_level = getattr(logging, args.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if args.command == "run":
        return _handle_run(args)
    elif args.command == "detect":
        return _handle_detect(args)
    else:
        parser.print_help()
        return 0


# --------------------------------------------------------------------------- #
#  Sub-command handlers                                                       #
# --------------------------------------------------------------------------- #

def _handle_run(args: argparse.Namespace) -> int:
    """Handle the ``run`` subcommand."""
    config_manager = ConfigManager()
    if args.config:
        config_manager.load(args.config)

    runner = TestRunner(config_manager=config_manager)

    if args.plugin:
        report = runner.run_plugin(args.plugin)
    elif args.suite:
        report = runner.run_suite(args.suite)
    else:
        report = runner.run_all()

    # Generate reports.
    output_dir = args.output or config_manager.get("reports.output_dir", "./reports")
    report_formats = args.report or config_manager.get("reports.formats", ["console"])

    for fmt in report_formats:
        fmt_lower = fmt.lower()
        if fmt_lower == "console":
            ConsoleReporter().report(report)
        elif fmt_lower == "html":
            path = HTMLReporter(output_dir=output_dir).report(report)
            print(f"HTML report: {path}")
        elif fmt_lower == "json":
            path = JSONReporter(output_dir=output_dir).report(report)
            print(f"JSON report: {path}")
        elif fmt_lower == "junit":
            path = JUnitReporter(output_dir=output_dir).report(report)
            print(f"JUnit XML report: {path}")
        else:
            logging.warning("Unknown report format: %s", fmt)

    # Return non-zero if any test failed.
    from src.framework.test_result import TestStatus
    return 0 if report.overall_status == TestStatus.PASS else 1


def _handle_detect(args: argparse.Namespace) -> int:
    """Handle the ``detect`` subcommand."""
    detector = DeviceDetector()
    info = detector.detect_all()

    print("\n=== Device Detection Results ===\n")
    for key, value in info.to_dict().items():
        if isinstance(value, list):
            print(f"  {key}: ({len(value)} items)")
            for item in value[:10]:
                print(f"    - {item}")
            if len(value) > 10:
                print(f"    ... and {len(value) - 10} more")
        else:
            print(f"  {key}: {value}")
    print()
    return 0


# --------------------------------------------------------------------------- #
#  Argument parser                                                            #
# --------------------------------------------------------------------------- #

def _build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="device-compat-test",
        description="Device Compatibility Test Framework — automated HW/driver/OS validation.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Set logging verbosity (default: INFO).",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # -- run -------------------------------------------------------------- #
    run_parser = subparsers.add_parser("run", help="Run compatibility tests")
    run_group = run_parser.add_mutually_exclusive_group()
    run_group.add_argument(
        "--suite", type=str, help="Named test suite to execute (e.g. 'full', 'quick')."
    )
    run_group.add_argument(
        "--plugin", type=str, help="Run a single plugin by name."
    )
    run_parser.add_argument(
        "--config", type=str, default=None, help="Path to YAML config file."
    )
    run_parser.add_argument(
        "--report", nargs="+", default=None,
        help="Report formats to generate (console, html, json, junit)."
    )
    run_parser.add_argument(
        "--output", type=str, default=None, help="Output directory for reports."
    )

    # -- detect ----------------------------------------------------------- #
    subparsers.add_parser("detect", help="Detect and display system device info")

    return parser


if __name__ == "__main__":
    sys.exit(main())
