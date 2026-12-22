# Configuration Guide

The Device Compatibility Test Framework uses YAML configuration files to control test execution, report generation, and device requirements.

## Configuration Hierarchy

```
Built-in defaults (DEFAULT_CONFIG)
        ↓  deep merge
User config file (--config flag)
        ↓  deep merge
CLI overrides (--suite, --report, etc.)
```

User values override defaults. Nested dictionaries are merged recursively; lists and scalars are replaced entirely.

## Default Configuration

The built-in defaults are defined in `src/framework/config_manager.py` and mirrored in `configs/default_config.yaml`:

```yaml
framework:
  parallel: true
  max_workers: 4
  timeout_per_test: 30
  log_level: INFO

test_suites:
  full:
    plugins:
      - driver_validation
      - usb_compatibility
      - display_test
      - network_adapter
      - storage_device
  quick:
    plugins:
      - driver_validation
      - network_adapter
  hardware:
    plugins:
      - usb_compatibility
      - display_test
      - storage_device

reports:
  formats:
    - console
    - html
    - json
  output_dir: ./reports

device_requirements:
  min_free_disk_gb: 10
  expected_drivers: []
```

## Configuration Reference

### `framework`

| Key | Type | Default | Description |
|---|---|---|---|
| `parallel` | bool | `true` | Run plugins concurrently |
| `max_workers` | int | `4` | Thread pool size for parallel execution |
| `timeout_per_test` | int/float | `30` | Seconds before a test is considered timed out |
| `log_level` | str | `"INFO"` | Logging verbosity: DEBUG, INFO, WARNING, ERROR |

### `test_suites`

Define named groups of plugins:

```yaml
test_suites:
  my_suite:
    plugins:
      - driver_validation
      - network_adapter
```

Each suite must have a `plugins` key containing a list of plugin names.

### `reports`

| Key | Type | Default | Description |
|---|---|---|---|
| `formats` | list | `["console"]` | Report formats: `console`, `html`, `json`, `junit` |
| `output_dir` | str | `"./reports"` | Directory for generated report files |

### `device_requirements`

| Key | Type | Default | Description |
|---|---|---|---|
| `min_free_disk_gb` | int/float | `10` | Minimum free disk space in GB |
| `expected_drivers` | list | `[]` | Driver display-name substrings to verify |

## Device Matrix

The optional device matrix file (`configs/sample_device_matrix.yaml`) defines target configurations:

```yaml
device_matrix:
  - name: "Standard Laptop"
    os: "Windows 11"
    min_ram_gb: 8
    expected_drivers:
      - "Intel(R) Wi-Fi"
      - "NVIDIA GeForce"
    suites:
      - full
```

## Validation

The framework validates configurations on load:

- **Type checks** — `parallel` must be bool, `max_workers` must be int, etc.
- **Value ranges** — `max_workers >= 1`, `timeout_per_test >= 0`
- **Suite structure** — Each suite must contain a `plugins` list

Invalid configurations raise `ConfigValidationError` with descriptive messages.

## Usage Examples

### Custom config file

```bash
device-compat-test run --config configs/my_config.yaml --suite full
```

### Override report formats via CLI

```bash
device-compat-test run --suite quick --report console junit --output ./ci-reports
```

### Minimal config (uses defaults for everything else)

```yaml
# my_minimal.yaml
framework:
  max_workers: 2

device_requirements:
  expected_drivers:
    - "Realtek PCIe"
```

### Programmatic usage

```python
from src.framework.config_manager import ConfigManager

cm = ConfigManager()
cm.load("configs/default_config.yaml")

# Access values
timeout = cm.get("framework.timeout_per_test")  # 30
plugins = cm.get_suite_plugins("quick")          # ["driver_validation", "network_adapter"]
```
