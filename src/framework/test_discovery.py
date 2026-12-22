"""Automatic test plugin discovery by scanning the plugins package.

Uses importlib to dynamically import modules from the plugins directory
and discover classes that extend BaseTestPlugin.
"""

from __future__ import annotations

import importlib
import inspect
import logging
import pkgutil
from pathlib import Path
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.plugins.base_plugin import BaseTestPlugin

logger = logging.getLogger(__name__)


class TestDiscovery:
    """Discover test plugin classes from the plugins package.

    Scans the ``src/plugins`` directory for Python modules, imports each one,
    and collects concrete subclasses of :class:`BaseTestPlugin`.

    Usage::

        discovery = TestDiscovery()
        plugins = discovery.discover()
        filtered = discovery.filter_by_tags(plugins, tags=["network"])
    """

    def __init__(self, plugins_package: str = "src.plugins") -> None:
        """Initialize discovery with the target package path.

        Args:
            plugins_package: Dotted Python import path to the plugins package.
        """
        self._plugins_package = plugins_package

    def discover(self) -> list[BaseTestPlugin]:
        """Discover and instantiate all concrete plugin classes.

        Returns:
            A list of instantiated :class:`BaseTestPlugin` subclasses found
            in the plugins package.
        """
        from src.plugins.base_plugin import BaseTestPlugin

        plugin_instances: list[BaseTestPlugin] = []
        try:
            package = importlib.import_module(self._plugins_package)
        except ModuleNotFoundError as exc:
            logger.error("Could not import plugins package: %s", exc)
            return plugin_instances

        package_path = getattr(package, "__path__", None)
        if package_path is None:
            logger.warning("Plugins package has no __path__; discovery aborted.")
            return plugin_instances

        for importer, module_name, is_pkg in pkgutil.iter_modules(package_path):
            full_module_name = f"{self._plugins_package}.{module_name}"
            try:
                module = importlib.import_module(full_module_name)
            except Exception as exc:
                logger.warning("Failed to import plugin module %s: %s", full_module_name, exc)
                continue

            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if (
                    inspect.isclass(attr)
                    and issubclass(attr, BaseTestPlugin)
                    and attr is not BaseTestPlugin
                    and not inspect.isabstract(attr)
                ):
                    try:
                        instance = attr()
                        plugin_instances.append(instance)
                        logger.debug("Discovered plugin: %s", instance.name)
                    except Exception as exc:
                        logger.warning(
                            "Failed to instantiate plugin %s: %s", attr_name, exc
                        )

        logger.info("Discovered %d plugin(s).", len(plugin_instances))
        return plugin_instances

    @staticmethod
    def filter_by_name(
        plugins: list[BaseTestPlugin], names: list[str]
    ) -> list[BaseTestPlugin]:
        """Filter plugins to only those whose name is in *names*.

        Args:
            plugins: Full list of discovered plugins.
            names: Plugin names to keep.

        Returns:
            Filtered list of plugins.
        """
        return [p for p in plugins if p.name in names]

    @staticmethod
    def filter_by_tags(
        plugins: list[BaseTestPlugin], tags: list[str]
    ) -> list[BaseTestPlugin]:
        """Filter plugins that have at least one of the specified tags.

        Args:
            plugins: Full list of discovered plugins.
            tags: Tags to match against.

        Returns:
            Filtered list of plugins whose tags intersect with *tags*.
        """
        tag_set = set(tags)
        return [p for p in plugins if tag_set.intersection(set(p.tags))]

    @staticmethod
    def filter_by_device_type(
        plugins: list[BaseTestPlugin], device_types: list[str]
    ) -> list[BaseTestPlugin]:
        """Filter plugins that support at least one of the given device types.

        Args:
            plugins: Full list of discovered plugins.
            device_types: Device types to match.

        Returns:
            Filtered list of plugins.
        """
        type_set = set(device_types)
        return [
            p for p in plugins
            if type_set.intersection(set(p.supported_device_types))
        ]

    @staticmethod
    def get_plugin_by_name(
        plugins: list[BaseTestPlugin], name: str
    ) -> Optional[BaseTestPlugin]:
        """Return the first plugin matching *name*, or None.

        Args:
            plugins: List of plugins to search.
            name: Exact plugin name to find.

        Returns:
            Matching plugin instance or ``None``.
        """
        for plugin in plugins:
            if plugin.name == name:
                return plugin
        return None
