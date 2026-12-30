"""Regression tests for Buspro compound sensor protocol handling."""

import asyncio
import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parents[2]))

from pybuspro.core.telegram import Telegram  # noqa: E402
from pybuspro.devices.sensor import Sensor  # noqa: E402
from pybuspro.helpers.enums import OperateCode  # noqa: E402


class _Network:
    def __init__(self):
        self.telegrams = []

    async def send_telegram(self, telegram):
        self.telegrams.append(telegram)


class _Bus:
    def __init__(self, loop):
        self.loop = loop
        self.client_address = (200, 200)
        self.network_interface = _Network()
        self.callbacks = []

    def register_telegram_received_device_cb(self, callback, address, postfix=None):
        self.callbacks.append((callback, address, postfix))

    def unregister_telegram_received_device_cb(self, callback, address, postfix=None):
        self.callbacks.remove((callback, address, postfix))


class SensorProtocolTest(unittest.IsolatedAsyncioTestCase):
    async def test_standard_status_decodes_all_values(self):
        bus = _Bus(asyncio.get_running_loop())
        sensor = Sensor(bus, (2, 13))
        telegram = Telegram()
        telegram.operate_code = OperateCode.ReadSensorStatusResponse
        telegram.target_address = bus.client_address
        # payload[1] carries temperature as raw 0-80 -> -20 C-60 C (same -20
        # offset as the sensors-in-one frame): raw 23 -> 3 C.
        telegram.payload = [0xF8, 23, 0x01, 0x2C, 1, 0, 1, 0]

        sensor._telegram_received_cb(telegram)
        await asyncio.sleep(0)

        self.assertEqual(sensor.temperature, 3)
        self.assertEqual(sensor.brightness, 300)
        self.assertTrue(sensor.movement)
        self.assertTrue(sensor.dry_contact_1_is_on)
        self.assertFalse(sensor.dry_contact_2_is_on)
        sensor.close()

    async def test_standard_and_sensors_in_one_use_distinct_queries(self):
        loop = asyncio.get_running_loop()
        standard_bus = _Bus(loop)
        standard = Sensor(standard_bus, (2, 13))
        sensors_in_one_bus = _Bus(loop)
        sensors_in_one = Sensor(sensors_in_one_bus, (2, 14), device="sensors_in_one")

        await standard.read_sensor_status()
        await sensors_in_one.read_sensor_status()

        self.assertEqual(
            standard_bus.network_interface.telegrams[-1].operate_code,
            OperateCode.ReadSensorStatus,
        )
        self.assertEqual(
            sensors_in_one_bus.network_interface.telegrams[-1].operate_code,
            OperateCode.ReadSensorsInOneStatus,
        )
        standard.close()
        sensors_in_one.close()

    async def test_sensors_in_one_decodes_humidity_and_contacts(self):
        bus = _Bus(asyncio.get_running_loop())
        sensor = Sensor(bus, (2, 10), device="sensors_in_one")
        telegram = Telegram()
        telegram.operate_code = OperateCode.ReadSensorsInOneStatusResponse
        telegram.target_address = bus.client_address
        # payload[1] carries temperature with a +20 offset (41 -> 21 C).
        telegram.payload = [0xF8, 41, 0x00, 0x7B, 46, 0, 0, 1, 0, 1]

        sensor._telegram_received_cb(telegram)
        await asyncio.sleep(0)

        self.assertEqual(sensor.temperature, 21)
        self.assertEqual(sensor.brightness, 123)
        self.assertEqual(sensor.humidity, 46)
        self.assertTrue(sensor.movement)
        self.assertFalse(sensor.dry_contact_1_is_on)
        self.assertTrue(sensor.dry_contact_2_is_on)
        sensor.close()

    async def test_sensors_in_one_decodes_real_msp02_frame(self):
        """Regression for the captured HDL-MSP02.4C 0x1605 response.

        Real frame observed while polling 2/14 with ReadSensorsInOneStatus:
        temperature raw 49 -> 29 C (matches the device's 0xE3E5 broadcast),
        lux in payload[2..3], motion in payload[7], and 0xFF humidity because
        this model has no humidity sensor.
        """
        bus = _Bus(asyncio.get_running_loop())
        sensor = Sensor(bus, (2, 14), device="sensors_in_one")
        telegram = Telegram()
        telegram.operate_code = OperateCode.ReadSensorsInOneStatusResponse
        telegram.target_address = bus.client_address
        telegram.payload = [248, 49, 0, 6, 255, 255, 255, 1, 0, 0, 0, 0, 255]

        sensor._telegram_received_cb(telegram)
        await asyncio.sleep(0)

        self.assertEqual(sensor.temperature, 29)
        self.assertEqual(sensor.brightness, 6)
        self.assertIsNone(sensor.humidity)
        self.assertTrue(sensor.movement)
        sensor.close()

    async def test_lux_broadcast_opcode_is_a_no_op(self):
        """0xE441 ("ReadAnalogValueACK") is confirmed live to always echo
        that device's own temperature reading, never lux - it must not
        update brightness (see sensor/status.py's BroadcastLuminanceResponse
        handler and test_sensor_parsing.py's TestBroadcastLuminanceResponse
        for the full evidence)."""
        bus = _Bus(asyncio.get_running_loop())
        sensor = Sensor(bus, (2, 14), device="sensors_in_one")

        telegram = Telegram()
        telegram.operate_code = OperateCode.BroadcastLuminanceResponse
        telegram.target_address = None
        telegram.source_address = (2, 14)
        telegram.payload = [0, 1, 0, 51, 0, 0]

        sensor._telegram_received_cb(telegram)
        await asyncio.sleep(0)

        self.assertIsNone(sensor.brightness)
        sensor.close()

    async def test_motion_uv_switch_updates_movement_in_real_time(self):
        """UV#201 broadcast should update movement without waiting for the next poll."""
        bus = _Bus(asyncio.get_running_loop())
        sensor = Sensor(bus, (2, 14), device="sensors_in_one", motion_uv_switch=201)

        telegram = Telegram()
        telegram.operate_code = OperateCode.UniversalSwitchControlResponse
        telegram.target_address = None
        telegram.source_address = (2, 14)
        telegram.payload = [201, 1]  # switch 201, status ON

        sensor._telegram_received_cb(telegram)
        await asyncio.sleep(0)

        self.assertTrue(sensor.movement)

        telegram.payload = [201, 0]  # switch 201, status OFF
        sensor._telegram_received_cb(telegram)
        await asyncio.sleep(0)

        self.assertFalse(sensor.movement)
        sensor.close()


class _BusWithState(_Bus):
    def __init__(self, loop):
        super().__init__(loop)
        from pybuspro.bus_state import BusState

        self.bus_state = BusState()


class PerFieldFreshnessTest(unittest.IsolatedAsyncioTestCase):
    """Regression: a temperature-only broadcast must not make illuminance
    (or any other independent capability) look falsely fresh - the real
    bug behind "illuminance always shows a stale value"."""

    async def test_temperature_broadcast_does_not_confirm_illuminance(self):
        bus = _BusWithState(asyncio.get_running_loop())
        sensor = Sensor(bus, (2, 14), device="sensors_in_one")
        temp_id = f"{sensor.device_identifier}-temperature"
        lux_id = f"{sensor.device_identifier}-illuminance"

        telegram = Telegram()
        telegram.operate_code = OperateCode.BroadcastTemperatureResponse
        telegram.target_address = None
        telegram.source_address = (2, 14)
        telegram.payload = [1, 23]

        sensor._telegram_received_cb(telegram)
        await asyncio.sleep(0)

        self.assertTrue(bus.bus_state.is_confirmed_within(temp_id, 60))
        self.assertFalse(bus.bus_state.is_confirmed_within(lux_id, 60))
        sensor.close()

    async def test_joint_read_confirms_every_capability(self):
        """The real 0x1605 poll genuinely refreshes all 5 fields together -
        every one of their identifiers must be stamped, or the "one poll
        refreshes every sibling entity" optimization (sensor.py's own
        scan_interval comment) would silently stop working."""
        bus = _BusWithState(asyncio.get_running_loop())
        sensor = Sensor(bus, (2, 14), device="sensors_in_one")
        base = sensor.device_identifier

        telegram = Telegram()
        telegram.operate_code = OperateCode.ReadSensorsInOneStatusResponse
        telegram.target_address = bus.client_address
        telegram.source_address = (2, 14)
        telegram.payload = [0xF8, 49, 0, 28, 50, 0, 0, 1, 0, 0]

        sensor._telegram_received_cb(telegram)
        await asyncio.sleep(0)

        for field in ("temperature", "illuminance", "humidity", "motion", "dry_contact_1", "dry_contact_2"):
            self.assertTrue(
                bus.bus_state.is_confirmed_within(f"{base}-{field}", 60),
                f"{field} was not confirmed by the joint read",
            )
        sensor.close()


if __name__ == "__main__":
    unittest.main()
