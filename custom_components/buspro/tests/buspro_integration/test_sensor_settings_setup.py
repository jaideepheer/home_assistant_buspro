"""Multisensor configuration numbers: which entities are created, and writes."""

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


class _NumberEntity:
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
    number.NumberEntity = _NumberEntity
    number.NumberMode = enum.Enum("NumberMode", "AUTO BOX SLIDER")
    switch = types.ModuleType("homeassistant.components.switch")
    switch.SwitchEntity = _NumberEntity
    switch.PLATFORM_SCHEMA = MagicMock()
    entity = types.ModuleType("homeassistant.helpers.entity")
    entity.generate_entity_id = lambda fmt, object_id, *a, **k: fmt.format(object_id)
    exceptions = types.ModuleType("homeassistant.exceptions")
    exceptions.HomeAssistantError = _HomeAssistantError
    return {
        "homeassistant.components": components,
        "homeassistant.components.number": number,
        "homeassistant.components.switch": switch,
        "homeassistant.helpers.entity": entity,
        "homeassistant.exceptions": exceptions,
    }


class _Entry:
    entry_id = "e1"

    def __init__(self, devices):
        self.options = {CONF_MANAGED_DEVICES: devices}


def _device(address, model):
    return {"address": address, "name": f"Sensor {address}", "model": model}


class SensorSettingsSetupTest(unittest.TestCase):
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
        sys.modules.pop("custom_components.buspro.number", None)
        self.addCleanup(sys.modules.pop, "custom_components.buspro.number", None)
        self.number = importlib.import_module("custom_components.buspro.number")
        sys.modules.pop("custom_components.buspro.switch", None)
        self.addCleanup(sys.modules.pop, "custom_components.buspro.switch", None)
        self.switch = importlib.import_module("custom_components.buspro.switch")

        self.settings = {}
        self.module = MagicMock(connected=True)

        def _get(address, write_flag=0):
            settings = MagicMock(write_flag=write_flag)
            settings.loaded.return_value = True
            settings.write = AsyncMock(return_value=True)
            self.settings[address] = settings
            return settings

        self.module.get_sensor_settings.side_effect = _get
        self.hass = MagicMock()
        self.hass.data = {DATA_BUSPRO_CONFIG: {"entry_modules": {"e1": self.module}}}

    def _entities(self, devices, platform=None):
        added = []
        with patch(
            "custom_components.buspro.helpers.sensor_settings.registry_device_definitions",
            return_value=[],
        ):
            if platform is None:
                asyncio.run(
                    self.number.async_setup_entry(
                        self.hass, _Entry(devices), added.extend
                    )
                )
            else:
                added.extend(
                    self.switch._sensor_settings_switches(
                        self.module, self.hass, _Entry(devices)
                    )
                )
        return {entity._attr_unique_id: entity for entity in added}

    def test_entities_follow_model_capabilities(self):
        entities = self._entities(
            [
                _device("2.12", "HDL-MSP02.4C"),
                _device("2.10", "HDL-MSP07M.4C"),
                _device("2.13", "HDL-MS08M.4C"),
            ]
        )
        self.assertEqual(
            set(entities),
            {
                "buspro-2.12-settings-pir_sensitivity",
                "buspro-2.12-settings-temperature_compensation",
                "buspro-2.12-settings-illuminance_compensation",
                "buspro-2.12-settings-constant_lighting_lux",
                "buspro-2.12-settings-constant_lighting_cycle",
                "buspro-2.12-settings-constant_lighting_min_brightness",
                "buspro-2.12-settings-constant_lighting_kp",
                "buspro-2.12-settings-constant_lighting_ki",
                "buspro-2.13-settings-temperature_compensation_12in1",
                "buspro-2.13-settings-pir_sensitivity_12in1",
                "buspro-2.13-settings-relay_1_open_delay_12in1",
                "buspro-2.13-settings-relay_1_protect_time_12in1",
                "buspro-2.13-settings-relay_1_on_duration_12in1",
                "buspro-2.13-settings-relay_1_off_duration_12in1",
                "buspro-2.13-settings-relay_2_open_delay_12in1",
                "buspro-2.13-settings-relay_2_protect_time_12in1",
                "buspro-2.13-settings-relay_2_on_duration_12in1",
                "buspro-2.13-settings-relay_2_off_duration_12in1",
                "buspro-2.10-settings-pir_sensitivity",
                "buspro-2.10-settings-temperature_compensation",
                "buspro-2.10-settings-constant_lighting_lux",
                "buspro-2.10-settings-constant_lighting_cycle",
                "buspro-2.10-settings-constant_lighting_min_brightness",
                "buspro-2.10-settings-constant_lighting_kp",
                "buspro-2.10-settings-constant_lighting_ki",
            },
        )
        temp_02 = entities["buspro-2.12-settings-temperature_compensation"]
        temp_07 = entities["buspro-2.10-settings-temperature_compensation"]
        lux = entities["buspro-2.12-settings-illuminance_compensation"]
        pir_sensitivity_12in1 = entities["buspro-2.13-settings-pir_sensitivity_12in1"]
        self.assertEqual((temp_02._attr_native_min_value, temp_02._attr_native_max_value), (-5, 5))
        self.assertEqual((temp_07._attr_native_min_value, temp_07._attr_native_max_value), (-10, 10))
        self.assertEqual((lux._attr_native_min_value, lux._attr_native_max_value), (-100, 100))
        # frm12in1.cs's sbSensitivity1 HScrollBar: .Minimum=1 explicitly,
        # no .Maximum= line so it keeps WinForms' default of 100 - see
        # catalog/sensor.py's "HDL-MS08M.4C" entry.
        self.assertEqual(
            (
                pir_sensitivity_12in1._attr_native_min_value,
                pir_sensitivity_12in1._attr_native_max_value,
            ),
            (1, 100),
        )
        relay_1_open_delay = entities["buspro-2.13-settings-relay_1_open_delay_12in1"]
        relay_1_protect_time = entities["buspro-2.13-settings-relay_1_protect_time_12in1"]
        relay_2_on_duration = entities["buspro-2.13-settings-relay_2_on_duration_12in1"]
        self.assertEqual(
            (relay_1_open_delay._attr_native_min_value, relay_1_open_delay._attr_native_max_value),
            (0, 25.0),
        )
        self.assertEqual(relay_1_open_delay._attr_native_step, 0.1)
        # Only meaningful under 60 (frm12in1.cs:833) - see
        # catalog/sensor.py's "HDL-MS08M.4C" entry.
        self.assertEqual(
            (relay_1_protect_time._attr_native_min_value, relay_1_protect_time._attr_native_max_value),
            (0, 59),
        )
        self.assertEqual(
            (relay_2_on_duration._attr_native_min_value, relay_2_on_duration._attr_native_max_value),
            (0, 3600),
        )
        self.assertEqual(self.settings[(2, 12)].write_flag, 0x01)
        self.assertEqual(self.settings[(2, 10)].write_flag, 0x00)

    def test_set_value_writes_and_reports_failure(self):
        entity = self._entities([_device("2.12", "HDL-MSP02.4C")])[
            "buspro-2.12-settings-pir_sensitivity"
        ]
        settings = self.settings[(2, 12)]
        asyncio.run(entity.async_set_native_value(55.0))
        settings.write.assert_awaited_once_with("pir_sensitivity", 55)

        settings.write.return_value = False
        with self.assertRaises(_HomeAssistantError):
            asyncio.run(entity.async_set_native_value(60.0))

        cycle = self._entities([_device("2.10", "HDL-MSP07M.4C")])[
            "buspro-2.10-settings-constant_lighting_cycle"
        ]
        self.assertEqual(cycle._attr_native_step, 0.1)
        asyncio.run(cycle.async_set_native_value(0.5))
        self.settings[(2, 10)].write.assert_awaited_once_with(
            "constant_lighting_cycle", 0.5
        )

        settings.loaded.return_value = False
        self.assertFalse(entity.available)
        with self.assertRaises(_HomeAssistantError):
            asyncio.run(entity.async_set_native_value(60.0))


    def test_switches_follow_model_capabilities(self):
        entities = self._entities(
            [_device("2.12", "HDL-MSP02.4C"), _device("2.10", "HDL-MSP07M.4C")],
            platform="switch",
        )
        msp02 = {uid for uid in entities if uid.startswith("buspro-2.12-")}
        msp07m = {uid for uid in entities if uid.startswith("buspro-2.10-")}
        self.assertEqual(len(msp02), 9)
        self.assertEqual(len(msp07m), 12)
        self.assertIn("buspro-2.10-settings-constant_lighting", msp07m)
        self.assertNotIn("buspro-2.12-settings-dry_contact_1", msp02)
        self.assertNotIn("buspro-2.12-settings-status_led", msp02)
        self.assertIn("buspro-2.10-settings-status_led", msp07m)

        led = entities["buspro-2.10-settings-pir_led"]
        settings = self.settings[(2, 10)]
        asyncio.run(led.async_turn_off())
        settings.write.assert_awaited_once_with("pir_led", False)
        settings.write.return_value = False
        with self.assertRaises(_HomeAssistantError):
            asyncio.run(led.async_turn_on())

    def test_generic_multisensor_exposes_universal_switches(self):
        entities = self._entities(
            [_device("2.14", "HDL Buspro Multisensor")], platform="switch"
        )
        self.assertEqual(
            set(entities),
            {
                "buspro-2.14-settings-sensor_broadcast",
                "buspro-2.14-settings-pir_led",
                "buspro-2.14-settings-status_led",
                "buspro-2.14-settings-temperature_sensor",
                "buspro-2.14-settings-illuminance_sensor",
                "buspro-2.14-settings-pir_sensor",
                "buspro-2.14-settings-dry_contact_1",
                "buspro-2.14-settings-dry_contact_2",
            },
        )
        # uv_switch_1/uv_switch_2/logic_condition stay unexposed: no live
        # evidence (universal-switch usage, sensor-logic rules) confirms
        # this generic unit actually uses them, unlike the five enabled
        # above which match its independently live-confirmed capabilities.
        self.assertNotIn("buspro-2.14-settings-uv_switch_1", entities)
        self.assertNotIn("buspro-2.14-settings-uv_switch_2", entities)
        self.assertNotIn("buspro-2.14-settings-logic_condition", entities)

        pir = entities["buspro-2.14-settings-pir_sensor"]
        settings = self.settings[(2, 14)]
        asyncio.run(pir.async_turn_off())
        settings.write.assert_awaited_once_with("pir_sensor", False)

    def test_ms08m_12in1_enable_switches_follow_model_capabilities(self):
        entities = self._entities(
            [_device("2.13", "HDL-MS08M.4C")], platform="switch"
        )
        self.assertEqual(
            set(entities),
            {
                "buspro-2.13-settings-temperature_sensor_12in1",
                "buspro-2.13-settings-illuminance_sensor_12in1",
                "buspro-2.13-settings-pir_sensor_12in1",
                # pir_led/status_led/sensor_broadcast: shared opcodes with
                # the sensors_in_one family, live-confirmed working on
                # this exact model (see catalog/sensor.py's comment).
                "buspro-2.13-settings-pir_led",
                "buspro-2.13-settings-status_led",
                "buspro-2.13-settings-sensor_broadcast",
                # relay_1_mode_12in1/relay_2_mode_12in1: the module's own
                # 2 built-in relay/timer-cycle channels, see
                # RELAY_1_SETUP_12IN1_BLOCK's module-docstring entry in
                # pybuspro/devices/sensor/settings.py.
                "buspro-2.13-settings-relay_1_mode_12in1",
                "buspro-2.13-settings-relay_2_mode_12in1",
            },
        )
        # ultrasonic/dry contact/UV switch/logic condition stay unexposed:
        # this model's own ``capabilities`` tuple only confirms
        # temperature/illuminance/motion, same conservative rule as the
        # generic multisensor test above.
        self.assertNotIn("buspro-2.13-settings-ultrasonic_sensor_12in1", entities)
        self.assertNotIn("buspro-2.13-settings-dry_contact_1_12in1", entities)

        pir = entities["buspro-2.13-settings-pir_sensor_12in1"]
        settings = self.settings[(2, 13)]
        asyncio.run(pir.async_turn_on())
        settings.write.assert_awaited_once_with("pir_sensor_12in1", True)

        settings.write.reset_mock()
        relay_1_mode = entities["buspro-2.13-settings-relay_1_mode_12in1"]
        asyncio.run(relay_1_mode.async_turn_on())
        settings.write.assert_awaited_once_with("relay_1_mode_12in1", True)

    def test_poll_interval_number_names_differ_per_channel(self):
        # A device with more than one pollable channel (illuminance and
        # motion both opt into the active-poll fallback) must not create
        # two entities both named the plain "Poll interval" - confirmed
        # live this session that HA then shows them identically and a
        # user can't tell which is which.
        illuminance = self.number.BusproPollIntervalNumber(
            MagicMock(), "u1", {}, self.module, name="Illuminance poll interval"
        )
        motion = self.number.BusproPollIntervalNumber(
            MagicMock(), "u2", {}, self.module, name="Motion poll interval"
        )
        self.assertNotEqual(illuminance._attr_name, motion._attr_name)
        self.assertEqual(illuminance._attr_name, "Illuminance poll interval")
        self.assertEqual(motion._attr_name, "Motion poll interval")

    def test_poll_interval_number_defaults_to_the_plain_name(self):
        # Backward compatible default for any other caller that doesn't
        # pass name= - matches this entity's original, single-channel use.
        entity = self.number.BusproPollIntervalNumber(
            MagicMock(), "u3", {}, self.module
        )
        self.assertEqual(entity._attr_name, "Poll interval")


if __name__ == "__main__":
    unittest.main()
