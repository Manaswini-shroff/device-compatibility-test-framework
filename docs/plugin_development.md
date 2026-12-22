# Plugin Development Guide

This guide explains how to write custom test plugins for the Device Compatibility Test Framework.

## Plugin Contract

Every plugin must subclass `BaseTestPlugin` and implement the following:

### Required Abstract Members

| Member | Type | Description |
|---|---|---|
| `name` | `property -> str` | Unique plugin identifier (used in configs and CLI) |
| `description` | `property -> str` | Human-readable description |
| `setup()` | `method -> None` | Pre-test initialisation (query system, open files) |
| `run_tests()` | `method -> list[TestResult]` | Execute all test cases; return results |
| `teardown()` | `method -> None` | Clean up resources (always runs, even after errors) |

### Optional Overrides

| Member | Default | Description |
|---|---|---|
| `supported_device_types` | `["all"]` | Device categories this plugin targets |
| `tags` | `[]` | Tags for discovery filtering |

## Minimal Example

```python
"""My custom Bluetooth test plugin."""

from src.plugins.base_plugin import BaseTestPlugin
from src.framework.test_result import TestResult, TestStatus


class BluetoothPlugin(BaseTestPlugin):

    @property
    def name(self) -> str:
        return "bluetooth_test"

    @property
    def description(self) -> str:
        return "Validate Bluetooth adapter and pairing"

    @property
    def supported_device_types(self) -> list[str]:
        return ["laptop", "tablet"]

    @property
    def tags(self) -> list[str]:
        return ["bluetooth", "wireless", "hardware"]

    def setup(self) -> None:
        # Query Bluetooth adapters from system
        self._adapters = self._query_bt_adapters()

    def run_tests(self) -> list[TestResult]:
        results = []
        results.append(self._test_adapter_present())
        results.append(self._test_adapter_enabled())
        return results

    def teardown(self) -> None:
        self._adapters = []

    # -- Private test methods --

    def _test_adapter_present(self) -> TestResult:
        return self._make_result(
            "test_adapter_present",
            passed=len(self._adapters) > 0,
            message=f"Found {len(self._adapters)} BT adapter(s).",
        )

    def _test_adapter_enabled(self) -> TestResult:
        enabled = [a for a in self._adapters if a.get("enabled")]
        return self._make_result(
            "test_adapter_enabled",
            passed=len(enabled) > 0,
            message=f"{len(enabled)} adapter(s) enabled.",
        )

    @staticmethod
    def _query_bt_adapters() -> list[dict]:
        # Use subprocess, WMI, or ctypes to query BT hardware
        import subprocess
        try:
            result = subprocess.run(
                'powershell -NoProfile -Command '
                '"Get-PnpDevice -Class Bluetooth | Select Name, Status | ConvertTo-Csv"',
                capture_output=True, text=True, timeout=15, shell=True,
            )
            # Parse CSV...
            return []
        except Exception:
            return []
```

## File Placement

Place your plugin file in `src/plugins/`:

```
src/plugins/
├── __init__.py
├── base_plugin.py
├── bluetooth_test.py      <-- your new plugin
├── driver_validation.py
└── ...
```

The `TestDiscovery` class will automatically find it at runtime.

## Registering in Configuration

Add the plugin name to a test suite in your config:

```yaml
test_suites:
  wireless:
    plugins:
      - bluetooth_test
      - network_adapter
```

Then run:

```bash
device-compat-test run --suite wireless
```

## Helper Utilities

`BaseTestPlugin` provides convenience methods:

### `_make_result(test_name, passed, message, details, duration_ms)`

Factory method that creates a `TestResult` with the plugin name automatically
prefixed to the test name.

```python
return self._make_result(
    "test_my_check",
    passed=True,
    message="Everything is fine.",
    details={"key": "value"},
    duration_ms=4.2,
)
# Produces: TestResult(test_name="bluetooth_test.test_my_check", ...)
```

### `_timed(func)`

Static timing helper. Returns `(result, elapsed_ms)`:

```python
data, ms = self._timed(lambda: expensive_query())
```

## Testing Your Plugin

Write unit tests with mocked system calls:

```python
from unittest.mock import patch
from src.plugins.bluetooth_test import BluetoothPlugin
from src.framework.test_result import TestStatus


def test_adapter_present():
    plugin = BluetoothPlugin()
    plugin._adapters = [{"name": "BT Adapter", "enabled": True}]
    result = plugin._test_adapter_present()
    assert result.status == TestStatus.PASS


@patch.object(BluetoothPlugin, "_query_bt_adapters", return_value=[])
def test_no_adapters(mock_query):
    plugin = BluetoothPlugin()
    results = plugin.execute()
    assert any(r.status == TestStatus.FAIL for r in results)
```

## Best Practices

1. **Isolate system calls** — Put subprocess/ctypes calls in dedicated static methods for easy mocking.
2. **Graceful degradation** — Return SKIP (not FAIL) when hardware is legitimately absent or APIs are unavailable.
3. **Timing data** — Always populate `duration_ms` for performance regression tracking.
4. **Bounded output** — Cap lists in `details` to avoid multi-MB results (e.g., `[:20]`).
5. **Idempotency** — `teardown()` should be safe to call even if `setup()` failed.
6. **Docstrings** — Document every test method explaining what it validates and why.
