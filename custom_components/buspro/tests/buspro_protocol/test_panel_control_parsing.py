"""Tests for PanelControl telegram parsing (panel lock, not AC - see
pybuspro/devices/panel_control.py)."""

import unittest
from unittest.mock import MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.core.telegram import Telegram
from custom_components.buspro.pybuspro.helpers.enums import (
    OperateCode,
    PanelControlCommand,
)
from custom_components.buspro.pybuspro.devices.panel_control import PanelControl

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


def _make_panel_control():
    buspro = MagicMock()
    buspro.client_address = CLIENT_ADDRESS
    with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
        device = PanelControl(buspro, DEVICE_ADDRESS)
    device._call_device_updated = MagicMock()
    return device


class TestPanelControlReadPanelACResponse(unittest.TestCase):
    """Opcode 0xE3DB — shared with Climate's AC status, but command byte 2
    (PanelControlCommand.LOCK) is the panel's own lock state, never an AC
    field (PanelACCommand never uses 2)."""

    def setUp(self):
        self._patcher = patch("asyncio.ensure_future", side_effect=_no_op_ensure_future)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()

    def test_lock_command_sets_locked_true(self):
        device = _make_panel_control()
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelControlCommand.LOCK.value, 1])
        )
        self.assertTrue(device.locked)
        self.assertTrue(device._status_received)
        device._call_device_updated.assert_called_once()

    def test_lock_command_sets_locked_false(self):
        device = _make_panel_control()
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelControlCommand.LOCK.value, 0])
        )
        self.assertFalse(device.locked)

    def test_control_response_also_updates_lock(self):
        device = _make_panel_control()
        device._telegram_received_cb(
            _telegram(OperateCode.ControlPanelACResponse, [PanelControlCommand.LOCK.value, 1])
        )
        self.assertTrue(device.locked)

    def test_unrelated_command_is_ignored(self):
        """A real AC status/mode/temperature reply (command 3/4/6) must not
        be mistaken for the lock field - this is the exact class of bug
        that locked two real panels (see CHANGELOG)."""
        device = _make_panel_control()
        device._telegram_received_cb(_telegram(OperateCode.ReadPanelACResponse, [3, 1]))
        self.assertIsNone(device.locked)
        device._call_device_updated.assert_not_called()

    def test_short_payload_ignored(self):
        device = _make_panel_control()
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelControlCommand.LOCK.value])
        )
        self.assertIsNone(device.locked)

    def test_other_opcode_ignored(self):
        device = _make_panel_control()
        device._telegram_received_cb(
            _telegram(OperateCode.BroadcastTemperatureResponse, [PanelControlCommand.LOCK.value, 1])
        )
        self.assertIsNone(device.locked)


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


class TestPanelControlCommands(unittest.IsolatedAsyncioTestCase):
    async def test_read_lock_sends_the_right_request(self):
        buspro = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = PanelControl(buspro, DEVICE_ADDRESS)
        await device.read_lock()
        sent = buspro.sent[-1]
        self.assertEqual(sent.operate_code, OperateCode.ReadPanelAC)
        self.assertEqual(sent.payload, [PanelControlCommand.LOCK.value])

    async def test_control_lock_sends_the_right_request(self):
        buspro = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = PanelControl(buspro, DEVICE_ADDRESS)
        # No confirmation configured -> control_lock sends once and returns,
        # same default as Climate's control_ac_* methods.
        await device.control_lock(True)
        sent = buspro.sent[-1]
        self.assertEqual(sent.operate_code, OperateCode.ControlPanelAC)
        self.assertEqual(sent.payload, [PanelControlCommand.LOCK.value, 1])

        await device.control_lock(False)
        sent = buspro.sent[-1]
        self.assertEqual(sent.payload, [PanelControlCommand.LOCK.value, 0])


if __name__ == "__main__":
    unittest.main()
