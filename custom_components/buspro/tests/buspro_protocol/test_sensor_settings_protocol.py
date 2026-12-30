"""Multisensor configuration block (0x1600-0x1603).

Byte strings below are taken verbatim from HDL Buspro Setup Tool captures on
HDL-MSP02.4C (2.12, write flag 0x01) and HDL-MSP07M.4C (2.10/2.11, flag 0x00).
"""

import asyncio
import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parents[2]))

from pybuspro.core.telegram import Telegram  # noqa: E402
from pybuspro.devices.sensor import (  # noqa: E402
    CONSTANT_LIGHTING,
    CONSTANT_LIGHTING_CYCLE,
    CONSTANT_LIGHTING_KI,
    CONSTANT_LIGHTING_KP,
    CONSTANT_LIGHTING_LUX,
    CONSTANT_LIGHTING_MIN_BRIGHTNESS,
    DRY_CONTACT_1,
    ILLUMINANCE_COMPENSATION,
    LOGIC_CONDITION,
    PIR_LED,
    PIR_SENSITIVITY_12IN1,
    PIR_SENSOR,
    PIR_SENSOR_12IN1,
    RELAY_1_MODE,
    RELAY_1_OFF_DURATION,
    RELAY_1_ON_DURATION,
    RELAY_1_OPEN_DELAY,
    RELAY_1_PROTECT_TIME,
    RELAY_2_MODE,
    RELAY_2_OPEN_DELAY,
    SENSOR_BROADCAST,
    STATUS_LED,
    TEMPERATURE_SENSOR,
    TEMPERATURE_SENSOR_12IN1,
    UV_SWITCH_1,
    UV_SWITCH_2,
    PIR_SENSITIVITY,
    SensorSettings,
    TEMPERATURE_COMPENSATION,
    TEMPERATURE_COMPENSATION_12IN1,
    decode_sign_magnitude,
    encode_sign_magnitude,
)
from pybuspro.helpers.enums import OperateCode  # noqa: E402

MSP02 = (2, 12)
MSP02_READ = [0xF8, 0, 0, 0, 0, 0, 0, 2, 3, 0, 0, 0, 0, 0x34, 0]
MSP07M = (2, 10)
MSP07M_READ = [0xF8, 0, 0, 0, 0, 0, 0, 2, 1, 0, 0, 0, 0, 0x50, 0]


class _Network:
    def __init__(self):
        self.telegrams = []

    async def send_telegram(self, telegram):
        self.telegrams.append(telegram)


class _Bus:
    def __init__(self):
        self.client_address = (200, 200)
        self.network_interface = _Network()
        self.callbacks = []

    def register_telegram_received_device_cb(self, callback, address, postfix=None):
        self.callbacks.append((callback, address, postfix))

    def unregister_telegram_received_device_cb(self, callback, address, postfix=None):
        self.callbacks.remove((callback, address, postfix))


def _telegram(operate_code, payload, source):
    telegram = Telegram()
    telegram.operate_code = operate_code
    telegram.source_address = source
    telegram.target_address = (200, 200)
    telegram.payload = payload
    return telegram


class SignMagnitudeTest(unittest.TestCase):
    def test_round_trip(self):
        # 0x84 == -4 C and 0x64 == +100 lx were observed on the bus.
        self.assertEqual(decode_sign_magnitude(0x84), -4)
        self.assertEqual(decode_sign_magnitude(0x64), 100)
        self.assertEqual(encode_sign_magnitude(-4), 0x84)
        self.assertEqual(encode_sign_magnitude(5), 0x05)
        self.assertEqual(encode_sign_magnitude(0), 0)
        for value in range(-100, 101):
            self.assertEqual(decode_sign_magnitude(encode_sign_magnitude(value)), value)

    def test_out_of_range(self):
        with self.assertRaises(ValueError):
            encode_sign_magnitude(128)


class SensorSettingsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bus = _Bus()

    def _settings(self, address, flag):
        settings = SensorSettings(self.bus, address, write_flag=flag)
        self.addCleanup(settings.close)
        return settings

    async def test_read_response_decodes_values(self):
        settings = self._settings(MSP02, 0x01)
        block = list(MSP02_READ)
        block[1] = 0x85  # -5 C
        block[2] = 0x64  # +100 lx
        settings._telegram_received_cb(
            _telegram(OperateCode.ReadSensorSettingsResponse, block, MSP02)
        )
        self.assertTrue(settings.loaded(PIR_SENSITIVITY))
        self.assertEqual(settings.value(TEMPERATURE_COMPENSATION), -5)
        self.assertEqual(settings.value(ILLUMINANCE_COMPENSATION), 100)
        self.assertEqual(settings.value(PIR_SENSITIVITY), 52)

    async def test_ignores_other_sources_and_failures(self):
        settings = self._settings(MSP02, 0x01)
        settings._telegram_received_cb(
            _telegram(OperateCode.ReadSensorSettingsResponse, MSP02_READ, (2, 99))
        )
        settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensorSettingsResponse, [0xF5] + MSP02_READ[1:], MSP02
            )
        )
        settings._telegram_received_cb(
            _telegram(OperateCode.ReadSensorSettingsResponse, MSP02_READ[:5], MSP02)
        )
        self.assertFalse(settings.loaded(PIR_SENSITIVITY))
        self.assertIsNone(settings.value(PIR_SENSITIVITY))

    async def test_write_payloads_match_setup_tool(self):
        msp02 = self._settings(MSP02, 0x01)
        msp02._telegram_received_cb(
            _telegram(OperateCode.ReadSensorSettingsResponse, MSP02_READ, MSP02)
        )
        tail = [0, 0, 0, 0, 0, 2, 5, 2, 2, 2, 0]
        self.assertEqual(
            msp02.build_write_payload(PIR_SENSITIVITY, 55), [0] + tail + [0x37, 0x01]
        )
        self.assertEqual(
            msp02.build_write_payload(TEMPERATURE_COMPENSATION, 5),
            [0x05] + tail + [0x34, 0x01],
        )
        self.assertEqual(
            msp02.build_write_payload(ILLUMINANCE_COMPENSATION, 100),
            [0x00, 0x64] + tail[1:] + [0x34, 0x01],
        )

        msp07m = self._settings(MSP07M, 0x00)
        msp07m._telegram_received_cb(
            _telegram(OperateCode.ReadSensorSettingsResponse, MSP07M_READ, MSP07M)
        )
        self.assertEqual(
            msp07m.build_write_payload(TEMPERATURE_COMPENSATION, -4),
            [0x84] + tail + [0x50, 0x00],
        )

    async def test_write_waits_for_ack_and_rereads(self):
        settings = self._settings(MSP02, 0x01)
        settings._telegram_received_cb(
            _telegram(OperateCode.ReadSensorSettingsResponse, MSP02_READ, MSP02)
        )
        updates = []

        async def _updated(_device):
            updates.append(settings.value(PIR_SENSITIVITY))

        settings.register_device_updated_cb(_updated)

        async def _ack():
            await asyncio.sleep(0)
            settings._telegram_received_cb(
                _telegram(OperateCode.WriteSensorSettingsResponse, [0xF8], MSP02)
            )

        ack = asyncio.ensure_future(_ack())
        self.assertTrue(await settings.write(PIR_SENSITIVITY, 55))
        await ack
        await asyncio.sleep(0)
        await asyncio.sleep(0)

        codes = [t.operate_code for t in self.bus.network_interface.telegrams]
        self.assertEqual(
            codes, [OperateCode.WriteSensorSettings, OperateCode.ReadSensorSettings]
        )
        self.assertEqual(settings.value(PIR_SENSITIVITY), 55)
        self.assertIn(55, updates)

    async def test_write_failure_keeps_value(self):
        settings = self._settings(MSP02, 0x01)
        settings._telegram_received_cb(
            _telegram(OperateCode.ReadSensorSettingsResponse, MSP02_READ, MSP02)
        )

        async def _nack():
            await asyncio.sleep(0)
            settings._telegram_received_cb(
                _telegram(OperateCode.WriteSensorSettingsResponse, [0xF5], MSP02)
            )

        nack = asyncio.ensure_future(_nack())
        self.assertFalse(await settings.write(PIR_SENSITIVITY, 55))
        await nack
        self.assertEqual(settings.value(PIR_SENSITIVITY), 52)

    async def test_write_before_read_and_out_of_range(self):
        settings = self._settings(MSP02, 0x01)
        with self.assertRaises(RuntimeError):
            settings.build_write_payload(PIR_SENSITIVITY, 50)
        settings._telegram_received_cb(
            _telegram(OperateCode.ReadSensorSettingsResponse, MSP02_READ, MSP02)
        )
        with self.assertRaises(ValueError):
            settings.build_write_payload(PIR_SENSITIVITY, 101)

    async def test_setup_tool_write_ack_triggers_reread(self):
        settings = self._settings(MSP02, 0x01)
        settings._telegram_received_cb(
            _telegram(OperateCode.WriteSensorSettingsResponse, [0xF8], MSP02)
        )
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(
            self.bus.network_interface.telegrams[-1].operate_code,
            OperateCode.ReadSensorSettings,
        )



# 2.11 (HDL-MSP07M.4C) reads, matching its Setup Tool page: temperature,
# brightness, PIR, UV switch 1 and logic enabled; dry contacts, UV switch 2
# and both LEDs disabled. 11 data bytes (indices 0..10), not 12 - see
# ENABLE_BLOCK's own comment for why.
MSP07M_ENABLE_READ = [0xF8, 1, 1, 0, 0, 0, 1, 0, 0, 1, 0, 1]
MSP07M_INDICATOR_READ = [0xF8, 2, 0, 0]
# 2.10 baseline as written by the Setup Tool, and its single-option writes.
MSP07M_ENABLE = [1, 1, 0, 0, 0, 1, 1, 1, 1, 0, 1]


class SensorOptionsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bus = _Bus()
        self.settings = SensorSettings(self.bus, MSP07M)
        self.addCleanup(self.settings.close)

    def _receive(self, operate_code, payload):
        self.settings._telegram_received_cb(_telegram(operate_code, payload, MSP07M))

    async def test_enable_block_accepts_live_captured_11_byte_response(self):
        """Real responses captured live from Kitchen (100.115) and Entrance
        (100.225) were both exactly 11 data bytes - one short of the
        previously-assumed 12, which silently dropped every one of them."""
        settings = SensorSettings(self.bus, MSP07M)
        self.addCleanup(settings.close)
        kitchen_capture = [0xF8, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 0]
        settings._telegram_received_cb(
            _telegram(OperateCode.ReadSensorEnableSettingsResponse, kitchen_capture, MSP07M)
        )
        self.assertTrue(settings.loaded(PIR_SENSOR))
        self.assertTrue(settings.value(TEMPERATURE_SENSOR))
        self.assertFalse(settings.value(PIR_SENSOR))

    async def test_enable_block_decodes_checkboxes(self):
        self._receive(OperateCode.ReadSensorEnableSettingsResponse, MSP07M_ENABLE_READ)
        self.assertTrue(self.settings.value(TEMPERATURE_SENSOR))
        self.assertTrue(self.settings.value(PIR_SENSOR))
        self.assertFalse(self.settings.value(DRY_CONTACT_1))
        self.assertTrue(self.settings.value(UV_SWITCH_1))
        self.assertFalse(self.settings.value(UV_SWITCH_2))
        self.assertTrue(self.settings.value(LOGIC_CONDITION))
        self.assertFalse(self.settings.loaded(PIR_LED))

    async def test_enable_writes_match_setup_tool(self):
        self._receive(
            OperateCode.ReadSensorEnableSettingsResponse, [0xF8] + MSP07M_ENABLE
        )
        for field, index, value in (
            (TEMPERATURE_SENSOR, 0, False),
            (PIR_SENSOR, 5, False),
            (DRY_CONTACT_1, 6, False),
            (UV_SWITCH_2, 9, True),
            (LOGIC_CONDITION, 10, False),
        ):
            expected = list(MSP07M_ENABLE)
            expected[index] = int(value)
            # +[0]: Sensor_7in1.cs's write path always sends 12 bytes (see
            # WRITE_PAD_LENGTH in settings.py) even though the read-back is
            # only ever 11.
            self.assertEqual(
                self.settings.build_write_payload(field, value), expected + [0]
            )

    async def test_broadcast_and_indicators(self):
        self._receive(OperateCode.ReadSensorBroadcastResponse, [0xF8, 1])
        self._receive(OperateCode.ReadSensorIndicatorsResponse, [0xF8, 2, 1, 1])
        self.assertTrue(self.settings.value(SENSOR_BROADCAST))
        self.assertEqual(self.settings.build_write_payload(SENSOR_BROADCAST, False), [0])
        # Setup Tool: working status LED off -> 02 01 00, PIR LED off -> 02 00 01.
        self.assertEqual(self.settings.build_write_payload(STATUS_LED, False), [2, 1, 0])
        self.assertEqual(self.settings.build_write_payload(PIR_LED, False), [2, 0, 1])

        self._receive(OperateCode.ReadSensorIndicatorsResponse, MSP07M_INDICATOR_READ)
        self.assertFalse(self.settings.value(PIR_LED))
        self.assertFalse(self.settings.value(STATUS_LED))

    async def test_option_write_uses_its_own_opcodes(self):
        self._receive(OperateCode.ReadSensorIndicatorsResponse, [0xF8, 2, 1, 1])

        async def _ack():
            await asyncio.sleep(0)
            self._receive(OperateCode.WriteSensorIndicatorsResponse, [0xF8])

        ack = asyncio.ensure_future(_ack())
        self.assertTrue(await self.settings.write(PIR_LED, False))
        await ack
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        sent = [(t.operate_code, t.payload) for t in self.bus.network_interface.telegrams]
        self.assertEqual(
            sent,
            [
                (OperateCode.WriteSensorIndicators, [2, 0, 1]),
                (OperateCode.ReadSensorIndicators, []),
            ],
        )
        self.assertFalse(self.settings.value(PIR_LED))

    async def test_enable_write_pads_to_setup_tool_length(self):
        self._receive(
            OperateCode.ReadSensorEnableSettingsResponse, [0xF8] + MSP07M_ENABLE
        )

        async def _ack():
            await asyncio.sleep(0)
            self._receive(OperateCode.WriteSensorEnableSettingsResponse, [0xF8])

        ack = asyncio.ensure_future(_ack())
        self.assertTrue(await self.settings.write(LOGIC_CONDITION, False))
        await ack
        telegrams = self.bus.network_interface.telegrams
        # Sensor_7in1.cs's write path always sends 12 bytes
        # (`numArray2 = new byte[12]`, see WRITE_PAD_LENGTH in settings.py)
        # even though the read-back is only ever 11 - index 11 has no
        # checkbox wired to it in that file, so it is zero-padded.
        self.assertEqual(len(telegrams[0].payload), 12)
        self.assertEqual(list(telegrams[0].payload)[11:], [0])



# 2.10 (HDL-MSP07M.4C): read reply, then single-field Setup Tool writes.
CONSTANT_LIGHTING_READ = [0xF8, 0x00, 0x01, 0xF4, 0x00, 0x01, 0x00, 0x01, 0x01, 0x00]


class ConstantLightingTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bus = _Bus()
        self.settings = SensorSettings(self.bus, MSP07M)
        self.addCleanup(self.settings.close)
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadConstantLightingResponse,
                CONSTANT_LIGHTING_READ,
                MSP07M,
            )
        )

    async def test_decode(self):
        self.assertFalse(self.settings.value(CONSTANT_LIGHTING))
        self.assertEqual(self.settings.value(CONSTANT_LIGHTING_LUX), 500)
        self.assertEqual(self.settings.value(CONSTANT_LIGHTING_CYCLE), 0.1)
        self.assertEqual(self.settings.value(CONSTANT_LIGHTING_MIN_BRIGHTNESS), 0)
        self.assertEqual(self.settings.value(CONSTANT_LIGHTING_KP), 1)
        self.assertEqual(self.settings.value(CONSTANT_LIGHTING_KI), 1)

    async def test_writes_match_setup_tool(self):
        build = self.settings.build_write_payload
        self.assertEqual(
            build(CONSTANT_LIGHTING_LUX, 0), [0, 0, 0, 0, 1, 0, 1, 1, 0]
        )
        self.assertEqual(
            build(CONSTANT_LIGHTING, True), [1, 1, 0xF4, 0, 1, 0, 1, 1, 0]
        )
        self.assertEqual(
            build(CONSTANT_LIGHTING_CYCLE, 0.5), [0, 1, 0xF4, 0, 1, 0, 1, 5, 0]
        )
        self.assertEqual(
            build(CONSTANT_LIGHTING_MIN_BRIGHTNESS, 100),
            [0, 1, 0xF4, 0, 1, 0, 1, 1, 0x64],
        )
        self.assertEqual(
            build(CONSTANT_LIGHTING_KP, 2), [0, 1, 0xF4, 0, 2, 0, 1, 1, 0]
        )
        self.assertEqual(
            build(CONSTANT_LIGHTING_KI, 2), [0, 1, 0xF4, 0, 1, 0, 2, 1, 0]
        )
        self.assertEqual(build(CONSTANT_LIGHTING_LUX, 5000)[1:3], [0x13, 0x88])
        # Same layout on HDL-MSP02.4C (2.12): min dimming 1 % -> b8 = 0x01.
        self.assertEqual(
            build(CONSTANT_LIGHTING_MIN_BRIGHTNESS, 1),
            [0, 1, 0xF4, 0, 1, 0, 1, 1, 0x01],
        )

    async def test_lux_write_updates_both_bytes(self):
        async def _ack():
            await asyncio.sleep(0)
            self.settings._telegram_received_cb(
                _telegram(OperateCode.WriteConstantLightingResponse, [0xF8], MSP07M)
            )

        ack = asyncio.ensure_future(_ack())
        self.assertTrue(await self.settings.write(CONSTANT_LIGHTING_LUX, 1200))
        await ack
        self.assertEqual(self.settings.value(CONSTANT_LIGHTING_LUX), 1200)
        self.assertEqual(
            self.bus.network_interface.telegrams[0].operate_code,
            OperateCode.WriteConstantLighting,
        )


class Compensation12in1Test(unittest.IsolatedAsyncioTestCase):
    """12in1 family's own compensation block (0x1641/0x1643) - a different
    opcode/encoding home than the sensors-in-one PIR_BLOCK above, used by
    HDL-MS08M.4C. No confirmed write-ack opcode (see enums.py); write()
    sends, waits a short grace period, then optimistically updates and
    re-reads instead of waiting on an ack."""

    MS08M = (2, 13)
    # [success, temp] - live-captured length (see COMPENSATION_12IN1_BLOCK).
    READ = [0xF8, 0]

    async def asyncSetUp(self):
        self.bus = _Bus()
        import pybuspro.devices.sensor.settings as settings_module

        self._settings_module = settings_module
        self._original_delay = settings_module._NO_ACK_REREAD_DELAY_SECONDS
        settings_module._NO_ACK_REREAD_DELAY_SECONDS = 0
        self.addCleanup(
            setattr,
            settings_module,
            "_NO_ACK_REREAD_DELAY_SECONDS",
            self._original_delay,
        )
        self.settings = SensorSettings(self.bus, self.MS08M)
        self.addCleanup(self.settings.close)

    def test_read_response_decodes_sign_magnitude(self):
        block = list(self.READ)
        block[1] = 0x85  # -5 C
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensor12in1CompensationResponse, block, self.MS08M
            )
        )
        self.assertEqual(
            self.settings.value(TEMPERATURE_COMPENSATION_12IN1), -5
        )

    async def test_write_does_not_wait_for_an_ack(self):
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensor12in1CompensationResponse, self.READ, self.MS08M
            )
        )
        result = await self.settings.write(TEMPERATURE_COMPENSATION_12IN1, -5)
        await asyncio.sleep(0)
        self.assertTrue(result)
        self.assertEqual(
            self.settings.value(TEMPERATURE_COMPENSATION_12IN1), -5
        )
        telegrams = self.bus.network_interface.telegrams
        codes = [t.operate_code for t in telegrams]
        self.assertEqual(
            codes,
            [
                OperateCode.WriteSensor12in1Compensation,
                OperateCode.ReadSensor12in1Compensation,
            ],
        )
        # Sensor_12in1.cs's own write path always sends 4 bytes (see
        # WRITE_PAD_LENGTH in settings.py) even though the read-back is
        # only ever 1 - same reasoning as the enable block's write test.
        self.assertEqual(len(telegrams[0].payload), 4)
        self.assertEqual(list(telegrams[0].payload)[1:], [0, 0, 0])


class Enable12in1Test(unittest.IsolatedAsyncioTestCase):
    """12in1 family's own "Enable sensors" block (0x165E/0x1660) - the
    12in1 counterpart of ENABLE_BLOCK above, a different opcode and byte
    layout (PIR is index 2 here, not index 5). Same no-confirmed-ack
    write() path as Compensation12in1Test above - see enums.py."""

    MS08M = (2, 13)
    # [success, temp, illum, pir, ultrasonic, dry1, dry2, uv1] - live-
    # captured length (7 data bytes, see ENABLE_12IN1_BLOCK); real values
    # from 100.240 (all 1) with the PIR byte overridden to 0 below.
    READ = [0xF8, 1, 1, 0, 1, 1, 1, 1]

    async def asyncSetUp(self):
        self.bus = _Bus()
        import pybuspro.devices.sensor.settings as settings_module

        self._settings_module = settings_module
        self._original_delay = settings_module._NO_ACK_REREAD_DELAY_SECONDS
        settings_module._NO_ACK_REREAD_DELAY_SECONDS = 0
        self.addCleanup(
            setattr,
            settings_module,
            "_NO_ACK_REREAD_DELAY_SECONDS",
            self._original_delay,
        )
        self.settings = SensorSettings(self.bus, self.MS08M)
        self.addCleanup(self.settings.close)

    def test_read_response_decodes_pir_at_index_2(self):
        self.settings._telegram_received_cb(
            _telegram(OperateCode.ReadSensor12in1EnableResponse, self.READ, self.MS08M)
        )
        self.assertTrue(self.settings.value(TEMPERATURE_SENSOR_12IN1))
        self.assertFalse(self.settings.value(PIR_SENSOR_12IN1))

    async def test_write_does_not_wait_for_an_ack(self):
        self.settings._telegram_received_cb(
            _telegram(OperateCode.ReadSensor12in1EnableResponse, self.READ, self.MS08M)
        )
        result = await self.settings.write(PIR_SENSOR_12IN1, True)
        await asyncio.sleep(0)
        self.assertTrue(result)
        self.assertTrue(self.settings.value(PIR_SENSOR_12IN1))
        telegrams = self.bus.network_interface.telegrams
        codes = [t.operate_code for t in telegrams]
        self.assertEqual(
            codes,
            [
                OperateCode.WriteSensor12in1Enable,
                OperateCode.ReadSensor12in1Enable,
            ],
        )
        # Sensor_12in1.cs's own write path always sends the full 9-byte
        # EnableSensors array (see WRITE_PAD_LENGTH in settings.py) even
        # though the read-back is only ever 7 - a short write here would
        # be sending something the real device write handler has never
        # been confirmed to tolerate.
        self.assertEqual(len(telegrams[0].payload), 9)
        self.assertEqual(list(telegrams[0].payload)[7:], [0, 0])


class Sensitivity12in1Test(unittest.IsolatedAsyncioTestCase):
    """12in1 family's own PIR/ultrasonic sensitivity block (0x166E/0x1670).
    Same no-confirmed-ack write() path as Compensation12in1Test/
    Enable12in1Test above - see enums.py. UNLIKE those two blocks, this
    2-byte length is decompiled-source-only and has NOT been
    live-verified - see SENSITIVITY_12IN1_BLOCK's own comment in
    settings.py; this test only exercises the code against that
    unverified, decompiled-source-derived shape."""

    MS08M = (2, 13)
    # [success, pir, ultrasonic] - decompiled-source-only length, not a
    # live capture (see class docstring above).
    READ = [0xF8, 40, 60]

    async def asyncSetUp(self):
        self.bus = _Bus()
        import pybuspro.devices.sensor.settings as settings_module

        self._settings_module = settings_module
        self._original_delay = settings_module._NO_ACK_REREAD_DELAY_SECONDS
        settings_module._NO_ACK_REREAD_DELAY_SECONDS = 0
        self.addCleanup(
            setattr,
            settings_module,
            "_NO_ACK_REREAD_DELAY_SECONDS",
            self._original_delay,
        )
        self.settings = SensorSettings(self.bus, self.MS08M)
        self.addCleanup(self.settings.close)

    def test_read_response_decodes_pir_sensitivity(self):
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensor12in1SensitivityResponse, self.READ, self.MS08M
            )
        )
        self.assertEqual(self.settings.value(PIR_SENSITIVITY_12IN1), 40)

    async def test_write_does_not_wait_for_an_ack(self):
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensor12in1SensitivityResponse, self.READ, self.MS08M
            )
        )
        result = await self.settings.write(PIR_SENSITIVITY_12IN1, 55)
        await asyncio.sleep(0)
        self.assertTrue(result)
        self.assertEqual(self.settings.value(PIR_SENSITIVITY_12IN1), 55)
        telegrams = self.bus.network_interface.telegrams
        codes = [t.operate_code for t in telegrams]
        self.assertEqual(
            codes,
            [
                OperateCode.WriteSensor12in1Sensitivity,
                OperateCode.ReadSensor12in1Sensitivity,
            ],
        )
        # Sensor_12in1.cs's write path sends exactly 2 bytes here (unlike
        # the other two 12in1 blocks) - no WRITE_PAD_LENGTH entry for this
        # block, so the write must stay 2 bytes, not be padded further.
        self.assertEqual(list(telegrams[0].payload), [55, 60])


class RelaySetup12in1Test(unittest.IsolatedAsyncioTestCase):
    """12in1 family's own 2 built-in relay/timer-cycle channels
    (0x167E/0x1680). ONE opcode pair shared by both channels,
    disambiguated by the echoed channel-number byte 0 - see
    RELAY_1_SETUP_12IN1_BLOCK's module-docstring entry in settings.py for
    the full citation and the explicit caveat that neither the opcode,
    the 8-byte length, nor the byte-0-is-a-channel-echo assumption this
    disambiguation rests on has been live-verified at all."""

    MS08M = (2, 13)
    # [success, channel_echo, mode, open_delay, protect_time, on_hi,
    # on_lo, off_hi, off_lo] - decompiled-source-only shape, not a live
    # capture (see class docstring above).
    CHANNEL_1_READ = [0xF8, 1, 0, 25, 5, 0, 30, 0, 45]
    CHANNEL_2_READ = [0xF8, 2, 1, 10, 7, 0, 90, 1, 0]

    async def asyncSetUp(self):
        self.bus = _Bus()
        import pybuspro.devices.sensor.settings as settings_module

        self._settings_module = settings_module
        self._original_delay = settings_module._NO_ACK_REREAD_DELAY_SECONDS
        settings_module._NO_ACK_REREAD_DELAY_SECONDS = 0
        self.addCleanup(
            setattr,
            settings_module,
            "_NO_ACK_REREAD_DELAY_SECONDS",
            self._original_delay,
        )
        self.settings = SensorSettings(self.bus, self.MS08M)
        self.addCleanup(self.settings.close)

    def test_read_response_routes_each_channel_independently(self):
        """Both channels share the exact same response opcode - this is
        the disambiguation logic's own test, not just a decode test."""
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensor12in1RelaySetupResponse,
                self.CHANNEL_1_READ,
                self.MS08M,
            )
        )
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensor12in1RelaySetupResponse,
                self.CHANNEL_2_READ,
                self.MS08M,
            )
        )
        self.assertFalse(self.settings.value(RELAY_1_MODE))
        self.assertEqual(self.settings.value(RELAY_1_OPEN_DELAY), 2.5)
        self.assertEqual(self.settings.value(RELAY_1_PROTECT_TIME), 5)
        self.assertEqual(self.settings.value(RELAY_1_ON_DURATION), 30)
        self.assertEqual(self.settings.value(RELAY_1_OFF_DURATION), 45)
        self.assertTrue(self.settings.value(RELAY_2_MODE))
        self.assertEqual(self.settings.value(RELAY_2_OPEN_DELAY), 1.0)

    def test_response_with_unrecognised_echo_is_ignored(self):
        """Defensive: an echo byte matching neither channel's own
        read_payload must not crash or be misattributed to either one."""
        garbage = [0xF8, 9, 0, 0, 0, 0, 0, 0, 0]
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensor12in1RelaySetupResponse, garbage, self.MS08M
            )
        )
        self.assertIsNone(self.settings.value(RELAY_1_MODE))
        self.assertIsNone(self.settings.value(RELAY_2_MODE))

    async def test_write_does_not_wait_for_an_ack(self):
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensor12in1RelaySetupResponse,
                self.CHANNEL_1_READ,
                self.MS08M,
            )
        )
        result = await self.settings.write(RELAY_1_OPEN_DELAY, 1.0)
        await asyncio.sleep(0)
        self.assertTrue(result)
        self.assertEqual(self.settings.value(RELAY_1_OPEN_DELAY), 1.0)
        telegrams = self.bus.network_interface.telegrams
        codes = [t.operate_code for t in telegrams]
        self.assertEqual(
            codes,
            [
                OperateCode.WriteSensor12in1RelaySetup,
                OperateCode.ReadSensor12in1RelaySetup,
            ],
        )
        # byte 0 is forced to the channel number (1), not whatever the
        # read echoed back, regardless (Sensor_12in1.cs:474) - and the
        # read that follows carries read_payload [1] again, not [].
        self.assertEqual(list(telegrams[0].payload), [1, 0, 10, 5, 0, 30, 0, 45])
        self.assertEqual(list(telegrams[1].payload), [1])

    async def test_write_forces_channel_byte_for_the_other_channel_too(self):
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadSensor12in1RelaySetupResponse,
                self.CHANNEL_2_READ,
                self.MS08M,
            )
        )
        await self.settings.write(RELAY_2_MODE, False)
        await asyncio.sleep(0)
        telegrams = self.bus.network_interface.telegrams
        self.assertEqual(list(telegrams[0].payload)[0], 2)
        self.assertEqual(list(telegrams[1].payload), [2])


if __name__ == "__main__":
    unittest.main()
