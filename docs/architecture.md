# Architecture

## Overview

The Device Compatibility Test Framework follows a layered, plugin-based architecture designed for extensibility, testability, and CI/CD integration. Each layer has well-defined responsibilities and communicates through typed interfaces.

## High-Level Architecture

```
+----------------------------------------------------------------------+
|                            CLI Layer                                 |
|  cli.py — argparse-based entry point                                |
+----------------------------------------------------------------------+
         |                    |                      |
         v                    v                      v
+------------------+  +------------------+  +------------------+
|  Config Manager  |  |   Test Runner    |  | Device Detector  |
|  (YAML loading,  |  | (orchestration,  |  | (HW/OS/driver    |
|   validation,    |  |  parallel exec,  |  |  enumeration)    |
|   merging)       |  |  timeout mgmt)   |  |                  |
+------------------+  +------------------+  +------------------+
                             |
              +--------------+--------------+
              |                             |
              v                             v
+------------------------+     +------------------------+
|   Test Discovery       |     |   Reporter System      |
|   (importlib scanning, |     |   (Console, HTML,      |
|    tag/type filtering) |     |    JUnit XML, JSON)    |
+------------------------+     +------------------------+
              |
              v
+----------------------------------------------------------------------+
|                        Plugin Layer                                   |
|  BaseTestPlugin (ABC)                                                |
|   ├── DriverValidationPlugin                                         |
|   ├── USBCompatibilityPlugin                                         |
|   ├── DisplayTestPlugin                                              |
|   ├── NetworkAdapterPlugin                                           |
|   └── StorageDevicePlugin                                            |
+----------------------------------------------------------------------+
```

## Component Responsibilities

### CLI (`src/cli.py`)
- Parses command-line arguments with `argparse`
- Wires together ConfigManager, TestRunner, and Reporters
- Returns exit code 0 (all pass) or 1 (any failure) for CI integration

### Config Manager (`src/framework/config_manager.py`)
- Loads YAML configuration files using PyYAML
- Validates against an internal schema (types, required keys, value ranges)
- Merges user config with built-in defaults using recursive deep merge
- Provides dot-separated key access: `config.get("framework.timeout_per_test")`

### Test Runner (`src/framework/test_runner.py`)
- Orchestrates the full execution lifecycle
- Supports both sequential and parallel (ThreadPoolExecutor) modes
- Collects timing data for each plugin and each test
- Handles plugin-level exceptions gracefully (ERROR result, not crash)

### Test Discovery (`src/framework/test_discovery.py`)
- Scans `src/plugins/` using `importlib` and `pkgutil`
- Finds all concrete subclasses of `BaseTestPlugin`
- Provides filtering by plugin name, tags, and supported device types

### Device Detector (`src/framework/device_detector.py`)
- Queries OS, CPU, RAM, storage, display, network, USB, and driver info
- Uses `platform`, `psutil`, and `subprocess` (PowerShell/wmic)
- Returns a typed `DeviceInfo` dataclass
- Graceful degradation on non-Windows or limited-privilege environments

### Plugin System (`src/plugins/`)
- `BaseTestPlugin` defines the contract: `setup()`, `run_tests()`, `teardown()`
- `execute()` orchestrates the lifecycle with error handling
- Each plugin returns a list of `TestResult` dataclass instances
- Plugins are self-contained and independently testable

### Reporters (`src/reporters/`)
- **ConsoleReporter**: Rich library for coloured, tabular terminal output
- **HTMLReporter**: Self-contained HTML with embedded CSS and expandable details
- **JUnitReporter**: Standard JUnit XML for CI system integration
- **JSONReporter**: Machine-readable JSON for dashboards and analytics

## Data Flow

```
1. CLI parses args
2. ConfigManager loads + validates + merges config
3. DeviceDetector scans system hardware/drivers
4. TestDiscovery finds matching plugins
5. TestRunner executes plugins (sequential or parallel)
   a. For each plugin: setup() -> run_tests() -> teardown()
   b. Each test returns TestResult(status, duration, message, details)
6. Results aggregated into TestSuiteResult -> TestReport
7. Reporters render the TestReport to desired formats
8. CLI returns exit code based on overall status
```

## Design Decisions

| Decision | Rationale |
|---|---|
| Plugin-based architecture | Enables adding new device tests without modifying core code |
| ABC for BaseTestPlugin | Enforces contract at import time; IDE support for abstract methods |
| Dataclasses for results | Immutable, typed data structures with built-in serialisation |
| ThreadPoolExecutor | Adequate for I/O-bound system queries; avoids process overhead |
| PyYAML for config | Human-readable, widely adopted for DevOps tooling |
| Rich for console output | Professional terminal UI with minimal code |
| JUnit XML reporter | Universal CI integration format |
