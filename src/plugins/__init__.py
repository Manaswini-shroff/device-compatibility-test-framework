"""Built-in test plugins for device compatibility validation."""

from .base_plugin import BaseTestPlugin
from .driver_validation import DriverValidationPlugin
from .usb_compatibility import USBCompatibilityPlugin
from .display_test import DisplayTestPlugin
from .network_adapter import NetworkAdapterPlugin
from .storage_device import StorageDevicePlugin

__all__ = [
    "BaseTestPlugin",
    "DriverValidationPlugin",
    "USBCompatibilityPlugin",
    "DisplayTestPlugin",
    "NetworkAdapterPlugin",
    "StorageDevicePlugin",
]
