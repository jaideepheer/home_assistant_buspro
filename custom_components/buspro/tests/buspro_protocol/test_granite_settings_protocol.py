"""Granite panel parameters (0x2F02..0x2F05).

Byte strings are taken verbatim from an HDL Buspro Setup Tool capture of an
HDL-MPTL4C.48 (Granite Display Panel EU) at 2.100.
"""

import asyncio
import sys
import unittest
import unittest.mock
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parents[2]))

from pybuspro.core.telegram import Telegram  # noqa: E402
from pybuspro.devices.granite import (  # noqa: E402
    BROADCAST_COMPENSATION,
    BROADCAST_DEVICE,
    BROADCAST_SUBNET,
    BROADCAST_TEMPERATURE,
    BROADCAST_VOLTAGE,
    CLOCK_FORMAT,
    DATE_FORMAT,
    DISPLAY_HUMIDITY,
    DISPLAY_TEMPERATURE,
    ECO_DELAY,
    ECO_MODE,
    HUMIDITY_COMPENSATION,
    LANGUAGE,
    LANGUAGES,
    ON_BRIGHTNESS,
    function_shortcut_field,
    page_field,
    scene_shortcut_field,
    PASSWORD_CODE,
    PROXIMITY_SENSING,
    PROXIMITY_SENSITIVITY,
    SCREENSAVER_PASSWORD,
    SCREEN_DELAY,
    SLEEPLIGHT_ENABLED,
    SLEEPLIGHT_LEVEL,
    SLEEP_MODE_ENABLED,
    TEMPERATURE_ACCURACY,
    TEMPERATURE_UNIT,
    UI_STYLE_MODE,
    UNIVERSAL_PASSWORD,
    GraniteSettings,
)
from pybuspro.helpers.enums import OperateCode  # noqa: E402

PANEL = (2, 100)

# Reads (0x2F03 payloads) of the capture's first poll.
READS = (
    [0x00, 0x00, 0x01, 0x05, 0x64],
    [0x00, 0x00, 0x01, 0x10, 0x00, 0x1E],
    [0x00, 0x00, 0x01, 0x13, 0x04],
    [0x00, 0x00, 0x01, 0x07, 0x01, 0x02, 0xCA, 0x0A, 0x17],
    [0x00, 0x00, 0x01, 0x17, 0x03, 0x00, 0x01, 0x02, 0xFF, 0xFF, 0x01, 0x24],
    [0x00, 0x00, 0x01, 0x19, 0x0A],
    [0x00, 0x00, 0x01, 0x21, 0x00],
    [0x00, 0x00, 0x01, 0x1B, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00],
    [0x00, 0x00, 0x01, 0x14, 0xA3],
    [0x00, 0x00, 0x01, 0x0F, 0xF3, 0x02, 0x06, 0x02, 0x00],
    [0x00, 0x00, 0x01, 0x0E, 0x00, 0x00, 0x00, 0x00],
    [0x05, 0x01, 0x01, 0x01, 0x01],
    [0x05, 0x01, 0x01, 0x02, 0x64],
    [0x00, 0x00, 0x01, 0x15, 0x06, 0xC3, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01,
     0x02, 0x01, 0x02, 0x01, 0x02, 0x01],
)

# Synthetic reads for the parameters added since the capture above (no live
# panel capture available for these); the byte layout comes from the
# decompiled HDL Buspro Setup Tool (CommonConfig.cs / CommonBasicInfo.cs).
NEW_READS = (
    [0x00, 0x00, 0x01, 0x06, 0x00],  # GlobalTemperatureType: Celsius
    [0x00, 0x00, 0x01, 0x09, 0x01, 0x05],  # TimeAndDateDisplayMode
    [0x00, 0x00, 0x01, 0x11, 0x02, 0x58],  # ScreenTime: 600s
    [0x00, 0x00, 0x01, 0x12, 0x01],  # UIStyle
    [0x00, 0x00, 0x01, 0x18, 0x01, 0x00, 0x00, 0x00, 0x00],  # SleepMode: enabled
    [0x00, 0x00, 0x01, 0x1D, 0x01, 0x0A],  # Sleeplight: enabled, level 10
)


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


def _telegram(operate_code, payload, source=PANEL):
    telegram = Telegram()
    telegram.operate_code = operate_code
    telegram.source_address = source
    telegram.target_address = (200, 200)
    telegram.payload = payload
    return telegram


class GraniteSettingsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bus = _Bus()
        self.settings = GraniteSettings(self.bus, PANEL)
        self.addCleanup(self.settings.close)

    def _load(self):
        for payload in READS + NEW_READS:
            self.settings._telegram_received_cb(
                _telegram(OperateCode.ReadGraniteParameterResponse, payload)
            )

    async def _write(self, field, value, ack_payload):
        sent = self.bus.network_interface.telegrams
        sent.clear()
        task = asyncio.ensure_future(self.settings.write(field, value))
        for _ in range(50):
            await asyncio.sleep(0)
            if sent:
                break
        self.settings._telegram_received_cb(
            _telegram(OperateCode.WriteGraniteParameterResponse, ack_payload)
        )
        result = await task
        await asyncio.sleep(0)  # let the re-read triggered by the ack go out
        await asyncio.sleep(0)
        return result, [(t.operate_code, list(t.payload)) for t in sent]

    async def test_read_responses_decode_capture(self):
        self._load()
        s = self.settings
        self.assertEqual(s.value(ON_BRIGHTNESS), 100)
        self.assertTrue(s.value(ECO_MODE))
        self.assertEqual(s.value(ECO_DELAY), 30)
        self.assertEqual(s.value(LANGUAGE), 4)
        self.assertTrue(s.value(BROADCAST_TEMPERATURE))
        self.assertEqual(s.value(BROADCAST_SUBNET), 2)
        self.assertEqual(s.value(BROADCAST_DEVICE), 202)
        self.assertEqual(s.value(BROADCAST_COMPENSATION), 0)
        self.assertEqual(s.value(TEMPERATURE_ACCURACY), 0)
        self.assertTrue(s.value(BROADCAST_VOLTAGE))
        self.assertFalse(s.value(SCREENSAVER_PASSWORD))
        self.assertFalse(s.value(UNIVERSAL_PASSWORD))
        self.assertEqual(s.value(PASSWORD_CODE), "0000")
        self.assertEqual(s.value(HUMIDITY_COMPENSATION), 0)
        self.assertTrue(s.value(PROXIMITY_SENSING))
        self.assertEqual(s.value(PROXIMITY_SENSITIVITY), 100)
        self.assertTrue(s.value(DISPLAY_HUMIDITY))
        self.assertTrue(s.value(DISPLAY_TEMPERATURE))

    async def test_page_settings_decode_and_write_like_the_setup_tool(self):
        self._load()
        s = self.settings
        # 2.100 page setting capture: 0xA3 == scene, lighting, floor heating.
        self.assertEqual(
            [s.value(page_field(p)) for p in (
                "scene", "lighting", "shading", "music", "hvac", "floor_heating",
                "fresh_air",
            )],
            [True, True, False, False, False, True, False],
        )
        self.assertEqual(
            [s.value(function_shortcut_field(n)) for n in (1, 2, 3, 4)], [2, 6, 2, 0]
        )
        build = s.build_write_payload
        self.assertEqual(build(page_field("scene"), False), [0xA2])
        self.assertEqual(build(page_field("lighting"), False), [0xA1])
        self.assertEqual(build(page_field("shading"), True), [0xA7])
        self.assertEqual(build(page_field("hvac"), True), [0xB3])
        self.assertEqual(build(page_field("floor_heating"), False), [0x83])
        self.assertEqual(build(page_field("fresh_air"), True), [0xE3])
        self.assertEqual(build(page_field("music"), True), [0xAB])
        # Function 3 disabled, then 1, then 2: the writes of the capture.
        self.assertEqual(
            build(function_shortcut_field(3), 0), [0x0F, 0x02, 0x06, 0x00, 0x00]
        )
        self.assertEqual(
            build(function_shortcut_field(1), 0), [0x0F, 0x00, 0x06, 0x02, 0x00]
        )
        for number, mask in ((1, 0x01), (2, 0x02), (3, 0x04)):
            self.assertEqual(
                build(scene_shortcut_field(number), True), [mask, 0, 0, 0]
            )
        with self.assertRaises(ValueError):
            build(function_shortcut_field(1), 8)

    async def test_language_codes_follow_the_setup_tool_dropdown(self):
        self._load()
        self.assertEqual(self.settings.value(LANGUAGE), 4)
        self.assertEqual(LANGUAGES[4], "Russian")
        self.assertEqual(LANGUAGES[11], "Turkish")
        self.assertEqual(len(LANGUAGES), 12)

    async def test_humidity_and_voltage_replies(self):
        s = self.settings
        self.assertIsNone(s.humidity)
        self.assertIsNone(s.voltage)
        reply = OperateCode.BroadcastLuminanceResponse  # 0xE441
        s._telegram_received_cb(_telegram(reply, [0x45, 0x00, 0x25]))
        s._telegram_received_cb(_telegram(reply, [0x02, 0x00, 0x00, 0xE9]))
        self.assertEqual(s.humidity, 37)
        self.assertEqual(s.voltage, 23.3)
        # Lux broadcasts, short frames, other panels and "no sensor" are ignored.
        s._telegram_received_cb(_telegram(reply, [0x00, 0x01, 0x01, 0x2C, 0, 0]))
        s._telegram_received_cb(_telegram(reply, [0x45, 0x00]))
        s._telegram_received_cb(_telegram(reply, [0x45, 0x00, 0x50], (2, 99)))
        self.assertEqual(s.humidity, 37)
        s._telegram_received_cb(_telegram(reply, [0x45, 0x00, 0xFF]))
        self.assertIsNone(s.humidity)

    async def test_read_sensors_sends_the_setup_tool_requests(self):
        sent = self.bus.network_interface.telegrams
        with unittest.mock.patch(
            "pybuspro.devices.granite.settings._READ_SPACING_SECONDS", 0
        ):
            await self.settings.read_sensors()
        self.assertEqual(
            [(t.operate_code, list(t.payload)) for t in sent],
            [
                (OperateCode.ReadGraniteSensor, [0x45, 0x00]),
                (OperateCode.ReadGraniteSensor, [0x02, 0x00]),
            ],
        )

    async def test_ignores_other_sources_and_unknown_parameters(self):
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadGraniteParameterResponse, READS[0], (2, 99)
            )
        )
        for payload in (
            [0x00, 0x00, 0x01, 0x1A, 0xFF, 0x00],  # not a setting (0x1A is skipped)
            [0x00, 0x00, 0x01],
            [0x00, 0x00, 0x01, 0x07, 0x01],  # shorter than the parameter
        ):
            self.settings._telegram_received_cb(
                _telegram(OperateCode.ReadGraniteParameterResponse, payload)
            )
        for field in (ON_BRIGHTNESS, BROADCAST_SUBNET):
            self.assertFalse(self.settings.loaded(field))
            self.assertIsNone(self.settings.value(field))

    async def test_write_payloads_match_setup_tool(self):
        self._load()
        build = self.settings.build_write_payload
        # Each expected payload is a write observed in the capture.
        self.assertEqual(build(ON_BRIGHTNESS, 50), [0x32])
        self.assertEqual(build(ECO_DELAY, 10), [0x00, 0x0A])
        self.assertEqual(build(ECO_MODE, False), [0x00, 0x00])
        self.assertEqual(build(LANGUAGE, 6), [0x06])
        self.assertEqual(build(HUMIDITY_COMPENSATION, 10), [0x14])
        self.assertEqual(build(HUMIDITY_COMPENSATION, -10), [0x00])
        self.assertEqual(build(BROADCAST_COMPENSATION, -8), [0x01, 0x02, 0xCA, 0x02])
        self.assertEqual(build(BROADCAST_COMPENSATION, 8), [0x01, 0x02, 0xCA, 0x12])
        self.assertEqual(build(BROADCAST_TEMPERATURE, False), [0x00, 0x02, 0xCA, 0x0A])
        self.assertEqual(build(TEMPERATURE_ACCURACY, 1), [0x01])
        # Broadcast voltage on / off: the 2.100 voltage capture.
        self.assertEqual(
            build(BROADCAST_VOLTAGE, False),
            [0x02, 0x00, 0x00, 0x02, 0xFF, 0xFF, 0x01, 0x24],
        )
        self.assertEqual(
            build(BROADCAST_VOLTAGE, True),
            [0x02, 0x00, 0x01, 0x02, 0xFF, 0xFF, 0x01, 0x24],
        )
        # Screensaver: the 2.100 password capture.
        self.assertEqual(
            build(SCREENSAVER_PASSWORD, True), [1, 0, 0, 0, 0, 0]
        )
        self.assertEqual(build(UNIVERSAL_PASSWORD, True), [0, 1, 0, 0, 0, 0])
        self.assertEqual(build(PASSWORD_CODE, "1111"), [0, 0, 1, 1, 1, 1])
        self.assertEqual(build(PROXIMITY_SENSING, False), [0x00])
        self.assertEqual(build(PROXIMITY_SENSITIVITY, 100), [0x64])
        environment = [0x06, 0xC3, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01,
                       0x02, 0x01, 0x02, 0x01, 0x02, 0x01]
        self.assertEqual(build(DISPLAY_HUMIDITY, True), environment)
        self.assertEqual(build(DISPLAY_HUMIDITY, False), [0x06, 0xC2] + environment[2:])
        self.assertEqual(build(DISPLAY_TEMPERATURE, False), [0x06, 0xC1] + environment[2:])

    async def test_eco_mode_restores_the_last_delay(self):
        self._load()
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadGraniteParameterResponse,
                [0x00, 0x00, 0x01, 0x10, 0x00, 0x00],
            )
        )
        self.assertFalse(self.settings.value(ECO_MODE))
        self.assertIsNone(self.settings.value(ECO_DELAY))
        self.assertEqual(self.settings.build_write_payload(ECO_MODE, True), [0, 30])

    async def test_eco_delay_decodes_the_full_16_bit_value(self):
        # CommonConfig.cs reads this parameter as myRevBuf[29]*256 +
        # myRevBuf[30]; a high byte of 0 has always been observed in
        # captures, but it must still be decoded (and written) correctly.
        self._load()
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.ReadGraniteParameterResponse,
                [0x00, 0x00, 0x01, 0x10, 0x01, 0x2C],  # 0x012C == 300
            )
        )
        self.assertEqual(self.settings.value(ECO_DELAY), 300)
        # 300 is outside the eco-delay range, so the "last known good" delay
        # used to re-enable eco mode (30, from the earlier capture) is kept.
        self.assertEqual(self.settings.build_write_payload(ECO_MODE, True), [0, 30])

    async def test_new_parameters_decode_capture(self):
        self._load()
        s = self.settings
        self.assertEqual(s.value(TEMPERATURE_UNIT), 0)
        self.assertEqual(s.value(CLOCK_FORMAT), 1)
        self.assertEqual(s.value(DATE_FORMAT), 5)
        self.assertEqual(s.value(SCREEN_DELAY), 600)
        self.assertEqual(s.value(UI_STYLE_MODE), 1)
        self.assertTrue(s.value(SLEEP_MODE_ENABLED))
        self.assertTrue(s.value(SLEEPLIGHT_ENABLED))
        self.assertEqual(s.value(SLEEPLIGHT_LEVEL), 10)

    async def test_new_parameters_write_payloads(self):
        self._load()
        build = self.settings.build_write_payload
        self.assertEqual(build(TEMPERATURE_UNIT, 1), [1])
        self.assertEqual(build(CLOCK_FORMAT, 0), [0, 5])
        self.assertEqual(build(DATE_FORMAT, 10), [1, 10])
        self.assertEqual(build(SCREEN_DELAY, 65535), [0xFF, 0xFF])
        self.assertEqual(build(UI_STYLE_MODE, 0), [0])
        # Only b0 is written for the sleep group; b1..b4 (the 32 member
        # bits, not decoded) are kept as read.
        self.assertEqual(build(SLEEP_MODE_ENABLED, False), [0, 0, 0, 0, 0])
        self.assertEqual(build(SLEEPLIGHT_ENABLED, False), [0, 10])
        self.assertEqual(build(SLEEPLIGHT_LEVEL, 20), [1, 20])

    async def test_new_parameters_reject_out_of_range_values(self):
        self._load()
        build = self.settings.build_write_payload
        for field, value in (
            (TEMPERATURE_UNIT, 2),
            (CLOCK_FORMAT, 2),
            (DATE_FORMAT, 25),
            (SCREEN_DELAY, 65536),
            (SCREEN_DELAY, -1),
            (UI_STYLE_MODE, 2),
            (SLEEPLIGHT_LEVEL, 21),
        ):
            with self.assertRaises(ValueError, msg=(field, value)):
                build(field, value)

    async def test_rejects_out_of_range_values(self):
        self._load()
        build = self.settings.build_write_payload
        for field, value in (
            (ON_BRIGHTNESS, 101),
            (ECO_DELAY, 9),
            (ECO_DELAY, 100),
            (LANGUAGE, 12),
            (HUMIDITY_COMPENSATION, 11),
            (BROADCAST_COMPENSATION, 9),
            (TEMPERATURE_ACCURACY, 2),
            (PASSWORD_CODE, "111"),
            (PASSWORD_CODE, "11a1"),
            (PASSWORD_CODE, "١١١١"),
            (BROADCAST_SUBNET, 255),
        ):
            with self.assertRaises(ValueError, msg=(field, value)):
                build(field, value)
        with self.assertRaises(RuntimeError):
            GraniteSettings(self.bus, (2, 101)).build_write_payload(ON_BRIGHTNESS, 1)

    async def test_write_is_sent_and_acknowledged(self):
        self._load()
        result, sent = await self._write(
            HUMIDITY_COMPENSATION, 10, [0x00, 0x00, 0x01, 0x19]
        )
        self.assertTrue(result)
        self.assertEqual(
            sent[0], (OperateCode.WriteGraniteParameter, [0x00, 0x00, 0x01, 0x19, 0x14])
        )
        # The acknowledgement triggers a re-read of the parameter.
        self.assertEqual(
            sent[1], (OperateCode.ReadGraniteParameter, [0x00, 0x00, 0x01, 0x19])
        )
        self.assertEqual(self.settings.value(HUMIDITY_COMPENSATION), 10)

    async def test_proximity_write_uses_its_own_scope(self):
        self._load()
        result, sent = await self._write(
            PROXIMITY_SENSITIVITY, 50, [0x05, 0x01, 0x01, 0x02]
        )
        self.assertTrue(result)
        self.assertEqual(
            sent[0],
            (OperateCode.WriteGraniteParameter, [0x05, 0x01, 0x01, 0x02, 0x32]),
        )

    async def test_unacknowledged_write_fails_and_keeps_the_value(self):
        self._load()
        with unittest.mock.patch(
            "pybuspro.devices.granite.settings._WRITE_TIMEOUT_SECONDS", 0.01
        ):
            self.assertFalse(await self.settings.write(LANGUAGE, 6))
        self.assertEqual(self.settings.value(LANGUAGE), 4)

    async def test_write_by_setup_tool_triggers_a_read(self):
        self._load()
        sent = self.bus.network_interface.telegrams
        sent.clear()
        self.settings._telegram_received_cb(
            _telegram(
                OperateCode.WriteGraniteParameterResponse, [0x00, 0x00, 0x01, 0x13]
            )
        )
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(
            [(t.operate_code, list(t.payload)) for t in sent],
            [(OperateCode.ReadGraniteParameter, [0x00, 0x00, 0x01, 0x13])],
        )


if __name__ == "__main__":
    unittest.main()
