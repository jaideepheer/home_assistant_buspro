"""Relay channel settings: which entities are created, and writes."""

import asyncio
import enum
import importlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

import homeassistant.const as ha_const  # noqa: E402

from custom_components.buspro.const import (  # noqa: E402
    CONF_MANAGED_DEVICES,
    DATA_BUSPRO_CONFIG,
)


class _HomeAssistantError(Exception):
    pass


class _Entity:
    async def async_added_to_hass(self):
        pass

    async def async_will_remove_from_hass(self):
        pass

    @property
    def name(self):
        return self._attr_name


def _stubs():
    components = types.ModuleType("homeassistant.components")
    components.__path__ = []
    number = types.ModuleType("homeassistant.components.number")
    number.NumberEntity = _Entity
    number.NumberMode = enum.Enum("NumberMode", "AUTO BOX SLIDER")
    switch = types.ModuleType("homeassistant.components.switch")
    switch.SwitchEntity = _Entity
    switch.PLATFORM_SCHEMA = MagicMock()
    exceptions = types.ModuleType("homeassistant.exceptions")
    exceptions.HomeAssistantError = _HomeAssistantError
    entity = types.ModuleType("homeassistant.helpers.entity")
    entity.generate_entity_id = lambda fmt, object_id, *a, **k: fmt.format(object_id)
    return {
        "homeassistant.components": components,
        "homeassistant.components.number": number,
        "homeassistant.components.switch": switch,
        "homeassistant.exceptions": exceptions,
        "homeassistant.helpers.entity": entity,
    }


class _Entry:
    entry_id = "e1"

    def __init__(self, devices):
        self.options = {CONF_MANAGED_DEVICES: devices}


def _device(address, model):
    return {"address": address, "name": f"Relay {address}", "model": model}


class RelaySettingsSetupTest(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(sys.modules, _stubs())
        patcher.start()
        self.addCleanup(patcher.stop)
        for attr, value in (
            ("EntityCategory", enum.Enum("EntityCategory", "CONFIG DIAGNOSTIC")),
            ("PERCENTAGE", "%"),
            ("UnitOfTime", types.SimpleNamespace(SECONDS="s")),
        ):
            if not hasattr(ha_const, attr):
                setattr(ha_const, attr, value)
                self.addCleanup(delattr, ha_const, attr)
        for name in ("number", "switch"):
            full = f"custom_components.buspro.{name}"
            sys.modules.pop(full, None)
            self.addCleanup(sys.modules.pop, full, None)
            setattr(self, name, importlib.import_module(full))

        self.settings = {}
        self.module = MagicMock(connected=True)

        def _get(address, channel_count, blocks=None):
            settings = MagicMock(channel_count=channel_count, blocks=blocks)
            settings.loaded.return_value = True
            settings.write = AsyncMock(return_value=True)
            self.settings[address] = settings
            return settings

        self.module.get_relay_settings.side_effect = _get
        self.hass = MagicMock()
        self.hass.data = {DATA_BUSPRO_CONFIG: {"entry_modules": {"e1": self.module}}}

    def _entities(self, devices, platform):
        added = []
        entry = _Entry(devices)
        with patch(
            "custom_components.buspro.helpers.entity.registry_device_definitions",
            return_value=[],
        ):
            if platform == "number":
                added.extend(
                    self.number._relay_settings_entities(self.module, self.hass, entry)
                )
            else:
                added.extend(
                    self.switch._relay_settings_switches(self.module, self.hass, entry)
                )
        return {entity._attr_unique_id: entity for entity in added}

    def test_only_configured_blocks_get_entities(self):
        devices = [
            _device("1.10", "HDL-MR0410.431"),  # ("on_delay", "protect_delay"), 4ch
        ]
        numbers = self._entities(devices, "number")
        switches = self._entities(devices, "switch")
        # 4 channels x (on_delay, protect_delay); no off_delay/stair/power_on_scene.
        self.assertEqual(len(numbers), 4 * 2)
        self.assertEqual(len(switches), 0)
        self.assertEqual(self.settings[(1, 10)].blocks, ("on_delay", "protect_delay"))
        self.assertIn("buspro-1.10-settings-on_delay_1", numbers)
        self.assertIn("buspro-1.10-settings-protect_delay_4", numbers)
        self.assertNotIn("buspro-1.10-settings-off_delay_1", numbers)

    def test_opt_in_blocks_add_numbers_and_switches(self):
        from custom_components.buspro.catalog import DEVICE_CATALOG
        from custom_components.buspro.catalog.model_spec import DeviceSpec

        test_spec = DeviceSpec(
            device_type="relay",
            channels=4,
            relay_settings=(
                "on_delay",
                "protect_delay",
                "off_delay",
                "stair",
                "power_on_scene",
            ),
        )
        with patch.dict(DEVICE_CATALOG, {"RELAY-TEST": test_spec}):
            devices = [_device("1.11", "RELAY-TEST")]
            numbers = self._entities(devices, "number")
            switches = self._entities(devices, "switch")
        # 4 channels x (on_delay, protect_delay, off_delay, off_protect_delay,
        # stair_runtime) + 1 module-scoped power_on_scene_id.
        self.assertEqual(len(numbers), 4 * 5 + 1)
        # 4 channels x stair_enable + 2 pairs x exclusion + 1 power_on_scene_enabled.
        self.assertEqual(len(switches), 4 + 2 + 1)
        self.assertIn("buspro-1.11-settings-off_protect_delay_2", numbers)
        self.assertIn("buspro-1.11-settings-stair_runtime_3", numbers)
        self.assertIn("buspro-1.11-settings-power_on_scene_id", numbers)
        self.assertIn("buspro-1.11-settings-stair_enable_1", switches)
        self.assertIn("buspro-1.11-settings-exclusion_2", switches)
        self.assertIn("buspro-1.11-settings-power_on_scene_enabled", switches)

    def test_number_write_scales_seconds_to_tenths(self):
        numbers = self._entities([_device("1.10", "HDL-MR0410.431")], "number")
        number = numbers["buspro-1.10-settings-on_delay_2"]
        self.assertEqual(number.name, "Channel 2 on delay")
        self.assertEqual(
            (number._attr_native_min_value, number._attr_native_max_value), (0, 25.0)
        )
        asyncio.run(number.async_set_native_value(2.5))
        settings = self.settings[(1, 10)]
        settings.write.assert_awaited_once_with("on_delay_2", 2.5)

    def test_number_reports_unconfirmed_write(self):
        numbers = self._entities([_device("1.10", "HDL-MR0410.431")], "number")
        settings = self.settings[(1, 10)]
        settings.write.return_value = False
        with self.assertRaises(_HomeAssistantError) as raised:
            asyncio.run(
                numbers["buspro-1.10-settings-protect_delay_1"].async_set_native_value(5)
            )
        self.assertIn("Relay did not confirm", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
