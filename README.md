# Device Compatibility Test Framework

An automated framework for validating hardware, driver, and OS compatibility across different device configurations on Windows systems. Designed for Systems Software Engineering teams working with OEM partners to ensure device reliability and compatibility.

---

## Architecture Overview

```
+-------------------+     +-------------------+     +-------------------+
|     CLI / API     | --> |   Config Manager  | --> |   Test Runner     |
+-------------------+     +-------------------+     +-------------------+
                                                           |
                          +--------------------------------+----------------+
                          |                                |                |
                   +------v------+                 +-------v-----+  +------v------+
                   | Test        |                 | Plugin      |  | Reporter    |
                   | Discovery   |                 | System      |  | System      |
                   +------+------+                 +-------+-----+  +------+------+
                          |                                |                |
                   +------v------+              +----------v----------+    |
                   | Device      |              | Plugins:            |    |
                   | Detector    |              |  - Driver Validation|    |
                   +-------------+              |  - USB Compat.     |    |
                                                |  - Display Test    |    |
                                                |  - Network Adapter |    |
                                                |  - Storage Device  |    |
                                                +---------------------+    |
                                                                           |
                                                +----------v----------+    |
                                                | Reporters:          | <--+
                                                |  - Console (Rich)   |
                                                |  - HTML Report      |
                                                |  - JUnit XML (CI)   |
                                                |  - JSON             |
                                                +---------------------+
```

## Features

- **Plugin Architecture** — Extend the framework with custom test plugins for any device type
- **Parallel Execution** — Run tests concurrently using `ThreadPoolExecutor` for faster feedback
- **Multi-Format Reports** — Console (Rich), HTML, JUnit XML (CI-ready), and JSON output
- **Device Matrix Support** — Define compatibility matrices to test across configurations
- **Auto-Discovery** — Automatically detect connected hardware, drivers, and OS details
- **Timeout Handling** — Per-test timeout support prevents hung tests from blocking pipelines
- **CI/CD Ready** — JUnit XML output integrates directly with GitHub Actions, Jenkins, Azure DevOps

## Quick Start

### Installation

```bash
# Clone the repository
git clone https://github.com/your-org/device-compatibility-test-framework.git
cd device-compatibility-test-framework

# Create a virtual environment
python -m venv venv
venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt

# Install in development mode
pip install -e .
```

### Run All Tests

```bash
# Run the full test suite with default configuration
device-compat-test run --suite full

# Run a quick validation
device-compat-test run --suite quick

# Run a specific plugin
device-compat-test run --plugin driver_validation
```

### Detect Devices

```bash
# Display detected hardware and driver information
device-compat-test detect
```

### Generate Reports

```bash
# Run tests and generate HTML + JSON reports
device-compat-test run --suite full --report html json --output ./reports
```

## Configuration

The framework uses YAML configuration files. See `configs/default_config.yaml` for the full schema.

```yaml
framework:
  parallel: true
  max_workers: 4
  timeout_per_test: 30
  log_level: INFO

test_suites:
  full:
    plugins: [driver_validation, usb_compatibility, display_test, network_adapter, storage_device]
  quick:
    plugins: [driver_validation, network_adapter]

reports:
  formats: [console, html, json]
  output_dir: ./reports
```

Custom configurations can be passed via CLI:

```bash
device-compat-test run --config my_config.yaml --suite full
```

## Writing Custom Plugins

Create a new plugin by extending `BaseTestPlugin`:

```python
from src.plugins.base_plugin import BaseTestPlugin
from src.framework.test_result import TestResult, TestStatus

class MyCustomPlugin(BaseTestPlugin):
    @property
    def name(self) -> str:
        return "my_custom_plugin"

    @property
    def description(self) -> str:
        return "Tests custom hardware functionality"

    @property
    def supported_device_types(self) -> list[str]:
        return ["custom_device"]

    @property
    def tags(self) -> list[str]:
        return ["custom", "hardware"]

    def setup(self) -> None:
        # Initialize resources
        pass

    def run_tests(self) -> list[TestResult]:
        results = []
        # Add your test logic here
        results.append(TestResult(
            test_name="test_custom_check",
            status=TestStatus.PASS,
            message="Custom check passed"
        ))
        return results

    def teardown(self) -> None:
        # Clean up resources
        pass
```

Place the file in `src/plugins/` and it will be auto-discovered.

For detailed plugin development guidance, see [docs/plugin_development.md](docs/plugin_development.md).

## Project Structure

```
device-compatibility-test-framework/
├── src/
│   ├── framework/        # Core test execution engine
│   ├── plugins/          # Built-in test plugins
│   ├── reporters/        # Report generators
│   └── cli.py            # CLI entry point
├── configs/              # YAML configuration files
├── tests/                # Unit tests (pytest)
├── docs/                 # Documentation
└── .github/workflows/    # CI/CD pipelines
```

## Running Unit Tests

```bash
# Run all unit tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=src --cov-report=html

# Run specific test module
pytest tests/test_test_runner.py -v
```

## Linting

```bash
flake8 src/ tests/ --max-line-length=120
```

## Requirements

- **Python**: 3.9+
- **OS**: Windows 10/11 (primary target); core framework runs cross-platform
- **Dependencies**: psutil, PyYAML, rich, pytest

## Keywords

Reliability, compatibility testing, hardware validation, driver verification, code quality, OEM partner collaboration, Windows platform engineering, device fundamentals, automated test infrastructure.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
