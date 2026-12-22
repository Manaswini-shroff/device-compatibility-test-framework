"""Configuration manager for loading, validating, and merging YAML configs.

Supports a default configuration file with user-provided overrides. Validates
required fields and value types to catch configuration errors early.
"""

from __future__ import annotations

import copy
import logging
from pathlib import Path
from typing import Any, Optional

import yaml

logger = logging.getLogger(__name__)

# Default configuration values used when no config file is provided or as
# fallback values for missing keys.
DEFAULT_CONFIG: dict[str, Any] = {
    "framework": {
        "parallel": True,
        "max_workers": 4,
        "timeout_per_test": 30,
        "log_level": "INFO",
    },
    "test_suites": {
        "full": {
            "plugins": [
                "driver_validation",
                "usb_compatibility",
                "display_test",
                "network_adapter",
                "storage_device",
            ],
        },
        "quick": {
            "plugins": ["driver_validation", "network_adapter"],
        },
        "hardware": {
            "plugins": ["usb_compatibility", "display_test", "storage_device"],
        },
    },
    "reports": {
        "formats": ["console"],
        "output_dir": "./reports",
    },
    "device_requirements": {
        "min_free_disk_gb": 10,
        "expected_drivers": [],
    },
}

# Schema definition for validation.  Keys map to expected types.
_SCHEMA: dict[str, type] = {
    "framework.parallel": bool,
    "framework.max_workers": int,
    "framework.timeout_per_test": (int, float),  # type: ignore[assignment]
    "framework.log_level": str,
    "test_suites": dict,
    "reports.formats": list,
    "reports.output_dir": str,
    "device_requirements.min_free_disk_gb": (int, float),  # type: ignore[assignment]
    "device_requirements.expected_drivers": list,
}


class ConfigValidationError(Exception):
    """Raised when a configuration file fails schema validation."""


class ConfigManager:
    """Load, validate, and merge YAML configuration files.

    Usage::

        manager = ConfigManager()
        config = manager.load("configs/my_config.yaml")
        timeout = manager.get("framework.timeout_per_test")
    """

    def __init__(self, default_config: Optional[dict[str, Any]] = None) -> None:
        self._config: dict[str, Any] = copy.deepcopy(
            default_config or DEFAULT_CONFIG
        )

    # ------------------------------------------------------------------ #
    #  Public API                                                        #
    # ------------------------------------------------------------------ #

    def load(self, config_path: str | Path) -> dict[str, Any]:
        """Load a YAML configuration file and merge with defaults.

        Args:
            config_path: Path to the YAML config file.

        Returns:
            Merged configuration dictionary.

        Raises:
            FileNotFoundError: If *config_path* does not exist.
            ConfigValidationError: If the configuration is invalid.
        """
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Configuration file not found: {path}")

        with open(path, "r", encoding="utf-8") as fh:
            user_config = yaml.safe_load(fh)

        if not isinstance(user_config, dict):
            raise ConfigValidationError(
                "Configuration file must contain a YAML mapping at the top level."
            )

        self._config = self._deep_merge(
            copy.deepcopy(DEFAULT_CONFIG), user_config
        )
        self.validate()
        logger.info("Configuration loaded from %s", path)
        return self._config

    def load_dict(self, user_config: dict[str, Any]) -> dict[str, Any]:
        """Load configuration from an in-memory dictionary.

        Args:
            user_config: Configuration dictionary to merge with defaults.

        Returns:
            Merged configuration dictionary.
        """
        self._config = self._deep_merge(
            copy.deepcopy(DEFAULT_CONFIG), user_config
        )
        self.validate()
        return self._config

    def validate(self) -> None:
        """Validate the current configuration against the schema.

        Raises:
            ConfigValidationError: If any value has an unexpected type.
        """
        errors: list[str] = []
        for dotted_key, expected_type in _SCHEMA.items():
            value = self._get_nested(self._config, dotted_key)
            if value is None:
                continue  # Missing keys fall back to defaults; not an error.
            if not isinstance(value, expected_type):
                errors.append(
                    f"Key '{dotted_key}' expected {expected_type}, "
                    f"got {type(value).__name__}"
                )

        # Validate max_workers is positive.
        max_workers = self.get("framework.max_workers")
        if isinstance(max_workers, int) and max_workers < 1:
            errors.append("'framework.max_workers' must be >= 1")

        # Validate timeout is non-negative.
        timeout = self.get("framework.timeout_per_test")
        if isinstance(timeout, (int, float)) and timeout < 0:
            errors.append("'framework.timeout_per_test' must be >= 0")

        # Validate test suites contain plugins lists.
        suites = self.get("test_suites")
        if isinstance(suites, dict):
            for suite_name, suite_def in suites.items():
                if not isinstance(suite_def, dict):
                    errors.append(
                        f"Suite '{suite_name}' must be a mapping with a 'plugins' key."
                    )
                elif "plugins" not in suite_def:
                    errors.append(
                        f"Suite '{suite_name}' is missing required 'plugins' key."
                    )
                elif not isinstance(suite_def["plugins"], list):
                    errors.append(
                        f"Suite '{suite_name}'.plugins must be a list."
                    )

        if errors:
            raise ConfigValidationError(
                "Configuration validation failed:\n  - " + "\n  - ".join(errors)
            )

    def get(self, dotted_key: str, default: Any = None) -> Any:
        """Retrieve a configuration value using dot-separated keys.

        Args:
            dotted_key: Key path like ``'framework.timeout_per_test'``.
            default: Fallback value if the key is not found.

        Returns:
            Configuration value or *default*.
        """
        value = self._get_nested(self._config, dotted_key)
        return value if value is not None else default

    @property
    def config(self) -> dict[str, Any]:
        """Return the full configuration dictionary (read-only copy)."""
        return copy.deepcopy(self._config)

    def get_suite_plugins(self, suite_name: str) -> list[str]:
        """Return the list of plugin names for a given test suite.

        Args:
            suite_name: Name of the suite (e.g., 'full', 'quick').

        Returns:
            List of plugin name strings.

        Raises:
            KeyError: If the suite is not defined in the configuration.
        """
        suites = self.get("test_suites", {})
        if suite_name not in suites:
            raise KeyError(f"Test suite '{suite_name}' is not defined in config.")
        return list(suites[suite_name].get("plugins", []))

    # ------------------------------------------------------------------ #
    #  Private helpers                                                    #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _deep_merge(base: dict, override: dict) -> dict:
        """Recursively merge *override* into *base*.

        Lists and scalars in *override* replace those in *base*; nested dicts
        are merged recursively.
        """
        merged = copy.deepcopy(base)
        for key, value in override.items():
            if (
                key in merged
                and isinstance(merged[key], dict)
                and isinstance(value, dict)
            ):
                merged[key] = ConfigManager._deep_merge(merged[key], value)
            else:
                merged[key] = copy.deepcopy(value)
        return merged

    @staticmethod
    def _get_nested(data: dict, dotted_key: str) -> Any:
        """Traverse *data* following a dot-separated key path."""
        keys = dotted_key.split(".")
        current: Any = data
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return None
        return current
