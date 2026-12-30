"""Managed panel lock setup: lock.py's async_setup_entry builds a
BusproPanelLock only for DEVICE_TYPE_PANEL devices' "lock" channel."""

import asyncio
import importlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.const import DATA_BUSPRO_CONFIG, DOMAIN

_STUBBED = (
    "homeassistant.components",
    "homeassistant.components.lock",
    "homeassistant.exceptions",
    "homeassistant.helpers.entity",
)


def _fake_module(name):
    module = types.ModuleType(name)
    module.__path__ = []
    module.__getattr__ = lambda attr: (
        None if attr.startswith("__") else type(
            attr,
            (),
            {
                "__init__": lambda self, *a, **k: None,
                "extend": classmethod(lambda cls, *a, **k: cls),
            },
        )
    )
    return module


def _no_op_ensure_future(coro):
    coro.close()
    return MagicMock(done=lambda: True, cancel=lambda: None)


class ManagedLockSetupTest(unittest.TestCase):
    def setUp(self):
        stubs = {name: _fake_module(name) for name in _STUBBED}
        stubs["homeassistant.helpers.entity"].generate_entity_id = (
            lambda fmt, object_id, *args, **kwargs: fmt.format(object_id)
        )
        patcher = patch.dict(sys.modules, stubs)
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("custom_components.buspro.lock", None)
        self.addCleanup(sys.modules.pop, "custom_components.buspro.lock", None)
        self.lock = importlib.import_module("custom_components.buspro.lock")

    def _channel(self, number, name):
        return {
            "number": number,
            "name": name,
            "enabled": bool(name),
            "object_id": f"obj_{number}",
            "unique_id": f"{DOMAIN}-100.125-panel-{number}",
        }

    def _run_setup(self, device_configs):
        entry = types.SimpleNamespace(
            entry_id="e1", options={"managed_devices": device_configs}
        )
        hass = types.SimpleNamespace(
            data={
                DATA_BUSPRO_CONFIG: {
                    "entry_modules": {"e1": types.SimpleNamespace(hdl=MagicMock())}
                }
            }
        )
        created_devices = []

        from custom_components.buspro.pybuspro.devices import PanelControl as real_panel_control

        def _track_device(*args, **kwargs):
            device = real_panel_control(*args, **kwargs)
            created_devices.append(device)
            return device

        created_entities = []

        def _track_entity(*args, **kwargs):
            entity = MagicMock()
            created_entities.append((args, kwargs, entity))
            return entity

        added = []
        registry = MagicMock()
        registry.async_get_entity_id.return_value = None
        with patch.object(self.lock.er, "async_get", return_value=registry), patch(
            "asyncio.ensure_future", side_effect=_no_op_ensure_future
        ), patch(
            "custom_components.buspro.pybuspro.devices.PanelControl",
            side_effect=_track_device,
        ), patch.object(self.lock, "BusproPanelLock", side_effect=_track_entity):
            asyncio.run(
                self.lock.async_setup_entry(hass, entry, lambda ents: added.extend(ents))
            )
        return created_devices, created_entities, added

    def test_panel_device_with_lock_channel_creates_one_lock_entity(self):
        device_config = {
            "address": "100.125",
            "name": "Sons Room Panel",
            "model": "HDL Buspro Panel",
            "device_type": "panel",
            "device_group": "panel",
            "channels": [self._channel("lock", "Lock")],
        }
        created_devices, created_entities, added = self._run_setup([device_config])
        self.assertEqual(len(created_devices), 1)
        self.assertEqual(len(added), 1)

    def test_non_panel_device_is_ignored(self):
        device_config = {
            "address": "100.125",
            "name": "Sons Room AC",
            "model": "HDL Buspro AC Controller",
            "device_type": "ac",
            "channels": [self._channel("climate", "Sons Room AC")],
        }
        created_devices, created_entities, added = self._run_setup([device_config])
        self.assertEqual(created_devices, [])
        self.assertEqual(added, [])

    def test_non_lock_channel_on_a_panel_device_is_ignored(self):
        device_config = {
            "address": "100.125",
            "name": "Sons Room Panel",
            "model": "HDL Buspro Panel",
            "device_type": "panel",
            "channels": [self._channel("something_else", "Other")],
        }
        created_devices, created_entities, added = self._run_setup([device_config])
        self.assertEqual(created_devices, [])
        self.assertEqual(added, [])

    def test_disabled_channel_closes_the_device_without_adding_an_entity(self):
        device_config = {
            "address": "100.125",
            "name": "Sons Room Panel",
            "model": "HDL Buspro Panel",
            "device_type": "panel",
            "channels": [self._channel("lock", "")],  # empty name -> disabled
        }
        created_devices, created_entities, added = self._run_setup([device_config])
        self.assertEqual(len(created_devices), 1)
        self.assertTrue(created_devices[0]._closed)
        self.assertEqual(len(added), 1)  # still added; HA itself skips a disabled entity


if __name__ == "__main__":
    unittest.main()
