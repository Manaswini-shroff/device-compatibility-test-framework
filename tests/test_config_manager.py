"""Unit tests for the ConfigManager module."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
import yaml

from src.framework.config_manager import ConfigManager, ConfigValidationError, DEFAULT_CONFIG


class TestConfigManagerDefaults:
    """Tests for default configuration behaviour."""

    def test_default_config_is_valid(self):
        """The built-in default config should pass validation."""
        cm = ConfigManager()
        cm.validate()  # Should not raise.

    def test_get_returns_default_values(self):
        """get() should return default values without loading a file."""
        cm = ConfigManager()
        assert cm.get("framework.parallel") is True
        assert cm.get("framework.max_workers") == 4
        assert cm.get("framework.timeout_per_test") == 30
        assert cm.get("framework.log_level") == "INFO"

    def test_get_missing_key_returns_default(self):
        """get() with a missing key should return the provided default."""
        cm = ConfigManager()
        assert cm.get("nonexistent.key") is None
        assert cm.get("nonexistent.key", 42) == 42


class TestConfigManagerLoading:
    """Tests for loading YAML config files."""

    def test_load_valid_yaml(self, tmp_path: Path):
        """Loading a valid YAML file should merge with defaults."""
        config_data = {
            "framework": {"max_workers": 8, "timeout_per_test": 60},
        }
        config_file = tmp_path / "test_config.yaml"
        config_file.write_text(yaml.dump(config_data), encoding="utf-8")

        cm = ConfigManager()
        result = cm.load(str(config_file))

        assert result["framework"]["max_workers"] == 8
        assert result["framework"]["timeout_per_test"] == 60
        # Default values should still be present for unset keys.
        assert result["framework"]["parallel"] is True

    def test_load_missing_file_raises(self):
        """Loading a nonexistent file should raise FileNotFoundError."""
        cm = ConfigManager()
        with pytest.raises(FileNotFoundError):
            cm.load("/nonexistent/path/config.yaml")

    def test_load_invalid_yaml_raises(self, tmp_path: Path):
        """A YAML file that doesn't contain a mapping should raise."""
        config_file = tmp_path / "bad.yaml"
        config_file.write_text("just a string", encoding="utf-8")

        cm = ConfigManager()
        with pytest.raises(ConfigValidationError, match="mapping"):
            cm.load(str(config_file))

    def test_load_dict(self):
        """load_dict() should merge an in-memory dict with defaults."""
        cm = ConfigManager()
        cm.load_dict({"framework": {"max_workers": 2}})
        assert cm.get("framework.max_workers") == 2
        assert cm.get("framework.parallel") is True


class TestConfigManagerValidation:
    """Tests for configuration validation."""

    def test_invalid_max_workers_type(self):
        """Non-integer max_workers should fail validation."""
        cm = ConfigManager()
        cm._config["framework"]["max_workers"] = "four"
        with pytest.raises(ConfigValidationError):
            cm.validate()

    def test_negative_max_workers(self):
        """Negative max_workers should fail validation."""
        cm = ConfigManager()
        cm._config["framework"]["max_workers"] = -1
        with pytest.raises(ConfigValidationError, match="max_workers"):
            cm.validate()

    def test_negative_timeout(self):
        """Negative timeout should fail validation."""
        cm = ConfigManager()
        cm._config["framework"]["timeout_per_test"] = -5
        with pytest.raises(ConfigValidationError, match="timeout"):
            cm.validate()

    def test_suite_missing_plugins_key(self):
        """A suite definition without 'plugins' should fail validation."""
        cm = ConfigManager()
        cm._config["test_suites"]["bad_suite"] = {"description": "oops"}
        with pytest.raises(ConfigValidationError, match="plugins"):
            cm.validate()

    def test_suite_plugins_not_list(self):
        """A suite with non-list plugins should fail validation."""
        cm = ConfigManager()
        cm._config["test_suites"]["bad_suite"] = {"plugins": "not_a_list"}
        with pytest.raises(ConfigValidationError, match="list"):
            cm.validate()


class TestConfigManagerSuites:
    """Tests for suite-related methods."""

    def test_get_suite_plugins(self):
        """get_suite_plugins() should return the plugin list for a suite."""
        cm = ConfigManager()
        plugins = cm.get_suite_plugins("full")
        assert "driver_validation" in plugins
        assert "storage_device" in plugins

    def test_get_suite_plugins_unknown_suite(self):
        """get_suite_plugins() should raise for an unknown suite."""
        cm = ConfigManager()
        with pytest.raises(KeyError, match="unknown"):
            cm.get_suite_plugins("unknown")


class TestConfigManagerMerge:
    """Tests for deep merge behaviour."""

    def test_deep_merge_nested(self):
        """Deep merge should recursively merge nested dicts."""
        base = {"a": {"b": 1, "c": 2}, "d": 3}
        override = {"a": {"b": 10}}
        result = ConfigManager._deep_merge(base, override)
        assert result["a"]["b"] == 10
        assert result["a"]["c"] == 2  # Preserved from base.
        assert result["d"] == 3

    def test_deep_merge_list_replacement(self):
        """Lists in overrides should replace base lists (not append)."""
        base = {"items": [1, 2, 3]}
        override = {"items": [4, 5]}
        result = ConfigManager._deep_merge(base, override)
        assert result["items"] == [4, 5]
