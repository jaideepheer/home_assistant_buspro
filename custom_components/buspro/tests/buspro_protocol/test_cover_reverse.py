"""Cover `reverse`: swaps which physical command open/close send, and how
the module's open/close status echo is read back, for a curtain motor
wired so HDL's own open/close sense is backwards relative to the room.
"""

import asyncio
import unittest

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.core.telegram import Telegram  # noqa: E402
from custom_components.buspro.pybuspro.devices.cover import Cover  # noqa: E402
from custom_components.buspro.pybuspro.helpers.enums import OperateCode  # noqa: E402

DEVICE = (1, 10)
CLIENT = (1, 100)
CHANNEL = 1


def _telegram(operate_code, payload, source=DEVICE):
    telegram = Telegram()
    telegram.operate_code = operate_code
    telegram.payload = payload
    telegram.source_address = source
    telegram.target_address = CLIENT
    return telegram


class FakeBus:
    """Minimal bus: records every telegram sent, like
    test_command_confirmation.FakeBus but without reply injection (not
    needed here, confirmation is off by default)."""

    def __init__(self):
        self.client_address = CLIENT
        self.network_interface = self
        self.sent = []
        self._callbacks = []

    def register_telegram_received_device_cb(self, callback, address, postfix=None):
        self._callbacks.append((callback, tuple(address), postfix))

    def unregister_telegram_received_device_cb(self, callback, address, postfix=None):
        self._callbacks.remove((callback, tuple(address), postfix))

    async def send_telegram(self, telegram):
        self.sent.append(telegram)


def _run(coro_factory):
    async def runner():
        return await coro_factory()

    return asyncio.run(runner())


def _commands(bus):
    """[(channel, command), ...] for every CurtainSwitchControl telegram sent."""
    return [
        tuple(t.payload)
        for t in bus.sent
        if t.operate_code == OperateCode.CurtainSwitchControl
    ]


class CoverReverseCommandsTest(unittest.TestCase):
    """reverse swaps the physical command open_cover/close_cover send."""

    def test_default_not_reversed_sends_1_for_open_2_for_close(self):
        async def scenario():
            bus = FakeBus()
            cover = Cover(bus, DEVICE, CHANNEL)
            await cover.open_cover()
            await cover.close_cover()
            cover.close()
            return bus

        bus = _run(scenario)
        self.assertEqual(_commands(bus), [(CHANNEL, 1), (CHANNEL, 2)])

    def test_reversed_sends_2_for_open_1_for_close(self):
        async def scenario():
            bus = FakeBus()
            cover = Cover(bus, DEVICE, CHANNEL, reverse=True)
            await cover.open_cover()
            await cover.close_cover()
            cover.close()
            return bus

        bus = _run(scenario)
        self.assertEqual(_commands(bus), [(CHANNEL, 2), (CHANNEL, 1)])

    def test_stop_is_unaffected_by_reverse(self):
        async def scenario():
            bus = FakeBus()
            cover = Cover(bus, DEVICE, CHANNEL, reverse=True)
            await cover.stop_cover()
            cover.close()
            return bus

        bus = _run(scenario)
        self.assertEqual(_commands(bus), [(CHANNEL, 0)])

    def test_tilt_commands_follow_the_same_reversal(self):
        async def scenario():
            bus = FakeBus()
            cover = Cover(bus, DEVICE, CHANNEL, reverse=True)
            await cover.open_cover_tilt()
            await cover.close_cover_tilt()
            cover.close()
            return bus

        bus = _run(scenario)
        self.assertEqual(_commands(bus), [(CHANNEL + 2, 2), (CHANNEL + 2, 1)])

    def test_tilt_commands_unreversed_by_default(self):
        async def scenario():
            bus = FakeBus()
            cover = Cover(bus, DEVICE, CHANNEL)
            await cover.open_cover_tilt()
            await cover.close_cover_tilt()
            cover.close()
            return bus

        bus = _run(scenario)
        self.assertEqual(_commands(bus), [(CHANNEL + 2, 1), (CHANNEL + 2, 2)])


class CoverReverseStatusTest(unittest.TestCase):
    """reverse also swaps which raw state value is_opening/is_closing read."""

    def test_reversed_state_2_means_opening(self):
        async def scenario():
            bus = FakeBus()
            cover = Cover(bus, DEVICE, CHANNEL, reverse=True)
            cover._telegram_received_cb(
                _telegram(OperateCode.CurtainSwitchControlResponse, [CHANNEL, 2])
            )
            result = (cover.is_opening, cover.is_closing)
            cover.close()
            return result

        opening, closing = _run(scenario)
        self.assertTrue(opening)
        self.assertFalse(closing)

    def test_reversed_state_1_means_closing(self):
        async def scenario():
            bus = FakeBus()
            cover = Cover(bus, DEVICE, CHANNEL, reverse=True)
            cover._telegram_received_cb(
                _telegram(OperateCode.CurtainSwitchControlResponse, [CHANNEL, 1])
            )
            result = (cover.is_opening, cover.is_closing)
            cover.close()
            return result

        opening, closing = _run(scenario)
        self.assertFalse(opening)
        self.assertTrue(closing)

    def test_default_not_reversed_matches_pre_existing_mapping(self):
        async def scenario():
            bus = FakeBus()
            cover = Cover(bus, DEVICE, CHANNEL)
            cover._telegram_received_cb(
                _telegram(OperateCode.CurtainSwitchControlResponse, [CHANNEL, 1])
            )
            result = (cover.is_opening, cover.is_closing)
            cover.close()
            return result

        opening, closing = _run(scenario)
        self.assertTrue(opening)
        self.assertFalse(closing)


if __name__ == "__main__":
    unittest.main()
