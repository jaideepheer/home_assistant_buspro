"""Curtain/cover channel settings (0xE800-0xE80C, 0xF00E-0xF011).

Opcodes and payload layout are taken from HDL Buspro Setup Tool's
``BasicCurtain.cs``: each request/reply carries the channel (curtain) ID as
its first byte.
"""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from pybuspro.core.telegram import Telegram  # noqa: E402
from pybuspro.devices.cover_settings import (  # noqa: E402
    CurtainSettings,
    NAME_LENGTH,
    off_delay_field,
    on_delay_field,
    remark_field,
    run_time_field,
)
from pybuspro.helpers.enums import OperateCode  # noqa: E402

CURTAIN = (1, 10)


def _name_bytes(text):
    encoded = text.encode("cp1251")
    return list(encoded) + [0] * (NAME_LENGTH - len(encoded))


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


def _telegram(operate_code, payload, source=CURTAIN):
    telegram = Telegram()
    telegram.operate_code = operate_code
    telegram.source_address = source
    telegram.target_address = (200, 200)
    telegram.payload = payload
    return telegram


class CurtainSettingsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bus = _Bus()
        self.settings = CurtainSettings(self.bus, CURTAIN, 2)
        self.addCleanup(self.settings.close)

    def _feed(self, code, payload, source=CURTAIN):
        self.settings._telegram_received_cb(_telegram(code, payload, source))

    def _sent(self):
        return [
            (t.operate_code, list(t.payload))
            for t in self.bus.network_interface.telegrams
        ]

    async def test_run_time_read_response_is_decoded(self):
        self.assertFalse(self.settings.loaded(run_time_field(1)))
        self._feed(OperateCode.ReadCurtainRunTimeResponse, [1, 0x00, 0x1E])  # 30s
        self._feed(OperateCode.ReadCurtainRunTimeResponse, [2, 0x01, 0x2C])  # 300s
        self.assertEqual(self.settings.value(run_time_field(1)), 30)
        self.assertEqual(self.settings.value(run_time_field(2)), 300)

    async def test_on_off_delay_read_responses_are_decoded(self):
        self._feed(OperateCode.ReadCurtainOnDelayResponse, [1, 0x00, 0x05])
        self._feed(OperateCode.ReadCurtainOffDelayResponse, [1, 0x00, 0x03])
        self.assertEqual(self.settings.value(on_delay_field(1)), 5)
        self.assertEqual(self.settings.value(off_delay_field(1)), 3)

    async def test_remark_read_response_is_decoded(self):
        self._feed(
            OperateCode.ReadChannelRemarkResponse, [1] + _name_bytes("Living Room")
        )
        self.assertEqual(self.settings.value(remark_field(1)), "Living Room")

    async def test_ignores_other_sources_and_malformed_replies(self):
        self._feed(OperateCode.ReadCurtainRunTimeResponse, [1, 0, 30], source=(2, 99))
        self._feed(OperateCode.ReadCurtainRunTimeResponse, [1])  # too short
        self._feed(OperateCode.ReadCurtainRunTimeResponse, [3, 0, 30])  # bad channel
        self._feed(OperateCode.ReadChannelRemarkResponse, [1] + [0] * 5)  # too short
        for field in (run_time_field(1), remark_field(1)):
            self.assertFalse(self.settings.loaded(field), field)
            self.assertIsNone(self.settings.value(field))

    async def test_single_read_matches_setup_tool_request(self):
        await self.settings.read(("run_time", 1))
        self.assertEqual(self._sent(), [(OperateCode.ReadCurtainRunTime, [1])])

    async def test_read_all_requests_every_block_and_channel(self):
        import pybuspro.devices.cover_settings as cover_settings_module

        original = cover_settings_module._READ_SPACING_SECONDS
        cover_settings_module._READ_SPACING_SECONDS = 0
        self.addCleanup(
            setattr, cover_settings_module, "_READ_SPACING_SECONDS", original
        )
        await self.settings.read()
        sent = self._sent()
        self.assertEqual(len(sent), 2 * 4)  # 2 channels x 4 blocks
        self.assertIn((OperateCode.ReadCurtainRunTime, [1]), sent)
        self.assertIn((OperateCode.ReadChannelRemark, [2]), sent)

    async def test_write_payloads_match_setup_tool(self):
        build = self.settings.build_write_payload
        self.assertEqual(build(run_time_field(1), 30), [1, 0, 30])
        self.assertEqual(build(on_delay_field(2), 300), [2, 1, 0x2C])
        self.assertEqual(build(off_delay_field(1), 0), [1, 0, 0])
        self.assertEqual(
            build(remark_field(1), "Living Room"), [1] + _name_bytes("Living Room")
        )

    async def test_write_validation(self):
        with self.assertRaises(ValueError):
            self.settings.build_write_payload(run_time_field(1), 70000)
        with self.assertRaises(ValueError):
            self.settings.build_write_payload(run_time_field(3), 10)
        with self.assertRaises(ValueError):
            self.settings.build_write_payload(remark_field(1), "x" * 25)

    async def test_off_delay_not_enabled_is_rejected(self):
        settings = CurtainSettings(
            self.bus, CURTAIN, 2, ("run_time", "on_delay", "remark")
        )
        self.addCleanup(settings.close)
        with self.assertRaises(RuntimeError):
            settings.build_write_payload(off_delay_field(1), 5)
        self._feed_into(settings, OperateCode.ReadCurtainOffDelayResponse, [1, 0, 5])
        self.assertFalse(settings.loaded(off_delay_field(1)))

    def _feed_into(self, settings, code, payload, source=CURTAIN):
        settings._telegram_received_cb(_telegram(code, payload, source))

    async def _write_with_ack(self, field, value, ack_code, ack_payload):
        async def _ack():
            await asyncio.sleep(0)
            self._feed(ack_code, ack_payload)

        ack = asyncio.ensure_future(_ack())
        result = await self.settings.write(field, value)
        await ack
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return result

    async def test_write_waits_for_ack_and_rereads(self):
        ok = await self._write_with_ack(
            run_time_field(2), 45, OperateCode.WriteCurtainRunTimeResponse, [2, 0, 45]
        )
        self.assertTrue(ok)
        sent = self._sent()
        self.assertEqual(sent[0], (OperateCode.WriteCurtainRunTime, [2, 0, 45]))
        self.assertEqual(sent[1], (OperateCode.ReadCurtainRunTime, [2]))
        self.assertEqual(self.settings.value(run_time_field(2)), 45)

    async def test_remark_write_waits_for_ack(self):
        ok = await self._write_with_ack(
            remark_field(1),
            "Office",
            OperateCode.WriteChannelRemarkResponse,
            [1] + _name_bytes("Office"),
        )
        self.assertTrue(ok)
        self.assertEqual(self.settings.value(remark_field(1)), "Office")

    async def test_no_reply_times_out(self):
        import pybuspro.devices.cover_settings as cover_settings_module

        original = cover_settings_module._WRITE_TIMEOUT_SECONDS
        cover_settings_module._WRITE_TIMEOUT_SECONDS = 0.01
        self.addCleanup(
            setattr, cover_settings_module, "_WRITE_TIMEOUT_SECONDS", original
        )
        self.assertFalse(await self.settings.write(run_time_field(1), 10))
        self.assertIsNone(self.settings.value(run_time_field(1)))


if __name__ == "__main__":
    unittest.main()
