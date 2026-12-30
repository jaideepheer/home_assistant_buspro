"""Tests for UniversalSwitch telegram parsing."""

import unittest
from unittest.mock import MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.core.telegram import Telegram
from custom_components.buspro.pybuspro.helpers.enums import OperateCode
from custom_components.buspro.pybuspro.devices.universal_switch import (
    UniversalSwitch,
    UniversalSwitchAutoOff,
    decode_universal_switch_auto_off,
    encode_universal_switch_auto_off,
)

CLIENT_ADDRESS = (1, 100)
DEVICE_ADDRESS = (1, 10)
SWITCH_NUMBER = 3


def _no_op_ensure_future(coro):
    try:
        coro.close()
    except AttributeError:
        pass
    return MagicMock(done=lambda: True, cancel=lambda: None)


def _telegram(operate_code, payload, target_address=None, source_address=None):
    t = Telegram()
    t.operate_code = operate_code
    t.payload = payload
    t.target_address = target_address or (0, 0)
    t.source_address = source_address or DEVICE_ADDRESS
    return t


def _make_universal_switch(switch_number=SWITCH_NUMBER):
    buspro = MagicMock()
    buspro.client_address = CLIENT_ADDRESS
    with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
        device = UniversalSwitch(buspro, DEVICE_ADDRESS, switch_number=switch_number)
    device._call_device_updated = MagicMock()
    return device


class _FakeBus:
    """Minimal real object (not MagicMock) so Control.send()'s
    getattr(self._buspro, "_query_dedup", None) genuinely sees None
    instead of an auto-created mock attribute - needed for any opcode in
    control.py's _QUERY_CODES (e.g. ReadStatusOfUniversalSwitch,
    ReadUniversalSwitchAutoOff)."""

    def __init__(self):
        self.client_address = CLIENT_ADDRESS
        self.network_interface = self
        self.sent = []

    async def send_telegram(self, telegram):
        self.sent.append(telegram)

    def register_telegram_received_device_cb(self, callback, address, postfix=None):
        pass

    def unregister_telegram_received_device_cb(self, callback, address, postfix=None):
        pass


class TestUniversalSwitchControlResponse(unittest.TestCase):
    """Opcode 0xE01D — universal switch control echo.
    payload[0]=switch_number, payload[1]=status.
    Guard: payload[0] == self._switch_number.
    """

    def setUp(self):
        self._patcher = patch("asyncio.ensure_future", side_effect=_no_op_ensure_future)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()

    def test_matching_switch_on(self):
        device = _make_universal_switch()
        device._telegram_received_cb(_telegram(OperateCode.UniversalSwitchControlResponse,
                                               [SWITCH_NUMBER, 1]))
        self.assertEqual(device._switch_status, 1)
        self.assertTrue(device.is_on)

    def test_matching_switch_off(self):
        device = _make_universal_switch()
        device._switch_status = 1
        device._telegram_received_cb(_telegram(OperateCode.UniversalSwitchControlResponse,
                                               [SWITCH_NUMBER, 0]))
        self.assertEqual(device._switch_status, 0)
        self.assertFalse(device.is_on)

    def test_non_matching_switch_ignored(self):
        device = _make_universal_switch()
        device._telegram_received_cb(_telegram(OperateCode.UniversalSwitchControlResponse,
                                               [SWITCH_NUMBER + 1, 1]))
        device._call_device_updated.assert_not_called()

    def test_switch_number_1(self):
        device = _make_universal_switch(switch_number=1)
        device._telegram_received_cb(_telegram(OperateCode.UniversalSwitchControlResponse, [1, 1]))
        self.assertTrue(device.is_on)

    def test_device_updated_called_on_match(self):
        device = _make_universal_switch()
        device._telegram_received_cb(_telegram(OperateCode.UniversalSwitchControlResponse,
                                               [SWITCH_NUMBER, 1]))
        device._call_device_updated.assert_called_once()


class TestUniversalSwitchReadStatusResponse(unittest.TestCase):
    """Opcode 0xE019 — universal switch status read.
    payload[0]=switch_number, payload[1]=status (same layout as 0xE01D).
    Guard: payload[0] == self._switch_number.
    """

    def setUp(self):
        self._patcher = patch("asyncio.ensure_future", side_effect=_no_op_ensure_future)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()

    def test_own_switch_on(self):
        device = _make_universal_switch(switch_number=3)
        device._telegram_received_cb(_telegram(OperateCode.ReadStatusOfUniversalSwitchResponse,
                                               [3, 1]))
        self.assertEqual(device._switch_status, 1)
        self.assertTrue(device.is_on)
        device._call_device_updated.assert_called_once()

    def test_own_switch_off(self):
        device = _make_universal_switch(switch_number=2)
        device._switch_status = 1
        device._telegram_received_cb(_telegram(OperateCode.ReadStatusOfUniversalSwitchResponse,
                                               [2, 0]))
        self.assertEqual(device._switch_status, 0)
        self.assertFalse(device.is_on)

    def test_reply_for_higher_switch_ignored(self):
        """A reply for switch 4 must not overwrite switches 1-3 (old "<=" bug)."""
        device = _make_universal_switch(switch_number=1)
        device._telegram_received_cb(_telegram(OperateCode.ReadStatusOfUniversalSwitchResponse,
                                               [4, 1]))
        device._call_device_updated.assert_not_called()
        self.assertFalse(device.is_on)

    def test_reply_for_lower_switch_ignored(self):
        device = _make_universal_switch(switch_number=5)
        device._telegram_received_cb(_telegram(OperateCode.ReadStatusOfUniversalSwitchResponse,
                                               [3, 1]))
        device._call_device_updated.assert_not_called()

    def test_short_payload_ignored(self):
        device = _make_universal_switch(switch_number=3)
        device._telegram_received_cb(_telegram(OperateCode.ReadStatusOfUniversalSwitchResponse,
                                               [3]))
        device._call_device_updated.assert_not_called()


class TestUniversalSwitchChannelNumber(unittest.TestCase):
    """``channel_number`` lets a generic switch entity label the entity the
    same way it already does for a relay channel, without a device-type
    special case."""

    def setUp(self):
        self._patcher = patch("asyncio.ensure_future", side_effect=_no_op_ensure_future)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()

    def test_channel_number_is_the_switch_number(self):
        device = _make_universal_switch(switch_number=7)
        self.assertEqual(device.channel_number, 7)


class TestUniversalSwitchSet(unittest.TestCase):
    """set_on/set_off keep the raw status, so is_on follows them."""

    def test_set_off_reports_off(self):
        import asyncio

        device = _make_universal_switch()
        sent = []

        async def _send(telegram):
            sent.append(telegram)

        device._buspro.network_interface.send_telegram = _send
        asyncio.run(device.set_on())
        self.assertTrue(device.is_on)
        asyncio.run(device.set_off())
        self.assertFalse(device.is_on)
        self.assertEqual([t.payload for t in sent], [[SWITCH_NUMBER, 255], [SWITCH_NUMBER, 0]])


class TestUniversalSwitchReadStatusPublicMethod(unittest.TestCase):
    """``read_status()`` used to raise ``NotImplementedError``; it now
    reuses the same internal read the device already sends once at
    startup, so a periodic reconcile poll can call it too."""

    def setUp(self):
        self._patcher = patch("asyncio.ensure_future", side_effect=_no_op_ensure_future)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()

    def test_read_status_sends_read_status_of_universal_switch(self):
        import asyncio

        bus = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = UniversalSwitch(bus, DEVICE_ADDRESS, switch_number=4)
        bus.sent.clear()
        asyncio.run(device.read_status())

        self.assertEqual(len(bus.sent), 1)
        self.assertEqual(bus.sent[0].operate_code, OperateCode.ReadStatusOfUniversalSwitch)
        self.assertEqual(bus.sent[0].payload, [4])


def _make_auto_off(device_address=DEVICE_ADDRESS):
    buspro = MagicMock()
    buspro.client_address = CLIENT_ADDRESS
    with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
        device = UniversalSwitchAutoOff(buspro, device_address)
    device._call_device_updated = MagicMock()
    return device


class TestDecodeUniversalSwitchAutoOff(unittest.TestCase):
    """Opcodes 0x160A/0x160C - payload
    [id, remark(20 bytes ASCII), isAutoOff(1 byte), autoOffDelay(2 bytes BE)].
    """

    def test_round_trip(self):
        payload = encode_universal_switch_auto_off(201, "Kitchen PIR", True, 90)
        uv_id, value = decode_universal_switch_auto_off(payload)
        self.assertEqual(uv_id, 201)
        self.assertEqual(
            value, {"remark": "Kitchen PIR", "auto_off": True, "delay_seconds": 90}
        )

    def test_delay_encoded_big_endian(self):
        payload = encode_universal_switch_auto_off(205, "", False, 300)
        self.assertEqual(payload[-2:], [1, 44])  # 300 = 1*256 + 44

    def test_remark_truncated_to_20_bytes(self):
        payload = encode_universal_switch_auto_off(201, "x" * 30, False, 0)
        self.assertEqual(bytes(payload[1:21]), b"x" * 20)

    def test_remark_padded_with_nulls(self):
        payload = encode_universal_switch_auto_off(201, "hi", False, 0)
        self.assertEqual(bytes(payload[1:21]), b"hi" + b"\x00" * 18)

    def test_delay_clamped_to_3600_on_write(self):
        payload = encode_universal_switch_auto_off(201, "", True, 999999)
        self.assertEqual(payload[-2] * 256 + payload[-1], 3600)

    def test_delay_above_3600_decodes_to_one_second(self):
        # Firmware quirk (MSOUT.cs DownloadSensorInfosToDevice): a decoded
        # delay above 3600s is reported as 1s, not clamped to 3600s.
        payload = [201] + [0] * 20 + [1, 0xFF, 0xFF]
        _, value = decode_universal_switch_auto_off(payload)
        self.assertEqual(value["delay_seconds"], 1)

    def test_auto_off_flag_decoded(self):
        payload = [201] + [0] * 20 + [1, 0, 10]
        _, value = decode_universal_switch_auto_off(payload)
        self.assertTrue(value["auto_off"])
        payload[21] = 0
        _, value = decode_universal_switch_auto_off(payload)
        self.assertFalse(value["auto_off"])

    def test_short_payload_returns_none(self):
        self.assertIsNone(decode_universal_switch_auto_off([201, 1, 2]))


class TestUniversalSwitchAutoOffRead(unittest.TestCase):
    def setUp(self):
        self._patcher = patch("asyncio.ensure_future", side_effect=_no_op_ensure_future)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()

    def test_read_sends_id_payload(self):
        import asyncio

        bus = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = UniversalSwitchAutoOff(bus, DEVICE_ADDRESS)
        bus.sent.clear()
        asyncio.run(device.read(201))

        self.assertEqual(len(bus.sent), 1)
        self.assertEqual(bus.sent[0].operate_code, OperateCode.ReadUniversalSwitchAutoOff)
        self.assertEqual(bus.sent[0].payload, [201])

    def test_response_stored_and_value_available(self):
        device = _make_auto_off()
        payload = encode_universal_switch_auto_off(201, "Hall PIR", True, 60)
        t = _telegram(
            OperateCode.ReadUniversalSwitchAutoOffResponse,
            payload,
            source_address=DEVICE_ADDRESS,
        )
        device._telegram_received_cb(t)
        self.assertEqual(
            device.value(201),
            {"remark": "Hall PIR", "auto_off": True, "delay_seconds": 60},
        )
        device._call_device_updated.assert_called_once()

    def test_wrong_source_address_ignored(self):
        device = _make_auto_off()
        payload = encode_universal_switch_auto_off(201, "x", True, 60)
        t = _telegram(
            OperateCode.ReadUniversalSwitchAutoOffResponse,
            payload,
            source_address=(9, 9),
        )
        device._telegram_received_cb(t)
        self.assertIsNone(device.value(201))

    def test_other_ids_unaffected(self):
        device = _make_auto_off()
        payload = encode_universal_switch_auto_off(202, "x", False, 5)
        t = _telegram(
            OperateCode.ReadUniversalSwitchAutoOffResponse,
            payload,
            source_address=DEVICE_ADDRESS,
        )
        device._telegram_received_cb(t)
        self.assertIsNone(device.value(201))
        self.assertIsNotNone(device.value(202))


class TestUniversalSwitchAutoOffWrite(unittest.TestCase):
    def setUp(self):
        self._patcher = patch("asyncio.ensure_future", side_effect=_no_op_ensure_future)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()

    def test_write_sends_full_payload_and_updates_local_value(self):
        import asyncio

        device = _make_auto_off()
        sent = []

        async def _send(telegram):
            sent.append(telegram)

        device._buspro.network_interface.send_telegram = _send
        asyncio.run(device.write(205, "Landing", True, 45))

        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0].operate_code, OperateCode.WriteUniversalSwitchAutoOff)
        self.assertEqual(
            sent[0].payload, encode_universal_switch_auto_off(205, "Landing", True, 45)
        )
        self.assertEqual(
            device.value(205),
            {"remark": "Landing", "auto_off": True, "delay_seconds": 45},
        )


if __name__ == "__main__":
    unittest.main()
