"""Device detection module for discovering hardware, drivers, and OS details.

Uses platform, psutil, and subprocess to query system information on Windows.
Gracefully degrades on non-Windows platforms for development/testing purposes.
"""

from __future__ import annotations

import logging
import platform
import subprocess
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class DeviceInfo:
    """Aggregated system and device information.

    Attributes:
        os_name: Operating system name (e.g., 'Windows').
        os_version: OS version string (e.g., '10.0.22621').
        os_build: OS build number.
        os_edition: OS edition (e.g., 'Pro', 'Enterprise').
        cpu_model: CPU model name.
        cpu_cores: Number of logical CPU cores.
        cpu_architecture: CPU architecture (e.g., 'AMD64').
        ram_total_gb: Total RAM in gigabytes.
        storage_drives: List of detected storage drive info dicts.
        display_adapters: List of display adapter names.
        network_adapters: List of network adapter info dicts.
        usb_devices: List of USB device info dicts.
        installed_drivers: List of driver info dicts.
    """

    os_name: str = ""
    os_version: str = ""
    os_build: str = ""
    os_edition: str = ""
    cpu_model: str = ""
    cpu_cores: int = 0
    cpu_architecture: str = ""
    ram_total_gb: float = 0.0
    storage_drives: list[dict[str, Any]] = field(default_factory=list)
    display_adapters: list[str] = field(default_factory=list)
    network_adapters: list[dict[str, Any]] = field(default_factory=list)
    usb_devices: list[dict[str, Any]] = field(default_factory=list)
    installed_drivers: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize device info to a dictionary."""
        return {
            "os_name": self.os_name,
            "os_version": self.os_version,
            "os_build": self.os_build,
            "os_edition": self.os_edition,
            "cpu_model": self.cpu_model,
            "cpu_cores": self.cpu_cores,
            "cpu_architecture": self.cpu_architecture,
            "ram_total_gb": self.ram_total_gb,
            "storage_drives": self.storage_drives,
            "display_adapters": self.display_adapters,
            "network_adapters": self.network_adapters,
            "usb_devices": self.usb_devices,
            "installed_drivers": self.installed_drivers,
        }


class DeviceDetector:
    """Detects and aggregates system hardware and driver information.

    Uses a combination of platform, psutil, and system commands to build
    a comprehensive picture of the current device configuration.
    """

    def __init__(self) -> None:
        self._info: Optional[DeviceInfo] = None

    def detect_all(self) -> DeviceInfo:
        """Run all detection routines and return a DeviceInfo snapshot.

        Returns:
            Populated DeviceInfo dataclass with all discoverable information.
        """
        info = DeviceInfo()
        self._detect_os(info)
        self._detect_cpu(info)
        self._detect_ram(info)
        self._detect_storage(info)
        self._detect_display_adapters(info)
        self._detect_network_adapters(info)
        self._detect_usb_devices(info)
        self._detect_drivers(info)
        self._info = info
        return info

    @property
    def cached_info(self) -> Optional[DeviceInfo]:
        """Return the last detected device info, or None if not yet scanned."""
        return self._info

    # ------------------------------------------------------------------ #
    #  Private detection helpers                                          #
    # ------------------------------------------------------------------ #

    def _detect_os(self, info: DeviceInfo) -> None:
        """Detect operating system name, version, and build."""
        info.os_name = platform.system()
        info.os_version = platform.version()
        info.os_build = platform.version().split(".")[-1] if "." in platform.version() else ""
        info.os_edition = self._get_os_edition()

    def _get_os_edition(self) -> str:
        """Query Windows edition via the registry or platform."""
        try:
            output = self._run_command(
                'powershell -NoProfile -Command "(Get-CimInstance Win32_OperatingSystem).Caption"'
            )
            return output.strip() if output else platform.platform()
        except Exception:
            return platform.platform()

    def _detect_cpu(self, info: DeviceInfo) -> None:
        """Detect CPU model, core count, and architecture."""
        try:
            import psutil
            info.cpu_cores = psutil.cpu_count(logical=True) or 0
        except ImportError:
            import os
            info.cpu_cores = os.cpu_count() or 0

        info.cpu_architecture = platform.machine()
        info.cpu_model = platform.processor() or self._get_cpu_model_fallback()

    def _get_cpu_model_fallback(self) -> str:
        """Fallback CPU model detection using wmic."""
        try:
            output = self._run_command("wmic cpu get Name /value")
            for line in output.splitlines():
                if line.startswith("Name="):
                    return line.split("=", 1)[1].strip()
        except Exception:
            pass
        return "Unknown"

    def _detect_ram(self, info: DeviceInfo) -> None:
        """Detect total system RAM in GB."""
        try:
            import psutil
            info.ram_total_gb = round(
                psutil.virtual_memory().total / (1024 ** 3), 2
            )
        except ImportError:
            logger.warning("psutil not available; RAM detection skipped.")
            info.ram_total_gb = 0.0

    def _detect_storage(self, info: DeviceInfo) -> None:
        """Detect storage drives, capacity, and free space."""
        try:
            import psutil
            partitions = psutil.disk_partitions(all=False)
            drives: list[dict[str, Any]] = []
            for part in partitions:
                try:
                    usage = psutil.disk_usage(part.mountpoint)
                    drives.append({
                        "device": part.device,
                        "mountpoint": part.mountpoint,
                        "fstype": part.fstype,
                        "total_gb": round(usage.total / (1024 ** 3), 2),
                        "used_gb": round(usage.used / (1024 ** 3), 2),
                        "free_gb": round(usage.free / (1024 ** 3), 2),
                        "percent_used": usage.percent,
                    })
                except (PermissionError, OSError):
                    drives.append({
                        "device": part.device,
                        "mountpoint": part.mountpoint,
                        "fstype": part.fstype,
                        "error": "Access denied",
                    })
            info.storage_drives = drives
        except ImportError:
            logger.warning("psutil not available; storage detection skipped.")

    def _detect_display_adapters(self, info: DeviceInfo) -> None:
        """Detect display adapters using PowerShell/wmic."""
        try:
            output = self._run_command(
                'powershell -NoProfile -Command '
                '"Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name"'
            )
            if output:
                adapters = [
                    line.strip() for line in output.strip().splitlines()
                    if line.strip()
                ]
                info.display_adapters = adapters
        except Exception as exc:
            logger.debug("Display adapter detection failed: %s", exc)

    def _detect_network_adapters(self, info: DeviceInfo) -> None:
        """Detect network adapters, MAC addresses, and link speed."""
        try:
            import psutil
            addrs = psutil.net_if_addrs()
            stats = psutil.net_if_stats()
            adapters: list[dict[str, Any]] = []
            for name, addr_list in addrs.items():
                adapter: dict[str, Any] = {"name": name, "addresses": []}
                for addr in addr_list:
                    adapter["addresses"].append({
                        "family": str(addr.family),
                        "address": addr.address,
                    })
                if name in stats:
                    st = stats[name]
                    adapter["is_up"] = st.isup
                    adapter["speed_mbps"] = st.speed
                    adapter["mtu"] = st.mtu
                adapters.append(adapter)
            info.network_adapters = adapters
        except ImportError:
            logger.warning("psutil not available; network detection skipped.")

    def _detect_usb_devices(self, info: DeviceInfo) -> None:
        """Detect connected USB devices using wmic."""
        try:
            output = self._run_command(
                'powershell -NoProfile -Command '
                '"Get-CimInstance Win32_USBControllerDevice | '
                'ForEach-Object { [wmi]$_.Dependent } | '
                'Select-Object Name, DeviceID, Status | '
                'ConvertTo-Csv -NoTypeInformation"'
            )
            if output:
                lines = output.strip().splitlines()
                if len(lines) > 1:
                    headers = [
                        h.strip('"') for h in lines[0].split(",")
                    ]
                    devices: list[dict[str, Any]] = []
                    for line in lines[1:]:
                        values = [v.strip('"') for v in line.split(",")]
                        device = dict(zip(headers, values))
                        devices.append(device)
                    info.usb_devices = devices
        except Exception as exc:
            logger.debug("USB device detection failed: %s", exc)

    def _detect_drivers(self, info: DeviceInfo) -> None:
        """Detect installed drivers using driverquery."""
        try:
            output = self._run_command("driverquery /v /fo csv")
            if output:
                lines = output.strip().splitlines()
                if len(lines) > 1:
                    headers = [h.strip('"') for h in lines[0].split(",")]
                    drivers: list[dict[str, Any]] = []
                    for line in lines[1:]:
                        values = [v.strip('"') for v in line.split(",")]
                        if len(values) == len(headers):
                            driver = dict(zip(headers, values))
                            drivers.append(driver)
                    info.installed_drivers = drivers
        except Exception as exc:
            logger.debug("Driver detection failed: %s", exc)

    @staticmethod
    def _run_command(command: str, timeout: int = 15) -> str:
        """Execute a shell command and return stdout.

        Args:
            command: Command string to execute.
            timeout: Maximum seconds to wait for the command.

        Returns:
            Standard output as a string, or empty string on failure.
        """
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=True,
            )
            return result.stdout
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
            logger.debug("Command failed (%s): %s", command, exc)
            return ""
