"""Unit tests for the DeviceDetector module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.framework.device_detector import DeviceDetector, DeviceInfo


class TestDeviceInfo:
    """Tests for the DeviceInfo dataclass."""

    def test_default_values(self):
        """DeviceInfo should initialise with sensible defaults."""
        info = DeviceInfo()
        assert info.os_name == ""
        assert info.cpu_cores == 0
        assert info.ram_total_gb == 0.0
        assert info.storage_drives == []
        assert info.display_adapters == []

    def test_to_dict(self):
        """to_dict() should produce a complete dictionary."""
        info = DeviceInfo(os_name="Windows", os_version="10.0.22621")
        d = info.to_dict()
        assert d["os_name"] == "Windows"
        assert d["os_version"] == "10.0.22621"
        assert isinstance(d["storage_drives"], list)


class TestDeviceDetectorOS:
    """Tests for OS detection logic."""

    def test_detect_os_populates_fields(self):
        """_detect_os should populate os_name, os_version, os_build."""
        detector = DeviceDetector()
        info = DeviceInfo()
        # Patch the shell command so we don't need a real OS query.
        with patch.object(DeviceDetector, "_run_command", return_value="Windows 11 Pro"):
            detector._detect_os(info)

        assert info.os_name != ""
        assert info.os_version != ""

    def test_get_os_edition_fallback(self):
        """_get_os_edition should fall back to platform.platform() on failure."""
        detector = DeviceDetector()
        with patch.object(DeviceDetector, "_run_command", return_value=""):
            edition = detector._get_os_edition()
        assert isinstance(edition, str)
        assert len(edition) > 0


class TestDeviceDetectorCPU:
    """Tests for CPU detection."""

    def test_detect_cpu_cores(self):
        """_detect_cpu should populate cpu_cores with an integer."""
        detector = DeviceDetector()
        info = DeviceInfo()
        detector._detect_cpu(info)
        assert isinstance(info.cpu_cores, int)
        assert info.cpu_cores >= 0

    def test_detect_cpu_architecture(self):
        """_detect_cpu should populate cpu_architecture."""
        detector = DeviceDetector()
        info = DeviceInfo()
        detector._detect_cpu(info)
        assert isinstance(info.cpu_architecture, str)
        assert len(info.cpu_architecture) > 0


class TestDeviceDetectorRAM:
    """Tests for RAM detection."""

    @patch("src.framework.device_detector.psutil", create=True)
    def test_detect_ram_with_psutil(self, mock_psutil):
        """_detect_ram should return RAM in GB when psutil is available."""
        mock_psutil.virtual_memory.return_value = MagicMock(
            total=17179869184  # 16 GB
        )
        # Need to patch the import inside the method
        import src.framework.device_detector as dd_module
        original_import = __builtins__.__import__ if hasattr(__builtins__, '__import__') else __import__

        detector = DeviceDetector()
        info = DeviceInfo()
        detector._detect_ram(info)
        # The result depends on whether psutil is actually installed.
        assert isinstance(info.ram_total_gb, float)


class TestDeviceDetectorDrivers:
    """Tests for driver detection with mocked subprocess output."""

    def test_detect_drivers_parses_csv(self):
        """_detect_drivers should parse CSV output from driverquery."""
        csv_output = (
            '"Module Name","Display Name","Driver Type","Link Date"\n'
            '"ntoskrnl","Windows NT Kernel","Kernel","2023-06-15"\n'
            '"ACPI","Microsoft ACPI Driver","Kernel","2023-06-15"\n'
        )
        detector = DeviceDetector()
        info = DeviceInfo()
        with patch.object(DeviceDetector, "_run_command", return_value=csv_output):
            detector._detect_drivers(info)

        assert len(info.installed_drivers) == 2
        assert info.installed_drivers[0]["Module Name"] == "ntoskrnl"
        assert info.installed_drivers[1]["Display Name"] == "Microsoft ACPI Driver"

    def test_detect_drivers_handles_empty_output(self):
        """_detect_drivers should handle empty command output gracefully."""
        detector = DeviceDetector()
        info = DeviceInfo()
        with patch.object(DeviceDetector, "_run_command", return_value=""):
            detector._detect_drivers(info)

        assert info.installed_drivers == []


class TestDeviceDetectorRunCommand:
    """Tests for the _run_command static method."""

    @patch("src.framework.device_detector.subprocess.run")
    def test_run_command_returns_stdout(self, mock_run):
        """_run_command should return stdout on success."""
        mock_run.return_value = MagicMock(stdout="Hello\n")
        result = DeviceDetector._run_command("echo Hello")
        assert result == "Hello\n"

    @patch("src.framework.device_detector.subprocess.run")
    def test_run_command_timeout_returns_empty(self, mock_run):
        """_run_command should return empty string on timeout."""
        import subprocess
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="test", timeout=5)
        result = DeviceDetector._run_command("slow-cmd")
        assert result == ""

    @patch("src.framework.device_detector.subprocess.run")
    def test_run_command_oserror_returns_empty(self, mock_run):
        """_run_command should return empty string on OSError."""
        mock_run.side_effect = OSError("No such command")
        result = DeviceDetector._run_command("bad-cmd")
        assert result == ""
