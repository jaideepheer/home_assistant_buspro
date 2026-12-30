"""Curtain/cover channel settings: which entities are created, and writes."""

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
    DEVICE_TYPE_COVER,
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
    text = types.ModuleType("homeassistant.components.text")
    text.TextEntity = _Entity
    text.TextMode = enum.Enum("TextMode", "TEXT PASSWORD")
    entity = types.ModuleType("homeassistant.helpers.entity")
    entity.generate_entity_id = lambda fmt, object_id, *a, **k: fmt.format(object_id)
    exceptions = types.ModuleType("homeassistant.exceptions")
    exceptions.HomeAssistantError = _HomeAssistantError
    return {
        "homeassistant.components": components,
        "homeassistant.components.number": number,
        "homeassistant.components.text": text,
        "homeassistant.helpers.entity": entity,
        "homeassistant.exceptions": exceptions,
    }


class _Entry:
    entry_id = "e1"

    def __init__(self, devices):
        self.options = {CONF_MANAGED_DEVICES: devices}


def _device(address, model, channels, device_type=DEVICE_TYPE_COVER):
    return {
        "address": address,
        "name": f"Cover {address}",
        "model": model,
        "device_type": device_type,
        "channel_count": channels,
        "channels": [{}] * channels,
    }


class CoverSettingsSetupTest(unittest.TestCase):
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
        for name in ("number", "text"):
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

        self.module.get_cover_settings.side_effect = _get
        self.hass = MagicMock()
        self.hass.data = {DATA_BUSPRO_CONFIG: {"entry_modules": {"e1": self.module}}}

    def _entities(self, devices, platform):
        entry = _Entry(devices)
        if platform == "number":
            added = self.number._cover_settings_entities(self.module, self.hass, entry)
        else:
            added = self.text.cover_remark_text_entities(self.module, self.hass, entry)
        return {entity._attr_unique_id: entity for entity in added}

    def test_only_curtain_settings_models_get_entities(self):
        devices = [
            _device("1.10", "HDL-MW02.431", 2),  # fixed 2 channels
            _device(
                "1.11",
                "HDL Buspro Variable-speed Fan Output",
                1,
                device_type="fan",
            ),  # not a cover
        ]
        numbers = self._entities(devices, "number")
        texts = self._entities(devices, "text")
        # 2 channels x (run_time, on_delay, off_delay) numbers, 2 remark texts.
        self.assertEqual(len(numbers), 2 * 3)
        self.assertEqual(len(texts), 2)
        self.assertEqual(len(self.settings), 1)
        self.assertEqual(
            self.settings[(1, 10)].blocks, ("run_time", "on_delay", "off_delay", "remark")
        )
        self.assertIn("buspro-1.10-settings-run_time_1", numbers)
        self.assertIn("buspro-1.10-settings-on_delay_2", numbers)
        self.assertIn("buspro-1.10-settings-off_delay_2", numbers)
        self.assertIn("buspro-1.10-settings-remark_1", texts)

    def test_number_name_and_range(self):
        numbers = self._entities([_device("1.10", "HDL-MW02.431", 2)], "number")
        number = numbers["buspro-1.10-settings-run_time_2"]
        self.assertEqual(number.name, "Channel 2 run time")
        self.assertEqual(
            (number._attr_native_min_value, number._attr_native_max_value), (0, 65535)
        )

    def test_number_writes_seconds(self):
        numbers = self._entities([_device("1.10", "HDL-MW02.431", 2)], "number")
        asyncio.run(numbers["buspro-1.10-settings-on_delay_1"].async_set_native_value(5.0))
        self.settings[(1, 10)].write.assert_awaited_once_with("on_delay_1", 5)

    def test_number_reports_unconfirmed_write(self):
        numbers = self._entities([_device("1.10", "HDL-MW02.431", 2)], "number")
        self.settings[(1, 10)].write.return_value = False
        with self.assertRaises(_HomeAssistantError) as raised:
            asyncio.run(
                numbers["buspro-1.10-settings-run_time_1"].async_set_native_value(10)
            )
        self.assertIn("Curtain did not confirm", str(raised.exception))

    def test_remark_text_name_and_writes(self):
        texts = self._entities([_device("1.10", "HDL-MW02.431", 2)], "text")
        text = texts["buspro-1.10-settings-remark_1"]
        self.assertEqual(text.name, "Channel 1 name")
        asyncio.run(text.async_set_value("Living Room"))
        self.settings[(1, 10)].write.assert_awaited_once_with(
            "remark_1", "Living Room"
        )

    def test_remark_text_reports_unconfirmed_write(self):
        texts = self._entities([_device("1.10", "HDL-MW02.431", 2)], "text")
        self.settings[(1, 10)].write.return_value = False
        with self.assertRaises(_HomeAssistantError) as raised:
            asyncio.run(texts["buspro-1.10-settings-remark_2"].async_set_value("Office"))
        self.assertIn("did not confirm", str(raised.exception))

    def test_configurable_channel_count_is_respected(self):
        # HDL-MWM45.431 is configurable_channels; only the configured count
        # (not the catalog's 64-channel upper bound) gets entities.
        numbers = self._entities(
            [_device("1.20", "HDL-MWM45.431", 4)], "number"
        )
        self.assertEqual(len(numbers), 4 * 3)
        self.assertEqual(self.settings[(1, 20)].channel_count, 4)


if __name__ == "__main__":
    unittest.main()
