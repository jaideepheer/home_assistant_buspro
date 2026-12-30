"""Tests for PanelControl telegram parsing (panel lock/backlight, not AC
- see pybuspro/devices/panel_control.py)."""

import unittest
from unittest.mock import MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.core.telegram import Telegram
from custom_components.buspro.pybuspro.helpers.enums import (
    OperateCode,
    PanelACCommand,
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


def _make_panel_control(field="lock"):
    buspro = MagicMock()
    buspro.client_address = CLIENT_ADDRESS
    with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
        device = PanelControl(buspro, DEVICE_ADDRESS, field=field)
    device._call_device_updated = MagicMock()
    return device


class TestPanelControlReadPanelACResponse(unittest.TestCase):
    """Opcode 0xE3DB — shared with Climate's AC status, but command bytes
    2/11/13 (PanelControlCommand.LOCK/LCD_BACKLIGHT_STATUS/BACKLIGHT) are
    the panel's own fields, never AC fields (PanelACCommand never uses
    those values)."""

    def setUp(self):
        self._patcher = patch("asyncio.ensure_future", side_effect=_no_op_ensure_future)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()

    def test_lock_command_sets_value_true(self):
        device = _make_panel_control("lock")
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelControlCommand.LOCK.value, 1])
        )
        self.assertTrue(device.value)
        self.assertTrue(device._status_received)
        device._call_device_updated.assert_called_once()

    def test_lock_command_sets_value_false(self):
        device = _make_panel_control("lock")
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelControlCommand.LOCK.value, 0])
        )
        self.assertFalse(device.value)

    def test_control_response_also_updates_value(self):
        device = _make_panel_control("lock")
        device._telegram_received_cb(
            _telegram(OperateCode.ControlPanelACResponse, [PanelControlCommand.LOCK.value, 1])
        )
        self.assertTrue(device.value)

    def test_unrelated_command_is_ignored(self):
        """A real AC status/mode/temperature reply (command 3/4/6) must not
        be mistaken for the lock field - this is the exact class of bug
        that locked two real panels (see CHANGELOG)."""
        device = _make_panel_control("lock")
        device._telegram_received_cb(_telegram(OperateCode.ReadPanelACResponse, [3, 1]))
        self.assertIsNone(device.value)
        device._call_device_updated.assert_not_called()

    def test_short_payload_ignored(self):
        device = _make_panel_control("lock")
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelControlCommand.LOCK.value])
        )
        self.assertIsNone(device.value)

    def test_other_opcode_ignored(self):
        device = _make_panel_control("lock")
        device._telegram_received_cb(
            _telegram(OperateCode.BroadcastTemperatureResponse, [PanelControlCommand.LOCK.value, 1])
        )
        self.assertIsNone(device.value)

    def test_backlight_on_command_sets_bool_value(self):
        device = _make_panel_control("backlight_on")
        device._telegram_received_cb(
            _telegram(
                OperateCode.ReadPanelACResponse,
                [PanelControlCommand.LCD_BACKLIGHT_STATUS.value, 1],
            )
        )
        self.assertTrue(device.value)

    def test_backlight_on_ignores_lock_command(self):
        """A backlight_on instance must not be marked fresh/updated by a
        lock reply at the same address - the exact freshness conflation
        the per-field device_identifier exists to prevent."""
        device = _make_panel_control("backlight_on")
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelControlCommand.LOCK.value, 1])
        )
        self.assertIsNone(device.value)
        device._call_device_updated.assert_not_called()

    def test_backlight_level_command_sets_int_value(self):
        device = _make_panel_control("backlight_level")
        device._telegram_received_cb(
            _telegram(
                OperateCode.ReadPanelACResponse,
                [PanelControlCommand.BACKLIGHT.value, 42],
            )
        )
        self.assertEqual(device.value, 42)

    def test_device_identifier_is_distinct_per_field(self):
        lock = _make_panel_control("lock")
        backlight_on = _make_panel_control("backlight_on")
        backlight_level = _make_panel_control("backlight_level")
        lock_ac = _make_panel_control("lock_ac")
        identifiers = {
            lock.device_identifier,
            backlight_on.device_identifier,
            backlight_level.device_identifier,
            lock_ac.device_identifier,
        }
        self.assertEqual(len(identifiers), 4)

    def test_lock_ac_command_sets_value_true(self):
        """PanelACCommand.LOCK_AC (12) - the AC-panel's own lock, distinct
        from the panel's keypad PanelControlCommand.LOCK (2)."""
        device = _make_panel_control("lock_ac")
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelACCommand.LOCK_AC.value, 1])
        )
        self.assertTrue(device.value)

    def test_lock_ac_command_sets_value_false(self):
        device = _make_panel_control("lock_ac")
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelACCommand.LOCK_AC.value, 0])
        )
        self.assertFalse(device.value)

    def test_lock_ac_ignores_panel_lock_command(self):
        """A lock_ac instance must not be marked fresh/updated by the
        panel's own keypad lock reply at the same address."""
        device = _make_panel_control("lock_ac")
        device._telegram_received_cb(
            _telegram(OperateCode.ReadPanelACResponse, [PanelControlCommand.LOCK.value, 1])
        )
        self.assertIsNone(device.value)
        device._call_device_updated.assert_not_called()

    def test_unknown_field_raises(self):
        buspro = MagicMock()
        buspro.client_address = CLIENT_ADDRESS
        with self.assertRaises(ValueError):
            PanelControl(buspro, DEVICE_ADDRESS, field="not_a_real_field")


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
            device = PanelControl(buspro, DEVICE_ADDRESS, field="lock")
        await device.read_value()
        sent = buspro.sent[-1]
        self.assertEqual(sent.operate_code, OperateCode.ReadPanelAC)
        self.assertEqual(sent.payload, [PanelControlCommand.LOCK.value])

    async def test_control_lock_sends_the_right_request(self):
        buspro = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = PanelControl(buspro, DEVICE_ADDRESS, field="lock")
        # No confirmation configured -> control_value sends once and returns,
        # same default as Climate's control_ac_* methods.
        await device.control_value(True)
        sent = buspro.sent[-1]
        self.assertEqual(sent.operate_code, OperateCode.ControlPanelAC)
        self.assertEqual(sent.payload, [PanelControlCommand.LOCK.value, 1])

        await device.control_value(False)
        sent = buspro.sent[-1]
        self.assertEqual(sent.payload, [PanelControlCommand.LOCK.value, 0])

    async def test_control_backlight_level_sends_the_right_request(self):
        buspro = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = PanelControl(buspro, DEVICE_ADDRESS, field="backlight_level")
        await device.read_value()
        sent = buspro.sent[-1]
        self.assertEqual(sent.payload, [PanelControlCommand.BACKLIGHT.value])

        await device.control_value(75)
        sent = buspro.sent[-1]
        self.assertEqual(sent.operate_code, OperateCode.ControlPanelAC)
        self.assertEqual(sent.payload, [PanelControlCommand.BACKLIGHT.value, 75])

    async def test_control_lock_ac_sends_the_right_request(self):
        buspro = _FakeBus()
        with patch("asyncio.ensure_future", side_effect=_no_op_ensure_future):
            device = PanelControl(buspro, DEVICE_ADDRESS, field="lock_ac")
        await device.read_value()
        sent = buspro.sent[-1]
        self.assertEqual(sent.operate_code, OperateCode.ReadPanelAC)
        self.assertEqual(sent.payload, [PanelACCommand.LOCK_AC.value])

        await device.control_value(True)
        sent = buspro.sent[-1]
        self.assertEqual(sent.operate_code, OperateCode.ControlPanelAC)
        self.assertEqual(sent.payload, [PanelACCommand.LOCK_AC.value, 1])


if __name__ == "__main__":
    unittest.main()
