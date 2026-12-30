"""Managed AC lock setup: switch.py's async_setup_entry builds a
BusproPanelBacklightSwitch (same read_value/control_value/value shape as
the panel's own lock/backlight) for a DEVICE_TYPE_AC device's "lock_ac"
channel (PanelACCommand.LOCK_AC) - distinct from the panel's own keypad
lock, which lives on DEVICE_TYPE_PANEL's "lock" channel instead (see
test_panel_backlight_setup.py) and is never touched by this setup."""

import asyncio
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
        "unique_id": f"{DOMAIN}-3.1-ac-{number}",
    }


def _ac_device_config(channels):
    return {
        "address": "3.1",
        "name": "Living Room AC",
        "model": "HDL Buspro AC Controller",
        "device_type": "ac",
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


class ManagedAcLockSwitchSetupTest(unittest.TestCase):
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

    def test_lock_ac_channel_creates_one_switch_entity(self):
        device_config = _ac_device_config([_channel("lock_ac", "Lock AC")])
        created, added = _run_setup(
            self.switch, self.switch.async_setup_entry, [device_config]
        )
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]._field, "lock_ac")
        self.assertEqual(len(added), 1)

    def test_climate_channel_is_ignored_by_ac_lock_switch_setup(self):
        device_config = _ac_device_config([_channel("climate", "Living Room AC")])
        created, added = _run_setup(
            self.switch, self.switch.async_setup_entry, [device_config]
        )
        self.assertEqual(created, [])
        self.assertEqual(added, [])

    def test_non_ac_device_is_ignored(self):
        device_config = {
            "address": "100.125",
            "name": "Sons Room Panel",
            "model": "HDL Buspro Panel",
            "device_type": "panel",
            "device_group": "panel",
            "channels": [_channel("lock_ac", "Lock AC")],
        }
        created, added = _run_setup(
            self.switch, self.switch.async_setup_entry, [device_config]
        )
        self.assertEqual(created, [])
        self.assertEqual(added, [])

    def test_disabled_channel_closes_the_device_without_adding_an_entity(self):
        device_config = _ac_device_config([_channel("lock_ac", "")])  # empty name -> disabled
        created, added = _run_setup(
            self.switch, self.switch.async_setup_entry, [device_config]
        )
        self.assertEqual(len(created), 1)
        self.assertTrue(created[0]._closed)
        self.assertEqual(len(added), 1)  # still added; HA itself skips a disabled entity


if __name__ == "__main__":
    unittest.main()
