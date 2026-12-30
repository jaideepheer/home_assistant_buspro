"""Tests for PanelWakeTrigger telegram parsing (BasicInfo[18] via
ReadPanelBehaviour/ReadPanelLevels - see pybuspro/devices/panel_wake_trigger.py)."""

import unittest
from unittest.mock import MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.core.telegram import Telegram
from custom_components.buspro.pybuspro.helpers.enums import OperateCode
from custom_components.buspro.pybuspro.devices.panel_wake_trigger import (
    PanelWakeTrigger,
)

CLIENT_ADDRESS = (1, 100)
DEVICE_ADDRESS = (1, 10)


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


def _make_device():
    buspro = MagicMock()
    buspro.client_address = CLIENT_ADDRESS
    with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
        device = PanelWakeTrigger(buspro, DEVICE_ADDRESS)
    device._call_device_updated = MagicMock()
    return device


class TestPanelWakeTriggerParsing(unittest.TestCase):
    def setUp(self):
        self._patcher = patch("asyncio.ensure_future", side_effect=_no_op_ensure_future)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()

    def test_behaviour_response_sets_basic_info_18(self):
        device = _make_device()
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelBehaviourResponse, [10, 0, 1, 20, 0, 1])
        )
        # Only behaviour received so far - value not confirmed loaded yet.
        self.assertEqual(device._basic_info_18, 1)
        self.assertTrue(device.value)

    def test_value_is_none_until_behaviour_received(self):
        device = _make_device()
        self.assertIsNone(device.value)

    def test_short_behaviour_payload_ignored(self):
        device = _make_device()
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelBehaviourResponse, [10, 0, 1, 20, 0])
        )
        self.assertIsNone(device.value)

    def test_levels_response_sets_basic_info_2(self):
        device = _make_device()
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelLevelsResponse, [100, 100])
        )
        self.assertEqual(device._basic_info_2, 100)
        self.assertTrue(device._levels_received)

    def test_status_received_requires_both_reads(self):
        device = _make_device()
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelBehaviourResponse, [10, 0, 1, 20, 0, 1])
        )
        self.assertFalse(device._status_received)
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelLevelsResponse, [100, 100])
        )
        self.assertTrue(device._status_received)

    def test_unknown_opcode_ignored(self):
        device = _make_device()
        device._telegram_received_cb(
            _telegram(OperateCode.BroadcastTemperatureResponse, [10, 0, 1, 20, 0, 1])
        )
        self.assertIsNone(device.value)


class _FakeBus:
    """Minimal real object (not MagicMock) so Control.send()'s
    getattr(self._buspro, "_query_dedup", None) genuinely sees None
    instead of an auto-created mock attribute."""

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


class TestPanelWakeTriggerCommands(unittest.IsolatedAsyncioTestCase):
    async def test_read_value_sends_behaviour_then_levels(self):
        buspro = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = PanelWakeTrigger(buspro, DEVICE_ADDRESS)
        buspro.sent.clear()
        await device.read_value()
        self.assertEqual(len(buspro.sent), 2)
        self.assertEqual(buspro.sent[0].operate_code, OperateCode.ReadPanelBehaviour)
        self.assertEqual(buspro.sent[1].operate_code, OperateCode.ReadPanelLevels)

    async def test_control_value_raises_before_both_reads(self):
        buspro = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = PanelWakeTrigger(buspro, DEVICE_ADDRESS)
        with self.assertRaises(RuntimeError):
            await device.control_value(True)

    async def test_control_value_sends_full_write_buffer(self):
        buspro = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = PanelWakeTrigger(buspro, DEVICE_ADDRESS)
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelBehaviourResponse, [10, 0, 1, 20, 0, 0])
        )
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelLevelsResponse, [100, 100])
        )
        buspro.sent.clear()
        await device.control_value(True)
        sent = buspro.sent[-1]
        self.assertEqual(sent.operate_code, OperateCode.WritePanelBehaviour)
        self.assertEqual(sent.payload, [10, 0, 1, 20, 0, 1, 100, 0, 0, 0])

    async def test_control_value_updates_local_value_optimistically(self):
        """Regression: WritePanelBehaviourResponse is a bare ack with no
        echoed value, so a successful write must patch local state itself -
        otherwise the entity keeps showing the pre-write value until the
        next independent read (the real bug this test guards against)."""
        buspro = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = PanelWakeTrigger(buspro, DEVICE_ADDRESS)
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelBehaviourResponse, [10, 0, 1, 20, 0, 0])
        )
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelLevelsResponse, [100, 100])
        )
        self.assertFalse(device.value)
        await device.control_value(True)
        self.assertTrue(device.value)


if __name__ == "__main__":
    unittest.main()
