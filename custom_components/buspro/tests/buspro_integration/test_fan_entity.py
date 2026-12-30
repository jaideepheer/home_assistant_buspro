"""BusproFan's reconcile-polling interval (fan.py).

Covers: fan.py was the one platform left reading a hardcoded
``timedelta(minutes=60)`` instead of ``self._reconcile_interval(module)``
(light/switch/cover/climate already did), so a user's configured
``state_reconcile_interval`` option had no effect on fans.
"""

import importlib
import sys
import types
import unittest
from datetime import timedelta
from unittest.mock import MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()


class _Entity:
    async def async_added_to_hass(self):
        pass

    async def async_will_remove_from_hass(self):
        pass


class _RestoreEntity:
    pass


def _stubs():
    components = types.ModuleType("homeassistant.components")
    components.__path__ = []
    fan = types.ModuleType("homeassistant.components.fan")
    fan.FanEntity = _Entity
    fan.FanEntityFeature = types.SimpleNamespace(
        SET_SPEED=1, TURN_ON=2, TURN_OFF=4
    )
    fan.PLATFORM_SCHEMA = MagicMock()
    entity = types.ModuleType("homeassistant.helpers.entity")
    entity.generate_entity_id = lambda fmt, object_id, *a, **k: fmt.format(object_id)
    restore_state = types.ModuleType("homeassistant.helpers.restore_state")
    restore_state.RestoreEntity = _RestoreEntity
    restore_state.ExtraStoredData = object
    restore_state.RestoredExtraData = object
    return {
        "homeassistant.components": components,
        "homeassistant.components.fan": fan,
        "homeassistant.helpers.entity": entity,
        "homeassistant.helpers.restore_state": restore_state,
    }


class _FanModuleTestCase(unittest.TestCase):
    """Common setUp: stub just enough of Home Assistant to import fan.py."""

    def setUp(self):
        patcher = patch.dict(sys.modules, _stubs())
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("custom_components.buspro.fan", None)
        self.addCleanup(sys.modules.pop, "custom_components.buspro.fan", None)
        self.fan = importlib.import_module("custom_components.buspro.fan")


class _FakeFanDevice:
    """Minimal device double exposing only what BusproFan touches."""

    def __init__(self):
        self.device_address = (1, 20)

    async def read_status(self):
        pass


class BusproFanPollingIntervalTest(_FanModuleTestCase):
    def _entity(self, module):
        device = _FakeFanDevice()
        return self.fan.BusproFan(
            MagicMock(),
            device,
            0,
            True,
            "obj",
            "uid",
            device_info=MagicMock(),
            module=module,
        )

    def test_uses_the_modules_configured_reconcile_interval(self):
        module = type("Module", (), {})()
        module.state_reconcile_interval = timedelta(seconds=42)

        entity = self._entity(module)

        self.assertEqual(entity._polling_interval, timedelta(seconds=42))

    def test_falls_back_to_the_default_when_module_is_none(self):
        from custom_components.buspro.const import (
            DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS,
        )

        entity = self._entity(None)

        self.assertEqual(
            entity._polling_interval,
            timedelta(seconds=DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS),
        )


if __name__ == "__main__":
    unittest.main()
