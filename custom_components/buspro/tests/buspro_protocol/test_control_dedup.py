import asyncio
import unittest

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.devices.control import _ReadStatusOfChannels


class _FakeNetworkInterface:
    def __init__(self):
        self.sent = []

    async def send_telegram(self, telegram):
        self.sent.append(telegram)


class _FakeBuspro:
    def __init__(self, loop):
        self.loop = loop
        self.network_interface = _FakeNetworkInterface()


class ControlDedupTests(unittest.IsolatedAsyncioTestCase):
    async def test_query_deduplicates_within_window(self):
        buspro = _FakeBuspro(asyncio.get_running_loop())
        ctrl = _ReadStatusOfChannels(buspro)
        ctrl.subnet_id = 1
        ctrl.device_id = 1

        await ctrl.send()
        await ctrl.send()

        self.assertEqual(len(buspro.network_interface.sent), 1)

    async def test_query_sends_again_after_window(self):
        buspro = _FakeBuspro(asyncio.get_running_loop())
        ctrl = _ReadStatusOfChannels(buspro)
        ctrl.subnet_id = 1
        ctrl.device_id = 1

        await ctrl.send()
        # Clear per-instance dedup cache to simulate the window expiring.
        if hasattr(buspro, "_query_dedup"):
            buspro._query_dedup["last_queries"].clear()

        await ctrl.send()
        self.assertEqual(len(buspro.network_interface.sent), 2)


class ControlShutdownRaceTest(unittest.IsolatedAsyncioTestCase):
    """buspro.stop() tears network_interface down to None independently
    of each entity's own poll-timer cancellation - HA gives no ordering
    guarantee between the two during shutdown/reload, so a periodic poll
    can still be in flight after the gateway itself is gone. Live-hit as
    an unhandled AttributeError ('NoneType' object has no attribute
    'send_telegram') during an ordinary shutdown once a short
    active-poll interval made the race window far more likely to be
    landed in than the old 1-hour default ever did."""

    async def test_send_after_network_interface_torn_down_does_not_raise(self):
        buspro = _FakeBuspro(asyncio.get_running_loop())
        ctrl = _ReadStatusOfChannels(buspro)
        ctrl.subnet_id = 1
        ctrl.device_id = 1

        buspro.network_interface = None  # what buspro.stop() does

        await ctrl.send()  # must not raise


if __name__ == "__main__":
    unittest.main()
