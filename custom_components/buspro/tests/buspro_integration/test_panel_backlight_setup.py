"""Managed panel backlight setup: switch.py's async_setup_entry builds a
BusproPanelBacklightSwitch for a DEVICE_TYPE_PANEL device's
"backlight_on" channel, and number.py's builds a BusproPanelBacklightLevel
for its "backlight_level" channel - both sharing the panel's address but
never its "lock" channel (see lock.py/test_lock_setup.py)."""

import asyncio
import enum
import importlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

import homeassistant.const as ha_const

from custom_components.buspro.const import DATA_BUSPRO_CONFIG, DOMAIN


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
    try:
        coro.close()
    except AttributeError:
        pass
    return MagicMock(done=lambda: True, cancel=lambda: None)


def _channel(number, name):
    return {
        "number": number,
        "name": name,
        "enabled": bool(name),
        "object_id": f"obj_{number}",
        "unique_id": f"{DOMAIN}-100.125-panel-{number}",
    }


def _panel_device_config(channels):
    return {
        "address": "100.125",
        "name": "Sons Room Panel",
        "model": "HDL Buspro Panel",
        "device_type": "panel",
        "device_group": "panel",
        "channels": channels,
    }


def _run_setup(module, setup_entry, device_configs):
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

    added = []
    registry = MagicMock()
    registry.async_get_entity_id.return_value = None
    with patch.object(module.er, "async_get", return_value=registry), patch(
        "asyncio.ensure_future", side_effect=_no_op_ensure_future
    ), patch(
        "custom_components.buspro.pybuspro.devices.PanelControl",
        side_effect=_track_device,
    ):
        asyncio.run(setup_entry(hass, entry, lambda ents: added.extend(ents)))
    return created_devices, added


_STUBBED_SWITCH = (
    "homeassistant.components",
    "homeassistant.components.switch",
    "homeassistant.exceptions",
    "homeassistant.helpers.entity",
)


def _patch_const_attrs(test, **attrs):
    for name, value in attrs.items():
        if not hasattr(ha_const, name):
            setattr(ha_const, name, value)
            test.addCleanup(delattr, ha_const, name)


class ManagedBacklightSwitchSetupTest(unittest.TestCase):
    def setUp(self):
        stubs = {name: _fake_module(name) for name in _STUBBED_SWITCH}
        stubs["homeassistant.helpers.entity"].generate_entity_id = (
            lambda fmt, object_id, *args, **kwargs: fmt.format(object_id)
        )
        patcher = patch.dict(sys.modules, stubs)
        patcher.start()
        self.addCleanup(patcher.stop)
        _patch_const_attrs(
            self, EntityCategory=types.SimpleNamespace(CONFIG="config")
        )
        sys.modules.pop("custom_components.buspro.switch", None)
        self.addCleanup(sys.modules.pop, "custom_components.buspro.switch", None)
        self.switch = importlib.import_module("custom_components.buspro.switch")

    def test_backlight_on_channel_creates_one_switch_entity(self):
        device_config = _panel_device_config([_channel("backlight_on", "Backlight")])
        created, added = _run_setup(
            self.switch, self.switch.async_setup_entry, [device_config]
        )
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]._field, "backlight_on")
        self.assertEqual(len(added), 1)

    def test_lock_channel_is_ignored_by_backlight_switch_setup(self):
        device_config = _panel_device_config([_channel("lock", "Lock")])
        created, added = _run_setup(
            self.switch, self.switch.async_setup_entry, [device_config]
        )
        self.assertEqual(created, [])
        self.assertEqual(added, [])


_STUBBED_NUMBER = (
    "homeassistant.components",
    "homeassistant.components.number",
    "homeassistant.exceptions",
    "homeassistant.helpers.entity",
)


class ManagedBacklightLevelSetupTest(unittest.TestCase):
    def setUp(self):
        stubs = {name: _fake_module(name) for name in _STUBBED_NUMBER}
        stubs["homeassistant.components.number"].NumberMode = enum.Enum(
            "NumberMode", "AUTO BOX SLIDER"
        )
        stubs["homeassistant.helpers.entity"].generate_entity_id = (
            lambda fmt, object_id, *args, **kwargs: fmt.format(object_id)
        )
        patcher = patch.dict(sys.modules, stubs)
        patcher.start()
        self.addCleanup(patcher.stop)
        _patch_const_attrs(
            self,
            EntityCategory=types.SimpleNamespace(CONFIG="config"),
            PERCENTAGE="%",
            UnitOfTime=types.SimpleNamespace(SECONDS="s"),
        )
        sys.modules.pop("custom_components.buspro.number", None)
        self.addCleanup(sys.modules.pop, "custom_components.buspro.number", None)
        self.number = importlib.import_module("custom_components.buspro.number")

    def test_backlight_level_channel_creates_one_number_entity(self):
        device_config = _panel_device_config(
            [_channel("backlight_level", "Backlight level")]
        )
        created, added = _run_setup(
            self.number, self.number.async_setup_entry, [device_config]
        )
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]._field, "backlight_level")
        self.assertEqual(len(added), 1)

    def test_lock_channel_is_ignored_by_backlight_level_setup(self):
        device_config = _panel_device_config([_channel("lock", "Lock")])
        created, added = _run_setup(
            self.number, self.number.async_setup_entry, [device_config]
        )
        self.assertEqual(created, [])
        self.assertEqual(added, [])


if __name__ == "__main__":
    unittest.main()
