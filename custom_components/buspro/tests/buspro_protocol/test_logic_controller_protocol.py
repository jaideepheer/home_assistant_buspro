"""Regression tests for HDL logic-controller diagnostics."""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).parents[2]))

from pybuspro.core.telegram import Telegram  # noqa: E402
from pybuspro.devices.logic_controller import (  # noqa: E402
    MAX_LOGIC_GROUP,
    MIN_LOGIC_GROUP,
    LogicControllerDiagnostics,
    decode_firmware_version,
    decode_logic_group_remark,
    encode_logic_group_remark,
)
from pybuspro.helpers.enums import OperateCode  # noqa: E402


class _Network:
    def __init__(self):
        self.telegrams = []

    async def send_telegram(self, telegram):
        self.telegrams.append(telegram)


class _Bus:
    def __init__(self, loop):
        self.loop = loop
        self.network_interface = _Network()
        self.callbacks = []

    def register_telegram_received_device_cb(self, callback, address, postfix=None):
        self.callbacks.append((callback, tuple(address), postfix))

    def unregister_telegram_received_device_cb(self, callback, address, postfix=None):
        self.callbacks.remove((callback, tuple(address), postfix))


class LogicControllerDiagnosticsTest(unittest.IsolatedAsyncioTestCase):
    async def test_response_updates_shared_diagnostics_and_listeners(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(
            bus, (2, 2), initial_refresh_delay=3600
        )
        telegrams = []
        updates = []

        diagnostics.register_telegram_cb(telegrams.append)

        async def updated(_device):
            updates.append(True)

        diagnostics.register_device_updated_cb(updated)
        response = Telegram()
        response.source_address = (2, 2)
        response.target_address = (2, 0)
        response.operate_code = OperateCode.ReadFirmwareVersionResponse
        response.payload = list(b"1.2.3\x00")
        diagnostics._telegram_received_cb(response)
        await asyncio.sleep(0)

        self.assertTrue(diagnostics.online)
        self.assertEqual(diagnostics.firmware_version, "1.2.3")
        self.assertIsNotNone(diagnostics.last_seen)
        self.assertEqual(telegrams, [response])
        self.assertEqual(updates, [True])
        diagnostics.close()

    async def test_refresh_uses_only_read_only_diagnostic_query(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(
            bus, (2, 2), initial_refresh_delay=3600
        )
        diagnostics._firmware_version = "known"
        diagnostics._last_firmware_query = asyncio.get_running_loop().time()
        await diagnostics.refresh()

        self.assertEqual(len(bus.network_interface.telegrams), 1)
        self.assertEqual(
            bus.network_interface.telegrams[0].operate_code,
            OperateCode.IsDeviceOnline,
        )
        diagnostics.close()

    def test_firmware_decoder_supports_text_and_numeric_payloads(self):
        self.assertEqual(decode_firmware_version(b"V1.4\x00"), "V1.4")
        self.assertEqual(decode_firmware_version([1, 4, 2]), "1.4.2")


class LogicGroupRemarkCodecTest(unittest.TestCase):
    """Opcodes 0xDA2C/0xDA2E - payload [0, group, remark(20 bytes ASCII)]."""

    def test_round_trip(self):
        payload = encode_logic_group_remark(3, "Lighting")
        group, remark = decode_logic_group_remark(payload)
        self.assertEqual(group, 3)
        self.assertEqual(remark, "Lighting")

    def test_header_bytes(self):
        payload = encode_logic_group_remark(7, "x")
        self.assertEqual(payload[0], 0)
        self.assertEqual(payload[1], 7)

    def test_remark_padded_and_truncated(self):
        self.assertEqual(bytes(encode_logic_group_remark(1, "hi")[2:]), b"hi" + b"\x00" * 18)
        self.assertEqual(bytes(encode_logic_group_remark(1, "x" * 30)[2:]), b"x" * 20)

    def test_short_payload_returns_none(self):
        self.assertIsNone(decode_logic_group_remark([0, 1]))


class LogicControllerEquipmentEnableTest(unittest.IsolatedAsyncioTestCase):
    async def test_read_sends_type_byte(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(bus, (2, 2), initial_refresh_delay=3600)

        await diagnostics.read_equipment_enable()

        self.assertEqual(len(bus.network_interface.telegrams), 1)
        sent = bus.network_interface.telegrams[0]
        self.assertEqual(sent.operate_code, OperateCode.ReadLogicEquipmentEnable)
        self.assertEqual(sent.payload, [1])
        diagnostics.close()

    async def test_response_sets_equipment_enable_and_notifies(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(bus, (2, 2), initial_refresh_delay=3600)
        response = Telegram()
        response.source_address = (2, 2)
        response.operate_code = OperateCode.ReadLogicEquipmentEnableResponse
        response.payload = [1]

        diagnostics._telegram_received_cb(response)

        self.assertTrue(diagnostics.equipment_enable)
        diagnostics.close()

    async def test_response_disabled(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(bus, (2, 2), initial_refresh_delay=3600)
        response = Telegram()
        response.source_address = (2, 2)
        response.operate_code = OperateCode.ReadLogicEquipmentEnableResponse
        response.payload = [0]

        diagnostics._telegram_received_cb(response)

        self.assertFalse(diagnostics.equipment_enable)
        diagnostics.close()

    async def test_write_sends_type_and_flag_and_updates_locally(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(bus, (2, 2), initial_refresh_delay=3600)

        await diagnostics.write_equipment_enable(True)

        self.assertEqual(len(bus.network_interface.telegrams), 1)
        sent = bus.network_interface.telegrams[0]
        self.assertEqual(sent.operate_code, OperateCode.WriteLogicEquipmentEnable)
        # Enable byte is 0xFF (OnOff.ON), not plain 1 - confirmed against
        # HDL Setup Tool's FrmMHRCU.cs chbEnable_CheckedChanged, which sets
        # EquipmentEnable = byte.MaxValue(255) before sending this opcode.
        self.assertEqual(sent.payload, [1, 255])
        self.assertTrue(diagnostics.equipment_enable)
        diagnostics.close()

    async def test_write_false_sends_zero_flag(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(bus, (2, 2), initial_refresh_delay=3600)

        await diagnostics.write_equipment_enable(False)

        self.assertEqual(bus.network_interface.telegrams[0].payload, [1, 0])
        self.assertFalse(diagnostics.equipment_enable)
        diagnostics.close()


class LogicControllerGroupRemarkTest(unittest.IsolatedAsyncioTestCase):
    async def test_read_sends_header_bytes(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(bus, (2, 2), initial_refresh_delay=3600)

        await diagnostics.read_group_remark(5)

        sent = bus.network_interface.telegrams[0]
        self.assertEqual(sent.operate_code, OperateCode.ReadLogicGroupRemark)
        self.assertEqual(sent.payload, [0, 5])
        diagnostics.close()

    async def test_response_stores_remark_for_its_own_group_only(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(bus, (2, 2), initial_refresh_delay=3600)
        response = Telegram()
        response.source_address = (2, 2)
        response.operate_code = OperateCode.ReadLogicGroupRemarkResponse
        response.payload = encode_logic_group_remark(4, "Climate")

        diagnostics._telegram_received_cb(response)

        self.assertEqual(diagnostics.group_remark(4), "Climate")
        self.assertIsNone(diagnostics.group_remark(5))
        diagnostics.close()

    async def test_write_sends_full_payload_and_updates_locally(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(bus, (2, 2), initial_refresh_delay=3600)

        await diagnostics.write_group_remark(9, "Security")

        sent = bus.network_interface.telegrams[0]
        self.assertEqual(sent.operate_code, OperateCode.WriteLogicGroupRemark)
        self.assertEqual(sent.payload, encode_logic_group_remark(9, "Security"))
        self.assertEqual(diagnostics.group_remark(9), "Security")
        diagnostics.close()


class LogicControllerSettingsStartupReadTest(unittest.IsolatedAsyncioTestCase):
    """The one-shot startup read fetches the equipment-enable flag and
    every one of the 12 logic groups' remarks, spaced apart rather than
    bursting them all at once.

    ``_read_settings_once`` is called directly here (not via the
    constructor's own background task) with a large
    ``initial_refresh_delay`` so the background ``_refresh_loop`` - a
    genuinely infinite ``while not self._closed`` poll, fine with a real
    60s sleep but not with a sleep squashed to ~0 for this test - never
    runs concurrently with it.
    """

    async def test_reads_equipment_enable_and_all_twelve_groups(self):
        bus = _Bus(asyncio.get_running_loop())
        diagnostics = LogicControllerDiagnostics(bus, (2, 2), initial_refresh_delay=3600)
        # Cancel the constructor's own background tasks first - they have
        # not run a single line yet (asyncio.ensure_future only schedules
        # them), so leaving them pending would let their still-unexecuted
        # "await asyncio.sleep(3600)" pick up the patched fast sleep below
        # and fire for real, double-sending every read this test counts.
        diagnostics._refresh_task.cancel()
        diagnostics._settings_read_task.cancel()
        bus.network_interface.telegrams.clear()

        real_sleep = asyncio.sleep

        async def _fast_sleep(_seconds):
            await real_sleep(0)

        with patch("asyncio.sleep", side_effect=_fast_sleep):
            await diagnostics._read_settings_once(0)

        codes = [t.operate_code for t in bus.network_interface.telegrams]
        self.assertEqual(codes.count(OperateCode.ReadLogicEquipmentEnable), 1)
        self.assertEqual(
            codes.count(OperateCode.ReadLogicGroupRemark),
            MAX_LOGIC_GROUP - MIN_LOGIC_GROUP + 1,
        )
        group_payloads = {
            t.payload[1]
            for t in bus.network_interface.telegrams
            if t.operate_code == OperateCode.ReadLogicGroupRemark
        }
        self.assertEqual(group_payloads, set(range(MIN_LOGIC_GROUP, MAX_LOGIC_GROUP + 1)))
        diagnostics.close()


if __name__ == "__main__":
    unittest.main()
