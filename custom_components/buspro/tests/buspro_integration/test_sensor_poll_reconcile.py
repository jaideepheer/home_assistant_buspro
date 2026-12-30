"""BusproSensor/BusproBinarySensor must poll through the same shared,
user-configurable reconcile mechanism every other entity type uses
(BusproDeviceEntity._reconcile_interval/_schedule_polling), not through
Home Assistant's own should_poll + a hardcoded platform SCAN_INTERVAL -
and each multisensor capability that shares one Sensor object with
siblings must track its own field's freshness so one field's frequent
updates can never starve another's poll (see
pybuspro/devices/sensor/status.py's per-field ``_mark_updated`` and
entity.py's ``_reconcile_identifier``).
"""

import enum
import sys
import types
import unittest
from datetime import timedelta
from unittest.mock import MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

import homeassistant.const as ha_const  # noqa: E402


def _install_platform_stubs():
    """The minimal homeassistant.components.{sensor,binary_sensor} surface
    sensor.py/binary_sensor.py (and the platform modules they pull in for
    diagnostics/settings entities) need at import time."""

    def mk(name):
        module = types.ModuleType(name)
        sys.modules[name] = module
        return module

    components = mk("homeassistant.components")
    components.__path__ = []

    sensor_mod = mk("homeassistant.components.sensor")

    class SensorEntity:  # pragma: no cover - stub
        async def async_added_to_hass(self):
            pass

        async def async_will_remove_from_hass(self):
            pass

    sensor_mod.SensorEntity = SensorEntity
    sensor_mod.SensorStateClass = enum.Enum("SensorStateClass", "MEASUREMENT")
    sensor_mod.SensorDeviceClass = enum.Enum(
        "SensorDeviceClass", "TEMPERATURE ILLUMINANCE HUMIDITY"
    )
    sensor_mod.PLATFORM_SCHEMA = MagicMock()

    binary_sensor_mod = mk("homeassistant.components.binary_sensor")

    class BinarySensorEntity:  # pragma: no cover - stub
        async def async_added_to_hass(self):
            pass

        async def async_will_remove_from_hass(self):
            pass

    binary_sensor_mod.BinarySensorEntity = BinarySensorEntity
    binary_sensor_mod.BinarySensorDeviceClass = enum.Enum(
        "BinarySensorDeviceClass", "MOTION CONNECTIVITY"
    )
    binary_sensor_mod.PLATFORM_SCHEMA = MagicMock()

    entity_mod = mk("homeassistant.helpers.entity")
    entity_mod.generate_entity_id = lambda fmt, object_id, *a, **k: fmt.format(object_id)

    exceptions_mod = mk("homeassistant.exceptions")

    class HomeAssistantError(Exception):  # pragma: no cover - stub
        pass

    exceptions_mod.HomeAssistantError = HomeAssistantError

    for attr, value in (
        ("ILLUMINANCE", "illuminance"),
        ("TEMPERATURE", "temperature"),
        ("EntityCategory", enum.Enum("EntityCategory", "CONFIG DIAGNOSTIC")),
        ("PERCENTAGE", "%"),
    ):
        if not hasattr(ha_const, attr):
            setattr(ha_const, attr, value)


_install_platform_stubs()

from custom_components.buspro import sensor as sensor_platform  # noqa: E402
from custom_components.buspro import binary_sensor as binary_sensor_platform  # noqa: E402
from custom_components.buspro.const import (  # noqa: E402
    CONF_DRY_CONTACT,
    CONF_DRY_CONTACT_1,
    CONF_DRY_CONTACT_2,
    CONF_MOTION,
    CONF_SINGLE_CHANNEL,
    CONF_UNIVERSAL_SWITCH,
    DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS,
)

from custom_components.buspro.poll_interval import PollIntervalOverride  # noqa: E402

BusproSensor = sensor_platform.BusproSensor
BusproBinarySensor = binary_sensor_platform.BusproBinarySensor


class _FakeEvent:
    """Deterministic stand-in for homeassistant.helpers.event - records
    registrations instead of scheduling real timers (mirrors
    test_entity_reconcile_polling.py's own copy of this helper)."""

    def async_call_later(self, hass, delay, action):
        return lambda: None

    def async_track_time_interval(self, hass, action, interval):
        return lambda: None


class _FakeDevice:
    def __init__(self, identifier="1.2-None-None-None"):
        self._identifier = identifier
        self.read_sensor_status_calls = 0

    @property
    def device_address(self):
        return (1, 2)

    @property
    def device_identifier(self):
        return self._identifier

    async def read_sensor_status(self):
        self.read_sensor_status_calls += 1

    def register_device_updated_cb(self, cb):
        pass

    def unregister_device_updated_cb(self, cb):
        pass


def _module_with_interval(seconds):
    module = type("Module", (), {})()
    module.state_reconcile_interval = timedelta(seconds=seconds)
    return module


class BusproSensorPollTest(unittest.TestCase):
    """The illuminance-style active-poll fallback follows the shared,
    user-configurable reconcile interval, not a hidden platform constant."""

    def _sensor(self, sensor_type, needs_poll, module=None):
        return BusproSensor(
            hass=MagicMock(),
            device=_FakeDevice(),
            sensor_type=sensor_type,
            needs_poll=needs_poll,
            offset="0",
            object_id="test",
            device_info="stub",
            module=module,
        )

    def test_push_only_capability_never_schedules_a_poll(self):
        entity = self._sensor(
            ha_const.TEMPERATURE, needs_poll=False, module=_module_with_interval(99)
        )
        self.assertIsNone(entity._polling_interval)
        self.assertFalse(entity.should_poll)

    def test_polled_capability_uses_the_configured_reconcile_interval(self):
        entity = self._sensor(
            ha_const.ILLUMINANCE, needs_poll=True, module=_module_with_interval(77)
        )
        self.assertEqual(entity._polling_interval, timedelta(seconds=77))
        # Polling is driven by BusproDeviceEntity's own timer, never by
        # Home Assistant's should_poll/SCAN_INTERVAL mechanism.
        self.assertFalse(entity.should_poll)

    def test_polled_capability_falls_back_to_the_default_without_a_module(self):
        entity = self._sensor(ha_const.ILLUMINANCE, needs_poll=True, module=None)
        self.assertEqual(
            entity._polling_interval,
            timedelta(seconds=DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS),
        )

    def test_reconcile_identifier_is_specific_to_this_capability(self):
        temperature = self._sensor(ha_const.TEMPERATURE, needs_poll=False)
        illuminance = self._sensor(ha_const.ILLUMINANCE, needs_poll=True)
        self.assertEqual(
            temperature._reconcile_identifier,
            f"{temperature._device.device_identifier}-{ha_const.TEMPERATURE}",
        )
        self.assertEqual(
            illuminance._reconcile_identifier,
            f"{illuminance._device.device_identifier}-{ha_const.ILLUMINANCE}",
        )
        # Sharing one Sensor object must never collapse to one identifier.
        self.assertNotEqual(
            temperature._reconcile_identifier, illuminance._reconcile_identifier
        )

    def test_async_update_accepts_the_timer_callbacks_extra_argument(self):
        import asyncio

        entity = self._sensor(ha_const.ILLUMINANCE, needs_poll=True)
        # async_track_time_interval's recurring callback (via
        # BusproDeviceEntity._schedule_polling's _reconcile_if_stale) is
        # invoked with a "now" argument; async_update must not reject it.
        asyncio.run(entity.async_update(object()))
        self.assertEqual(entity._device.read_sensor_status_calls, 1)


class BusproBinarySensorPollTest(unittest.TestCase):
    """Same fix for motion/dry-contact; motion/dry_contact_1/dry_contact_2
    additionally need their own per-field identifier because they share
    one Sensor object with a multisensor's temperature/illuminance/
    humidity channels, the same way BusproSensor's capabilities do."""

    def _binary_sensor(self, sensor_type, needs_poll=False, module=None):
        return BusproBinarySensor(
            hass=MagicMock(),
            device=_FakeDevice(),
            sensor_type=sensor_type,
            device_class=None,
            needs_poll=needs_poll,
            object_id="test",
            device_info="stub",
            module=module,
        )

    def test_polled_capability_uses_the_configured_reconcile_interval(self):
        entity = self._binary_sensor(
            CONF_MOTION, needs_poll=True, module=_module_with_interval(55)
        )
        self.assertEqual(entity._polling_interval, timedelta(seconds=55))
        self.assertFalse(entity.should_poll)

    def test_push_only_capability_never_schedules_a_poll(self):
        entity = self._binary_sensor(CONF_MOTION, needs_poll=False)
        self.assertIsNone(entity._polling_interval)

    def test_multisensor_shared_fields_get_their_own_identifier(self):
        for sensor_type in (CONF_MOTION, CONF_DRY_CONTACT_1, CONF_DRY_CONTACT_2):
            entity = self._binary_sensor(sensor_type)
            self.assertEqual(
                entity._reconcile_identifier,
                f"{entity._device.device_identifier}-{sensor_type}",
            )

    def test_standalone_capabilities_keep_the_whole_device_identifier(self):
        # _mark_updated() with no arguments (status.py) stamps only the
        # bare device identifier for these - a suffixed identifier here
        # would never match, forcing every reconcile cycle to poll even
        # when a push already confirmed the value moments ago.
        for sensor_type in (CONF_UNIVERSAL_SWITCH, CONF_SINGLE_CHANNEL, CONF_DRY_CONTACT):
            entity = self._binary_sensor(sensor_type)
            self.assertEqual(
                entity._reconcile_identifier, entity._device.device_identifier
            )

    def test_async_update_accepts_the_timer_callbacks_extra_argument(self):
        import asyncio

        entity = self._binary_sensor(CONF_MOTION, needs_poll=True)
        asyncio.run(entity.async_update(object()))
        self.assertEqual(entity._device.read_sensor_status_calls, 1)


class PollIntervalOverrideWiringTest(unittest.IsolatedAsyncioTestCase):
    """poll_interval_override (see poll_interval.py and number.py's
    BusproPollIntervalNumber) must win over the module's configured
    interval, and a live edit must reschedule the already-running timer -
    for both BusproSensor (illuminance) and BusproBinarySensor (motion),
    the two capabilities that opt into this active-poll fallback. Neither
    had end-to-end coverage before (only PollIntervalOverride's own
    standalone unit tests in tests/buspro_protocol/test_poll_interval.py
    existed) - this closes that gap for binary_sensor.py's new motion
    wiring and, since it costs nothing extra, for sensor.py's existing
    illuminance wiring too."""

    def setUp(self):
        patcher1 = patch.dict(
            sys.modules, {"homeassistant.helpers.event": _FakeEvent()}
        )
        patcher2 = patch(
            "custom_components.buspro.entity.attach_entity_to_physical_device"
        )
        patcher1.start()
        patcher2.start()
        self.addCleanup(patcher1.stop)
        self.addCleanup(patcher2.stop)

    async def test_sensor_override_wins_over_the_configured_interval(self):
        override = PollIntervalOverride(10)
        entity = BusproSensor(
            hass=MagicMock(),
            device=_FakeDevice(),
            sensor_type=ha_const.ILLUMINANCE,
            needs_poll=True,
            offset="0",
            object_id="test",
            device_info="stub",
            module=_module_with_interval(99),
            poll_interval_override=override,
        )
        self.assertEqual(entity._polling_interval, timedelta(seconds=10))

    async def test_sensor_live_edit_reschedules_the_running_timer(self):
        override = PollIntervalOverride(10)
        entity = BusproSensor(
            hass=MagicMock(),
            device=_FakeDevice(),
            sensor_type=ha_const.ILLUMINANCE,
            needs_poll=True,
            offset="0",
            object_id="test",
            device_info="stub",
            module=_module_with_interval(99),
            poll_interval_override=override,
        )
        await entity.async_added_to_hass()
        override.set(5)
        self.assertEqual(entity._polling_interval, timedelta(seconds=5))

    async def test_sensor_removal_stops_listening_to_the_override(self):
        override = PollIntervalOverride(10)
        entity = BusproSensor(
            hass=MagicMock(),
            device=_FakeDevice(),
            sensor_type=ha_const.ILLUMINANCE,
            needs_poll=True,
            offset="0",
            object_id="test",
            device_info="stub",
            module=_module_with_interval(99),
            poll_interval_override=override,
        )
        await entity.async_added_to_hass()
        await entity.async_will_remove_from_hass()
        override.set(5)
        # Removed: a later edit must not reach an entity that's gone.
        self.assertEqual(entity._polling_interval, timedelta(seconds=10))

    async def test_binary_sensor_override_wins_over_the_configured_interval(self):
        override = PollIntervalOverride(10)
        entity = BusproBinarySensor(
            hass=MagicMock(),
            device=_FakeDevice(),
            sensor_type=CONF_MOTION,
            device_class=None,
            needs_poll=True,
            object_id="test",
            device_info="stub",
            module=_module_with_interval(99),
            poll_interval_override=override,
        )
        self.assertEqual(entity._polling_interval, timedelta(seconds=10))

    async def test_binary_sensor_live_edit_reschedules_the_running_timer(self):
        override = PollIntervalOverride(10)
        entity = BusproBinarySensor(
            hass=MagicMock(),
            device=_FakeDevice(),
            sensor_type=CONF_MOTION,
            device_class=None,
            needs_poll=True,
            object_id="test",
            device_info="stub",
            module=_module_with_interval(99),
            poll_interval_override=override,
        )
        await entity.async_added_to_hass()
        override.set(1)
        self.assertEqual(entity._polling_interval, timedelta(seconds=1))

    async def test_binary_sensor_removal_stops_listening_to_the_override(self):
        override = PollIntervalOverride(10)
        entity = BusproBinarySensor(
            hass=MagicMock(),
            device=_FakeDevice(),
            sensor_type=CONF_MOTION,
            device_class=None,
            needs_poll=True,
            object_id="test",
            device_info="stub",
            module=_module_with_interval(99),
            poll_interval_override=override,
        )
        await entity.async_added_to_hass()
        await entity.async_will_remove_from_hass()
        override.set(1)
        self.assertEqual(entity._polling_interval, timedelta(seconds=10))


if __name__ == "__main__":
    unittest.main()
