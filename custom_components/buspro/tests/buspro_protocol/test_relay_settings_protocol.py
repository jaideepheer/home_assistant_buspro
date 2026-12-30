"""Relay channel settings (0xF03F-0xF042, 0xF04D-0xF050, 0xF080-0xF087,
0xE0E0-0xE0EB, 0xF051-0xF058).

Byte shapes are taken from HDL Buspro Setup Tool's Relay.cs / RelayChannel.cs
(decompiled); exact values are synthetic (no live capture), following the
same per-channel array shape the Setup Tool sends for every other relay
block it reads/writes unconditionally.
"""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from pybuspro.core.telegram import Telegram  # noqa: E402
from pybuspro.devices.relay import settings as relay_settings_module  # noqa: E402
from pybuspro.devices.relay import (  # noqa: E402
    RelaySettings,
    exclusion_field,
    off_delay_field,
    off_protect_delay_field,
    on_delay_field,
    POWER_ON_SCENE_ENABLED_FIELD,
    POWER_ON_SCENE_ID_FIELD,
    protect_delay_field,
    stair_enable_field,
    stair_runtime_field,
)
from pybuspro.helpers.enums import OperateCode  # noqa: E402

RELAY = (1, 10)
CHANNELS = 4


class _Network:
    def __init__(self):
        self.telegrams = []

    async def send_telegram(self, telegram):
        self.telegrams.append(telegram)


class _Bus:
    def __init__(self):
        self.client_address = (200, 200)
        self.network_interface = _Network()

    def register_telegram_received_device_cb(self, callback, address, postfix=None):
        pass

    def unregister_telegram_received_device_cb(self, callback, address, postfix=None):
        pass


def _telegram(operate_code, payload, source=RELAY):
    telegram = Telegram()
    telegram.operate_code = operate_code
    telegram.source_address = source
    telegram.target_address = (200, 200)
    telegram.payload = payload
    return telegram


class RelaySettingsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bus = _Bus()
        self.settings = RelaySettings(
            self.bus, RELAY, CHANNELS, ("on_delay", "protect_delay", "off_delay", "stair")
        )
        self.addCleanup(self.settings.close)

    def _feed(self, code, payload, source=RELAY):
        self.settings._telegram_received_cb(_telegram(code, payload, source))

    def _sent(self):
        return [
            (t.operate_code, list(t.payload))
            for t in self.bus.network_interface.telegrams
        ]

    def _load_all(self):
        self._feed(OperateCode.ReadDelayOfTurnOnChannelResponse, [0, 10, 50, 250])
        self._feed(OperateCode.ReadSafeguardTimeOfChannelResponse, [0, 1, 30, 60])
        self._feed(OperateCode.ReadDelayOfTurnOffChannelResponse, [0, 5, 20, 100])
        self._feed(OperateCode.ReadSafeguardTimeOfChannelOffResponse, [0, 2, 15, 45])
        self._feed(OperateCode.ReadStairLightEnableResponse, [0, 1, 0, 1])
        self._feed(OperateCode.ReadStairLightRunTimeResponse, [0, 1, 1, 44, 0, 10, 14, 16])
        self._feed(OperateCode.ReadChannelExclusionResponse, [0, 1])

    async def test_read_responses_are_decoded(self):
        self.assertFalse(self.settings.loaded(on_delay_field(1)))
        self._load_all()
        self.assertEqual(self.settings.value(on_delay_field(1)), 0.0)
        self.assertEqual(self.settings.value(on_delay_field(2)), 1.0)
        self.assertEqual(self.settings.value(on_delay_field(4)), 25.0)
        self.assertEqual(self.settings.value(protect_delay_field(3)), 30)
        self.assertEqual(self.settings.value(off_delay_field(3)), 2.0)
        self.assertEqual(self.settings.value(off_protect_delay_field(4)), 45)
        self.assertFalse(self.settings.value(stair_enable_field(1)))
        self.assertTrue(self.settings.value(stair_enable_field(2)))
        self.assertEqual(self.settings.value(stair_runtime_field(1)), 1)
        self.assertEqual(self.settings.value(stair_runtime_field(2)), 300)
        self.assertEqual(self.settings.value(stair_runtime_field(3)), 10)
        self.assertEqual(self.settings.value(stair_runtime_field(4)), 3600)
        # 4 channels -> 2 hard-wired pairs.
        self.assertFalse(self.settings.value(exclusion_field(1)))
        self.assertTrue(self.settings.value(exclusion_field(2)))

    async def test_ignores_other_sources_and_short_replies(self):
        self._feed(OperateCode.ReadDelayOfTurnOnChannelResponse, [0, 10, 50, 250], (2, 99))
        self._feed(OperateCode.ReadDelayOfTurnOnChannelResponse, [0, 10])
        self._feed(OperateCode.ReadStairLightRunTimeResponse, [0, 0, 1, 44])
        self._feed(OperateCode.ReadChannelExclusionResponse, [1])
        for field in (
            on_delay_field(1),
            stair_runtime_field(1),
            exclusion_field(1),
            exclusion_field(2),
        ):
            self.assertFalse(self.settings.loaded(field), field)

    async def test_reads_only_the_blocks_it_has(self):
        original = relay_settings_module._READ_SPACING_SECONDS
        relay_settings_module._READ_SPACING_SECONDS = 0
        self.addCleanup(
            setattr, relay_settings_module, "_READ_SPACING_SECONDS", original
        )
        await self.settings.read()
        sent_codes = {code for code, _payload in self._sent()}
        self.assertIn(OperateCode.ReadDelayOfTurnOnChannel, sent_codes)
        self.assertIn(OperateCode.ReadDelayOfTurnOffChannel, sent_codes)
        self.assertNotIn(OperateCode.ReadTypeOfZoneWhenPowerOn, sent_codes)
        for _code, payload in self._sent():
            self.assertEqual(payload, [])

    async def test_write_payloads_match_setup_tool(self):
        self._load_all()
        build = self.settings.build_write_payload
        self.assertEqual(build(on_delay_field(1), 2.5), [25, 10, 50, 250])
        self.assertEqual(build(protect_delay_field(1), 5), [5, 1, 30, 60])
        self.assertEqual(build(off_delay_field(1), 0.0), [0, 5, 20, 100])
        self.assertEqual(build(off_protect_delay_field(1), 60), [60, 2, 15, 45])
        self.assertEqual(build(stair_enable_field(1), True), [1, 1, 0, 1])
        self.assertEqual(
            build(stair_runtime_field(1), 20),
            [0, 20, 1, 44, 0, 10, 14, 16],
        )
        self.assertEqual(build(exclusion_field(1), True), [1, 1])

    async def test_write_validation(self):
        with self.assertRaises(RuntimeError):
            self.settings.build_write_payload(on_delay_field(1), 1)
        self._load_all()
        for field, value in (
            (on_delay_field(1), 25.1),
            (on_delay_field(1), -0.1),
            (protect_delay_field(1), 61),
            (stair_runtime_field(1), 3601),
            (on_delay_field(5), 1),
        ):
            with self.assertRaises(ValueError, msg=(field, value)):
                self.settings.build_write_payload(field, value)

    async def _write_with_ack(self, field, value, ack_code):
        async def _ack():
            await asyncio.sleep(0)
            self._feed(ack_code, [])

        ack = asyncio.ensure_future(_ack())
        result = await self.settings.write(field, value)
        await ack
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return result

    async def test_write_waits_for_ack_and_rereads(self):
        self._load_all()
        self.bus.network_interface.telegrams.clear()
        self.assertTrue(
            await self._write_with_ack(
                on_delay_field(2), 1.5, OperateCode.ModifyDelayOfTurnOnChannelResponse
            )
        )
        sent = self._sent()
        self.assertEqual(sent[0], (OperateCode.ModifyDelayOfTurnOnChannel, [0, 15, 50, 250]))
        self.assertEqual(sent[1], (OperateCode.ReadDelayOfTurnOnChannel, []))
        self.assertEqual(self.settings.value(on_delay_field(2)), 1.5)

    async def test_unsolicited_write_response_is_accepted_and_rereads(self):
        self._load_all()
        self.bus.network_interface.telegrams.clear()
        # Nobody is waiting on this (e.g. HDL Buspro Setup Tool wrote it).
        self._feed(OperateCode.WriteChannelExclusionResponse, [])
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(self._sent(), [(OperateCode.ReadChannelExclusion, [])])

    async def test_no_reply_times_out(self):
        self._load_all()
        original = relay_settings_module._WRITE_TIMEOUT_SECONDS
        relay_settings_module._WRITE_TIMEOUT_SECONDS = 0.01
        self.addCleanup(
            setattr, relay_settings_module, "_WRITE_TIMEOUT_SECONDS", original
        )
        self.assertFalse(await self.settings.write(on_delay_field(1), 1.0))
        self.assertEqual(self.settings.value(on_delay_field(1)), 0.0)


class RelaySettingsPowerOnSceneTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bus = _Bus()
        self.settings = RelaySettings(self.bus, RELAY, CHANNELS, ("power_on_scene",))
        self.addCleanup(self.settings.close)

    def _feed(self, code, payload):
        self.settings._telegram_received_cb(_telegram(code, payload))

    def _sent(self):
        return [
            (t.operate_code, list(t.payload))
            for t in self.bus.network_interface.telegrams
        ]

    async def test_module_scoped_fields_are_a_single_value(self):
        self._feed(OperateCode.ReadTypeOfZoneWhenPowerOnResponse, [1])
        self._feed(OperateCode.ReadSceneNoOfEveryZoneWhenPowerOnResponse, [7])
        self.assertTrue(self.settings.value(POWER_ON_SCENE_ENABLED_FIELD))
        self.assertEqual(self.settings.value(POWER_ON_SCENE_ID_FIELD), 7)
        build = self.settings.build_write_payload
        self.assertEqual(build(POWER_ON_SCENE_ID_FIELD, 3), [3])
        self.assertEqual(build(POWER_ON_SCENE_ENABLED_FIELD, False), [0])

    async def test_other_blocks_are_not_enabled(self):
        self.assertFalse(self.settings.loaded(on_delay_field(1)))
        with self.assertRaises(RuntimeError):
            self.settings.build_write_payload(on_delay_field(1), 1)


if __name__ == "__main__":
    unittest.main()
