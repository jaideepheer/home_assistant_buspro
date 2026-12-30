"""Cover `travel_time_seconds`: client-side estimated position and
SET_POSITION, entirely driven by the hardware's own is_opening/is_closing
signal (the real BusproCover entity, with a fake pybuspro Cover standing
in for the bus)."""

import asyncio
import importlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()


def _fake_module(name):
    module = types.ModuleType(name)
    module.__path__ = []
    module.__getattr__ = lambda attr: (
        None if attr.startswith("__") else type(
            attr,
            (),
            {
                "__init__": lambda self, *a, **k: None,
                "extend": classmethod(lambda cls, *a, **k: cls),
            },
        )
    )
    return module


class _CoverEntityFeature:
    OPEN = 1
    CLOSE = 2
    SET_POSITION = 4
    STOP = 8
    OPEN_TILT = 16
    CLOSE_TILT = 32
    STOP_TILT = 64


class _CoverEntity:
    """Stands in for homeassistant.components.cover.CoverEntity."""


_STUBBED = (
    "homeassistant.components",
    "homeassistant.exceptions",
    "homeassistant.helpers.event",
    "homeassistant.helpers.entity",
    "homeassistant.helpers.restore_state",
)


class _FakeCoverDevice:
    """Stands in for pybuspro.devices.cover.Cover."""

    def __init__(self):
        self.device_address = (1, 10)
        self.device_identifier = "1.10-1"
        self.name = "Test Cover"
        self._is_opening = False
        self._is_closing = False
        self.update_cbs = []
        self.commands = []

    def register_device_updated_cb(self, cb):
        self.update_cbs.append(cb)

    def unregister_device_updated_cb(self, cb):
        self.update_cbs.remove(cb)

    @property
    def is_opening(self):
        return self._is_opening

    @property
    def is_closing(self):
        return self._is_closing

    async def open_cover(self):
        self.commands.append("open")

    async def close_cover(self):
        self.commands.append("close")

    async def stop_cover(self):
        self.commands.append("stop")

    async def read_status(self):
        pass

    def close(self):
        pass


def _fire_update(device):
    """Run every registered device-updated callback to completion.

    These callbacks (travel-time tracking, state write) never actually
    suspend on real I/O, so they are driven synchronously here rather than
    through a real event loop - whose own internal clock would otherwise be
    caught by a test that patches ``time.monotonic``.
    """
    for cb in list(device.update_cbs):
        coro = cb(device)
        try:
            coro.send(None)
        except StopIteration:
            pass
        else:
            raise RuntimeError("callback suspended on something real")


class CoverTravelTimeTestBase(unittest.TestCase):
    def setUp(self):
        stubs = {name: _fake_module(name) for name in _STUBBED}
        cover_component = types.ModuleType("homeassistant.components.cover")
        cover_component.CoverEntity = _CoverEntity
        cover_component.CoverEntityFeature = _CoverEntityFeature
        cover_component.ATTR_POSITION = "position"
        cover_component.PLATFORM_SCHEMA = type(
            "PLATFORM_SCHEMA", (), {"extend": classmethod(lambda cls, *a, **k: cls)}
        )
        stubs["homeassistant.components.cover"] = cover_component
        stubs["homeassistant.helpers.entity"].generate_entity_id = (
            lambda fmt, object_id, *args, **kwargs: fmt.format(object_id)
        )

        class _HomeAssistantError(Exception):
            pass

        stubs["homeassistant.exceptions"].HomeAssistantError = _HomeAssistantError

        patcher = patch.dict(sys.modules, stubs)
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("custom_components.buspro.cover", None)
        self.addCleanup(sys.modules.pop, "custom_components.buspro.cover", None)
        self.cover = importlib.import_module("custom_components.buspro.cover")
        self.cf = _CoverEntityFeature

    def _entity(self, device, travel_time=None):
        entity = self.cover.BusproCover(
            hass=None,
            device=device,
            invert=False,
            object_id="test_cover",
            device_info={"identifiers": set()},
            travel_time=travel_time,
        )
        entity.async_write_ha_state = lambda: None
        return entity


class SupportedFeaturesTest(CoverTravelTimeTestBase):
    def test_no_set_position_without_travel_time(self):
        entity = self._entity(_FakeCoverDevice(), travel_time=None)
        self.assertEqual(
            entity._attr_supported_features, self.cf.OPEN | self.cf.CLOSE | self.cf.STOP
        )
        self.assertIsNone(entity.current_cover_position)

    def test_set_position_added_when_travel_time_configured(self):
        entity = self._entity(_FakeCoverDevice(), travel_time=12.0)
        self.assertEqual(
            entity._attr_supported_features,
            self.cf.OPEN | self.cf.CLOSE | self.cf.STOP | self.cf.SET_POSITION,
        )
        self.assertEqual(entity.current_cover_position, 0)


class PositionEstimateTest(CoverTravelTimeTestBase):
    def test_estimate_while_opening_then_commits_on_stop(self):
        device = _FakeCoverDevice()
        entity = self._entity(device, travel_time=10.0)
        entity.async_register_callbacks()

        with patch.object(
            self.cover.time, "monotonic", side_effect=[100.0, 103.0, 106.0]
        ):
            device._is_opening = True
            _fire_update(device)  # transition stopped -> opening (t=100)

            self.assertEqual(entity.current_cover_position, 30)  # t=103, 3s of 10s

            device._is_opening = False
            _fire_update(device)  # transition opening -> stopped (t=106)

        # Committed: 6s of 10s travelled from a 0 baseline.
        self.assertEqual(entity.current_cover_position, 60)

    def test_estimate_while_closing_from_a_known_position(self):
        device = _FakeCoverDevice()
        entity = self._entity(device, travel_time=10.0)
        entity._position = 100.0
        entity.async_register_callbacks()

        with patch.object(self.cover.time, "monotonic", side_effect=[0.0, 4.0]):
            device._is_closing = True
            _fire_update(device)  # starts closing at t=0
            self.assertEqual(entity.current_cover_position, 60)  # 100 - 40%

    def test_opposite_command_interrupts_and_restarts_from_the_midpoint(self):
        device = _FakeCoverDevice()
        entity = self._entity(device, travel_time=10.0)
        entity.async_register_callbacks()

        with patch.object(
            self.cover.time, "monotonic", side_effect=[0.0, 5.0, 7.0]
        ):
            device._is_opening = True
            _fire_update(device)  # opening from t=0

            device._is_opening = False
            device._is_closing = True
            _fire_update(device)  # closing interrupts at t=5 (committed 50)

            self.assertEqual(entity.current_cover_position, 30)  # 50 - 2s of 10s

    def test_no_transition_does_not_consume_a_time_call(self):
        """A push update that repeats the same moving state (e.g. another
        status read) must not restart the timer or call time.monotonic()."""
        device = _FakeCoverDevice()
        entity = self._entity(device, travel_time=10.0)
        entity.async_register_callbacks()

        with patch.object(self.cover.time, "monotonic", side_effect=[0.0]):
            device._is_opening = True
            _fire_update(device)
            _fire_update(device)  # same state again; no extra call needed


class SetCoverPositionTest(CoverTravelTimeTestBase):
    def test_drives_open_for_the_proportional_duration_then_stops(self):
        device = _FakeCoverDevice()
        entity = self._entity(device, travel_time=10.0)

        with patch("asyncio.sleep", new=AsyncMock()) as sleep_mock:
            asyncio.run(entity.async_set_cover_position(position=50))

        self.assertEqual(device.commands, ["open", "stop"])
        sleep_mock.assert_awaited_once()
        (duration,), _ = sleep_mock.call_args
        self.assertAlmostEqual(duration, 5.0)

    def test_drives_close_when_target_is_below_current(self):
        device = _FakeCoverDevice()
        entity = self._entity(device, travel_time=10.0)
        entity._position = 100.0

        with patch("asyncio.sleep", new=AsyncMock()) as sleep_mock:
            asyncio.run(entity.async_set_cover_position(position=20))

        self.assertEqual(device.commands, ["close", "stop"])
        (duration,), _ = sleep_mock.call_args
        self.assertAlmostEqual(duration, 8.0)

    def test_within_tolerance_is_a_no_op(self):
        device = _FakeCoverDevice()
        entity = self._entity(device, travel_time=10.0)

        with patch("asyncio.sleep", new=AsyncMock()) as sleep_mock:
            asyncio.run(entity.async_set_cover_position(position=1))

        self.assertEqual(device.commands, [])
        sleep_mock.assert_not_awaited()

    def test_disabled_without_travel_time_is_a_no_op(self):
        device = _FakeCoverDevice()
        entity = self._entity(device, travel_time=None)

        asyncio.run(entity.async_set_cover_position(position=100))

        self.assertEqual(device.commands, [])


if __name__ == "__main__":
    unittest.main()
