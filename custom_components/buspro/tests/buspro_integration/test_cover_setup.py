"""Managed cover setup: `reverse`/`travel_time_seconds` reach Cover/BusproCover."""

import asyncio
import importlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.const import DATA_BUSPRO_CONFIG, DOMAIN

_STUBBED = (
    "homeassistant.components",
    "homeassistant.components.cover",
    "homeassistant.exceptions",
    "homeassistant.helpers.event",
    "homeassistant.helpers.entity",
    "homeassistant.helpers.restore_state",
)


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


def _no_op_ensure_future(coro):
    coro.close()
    return MagicMock(done=lambda: True, cancel=lambda: None)


class ManagedCoverSetupTest(unittest.TestCase):
    def setUp(self):
        stubs = {name: _fake_module(name) for name in _STUBBED}
        stubs["homeassistant.helpers.entity"].generate_entity_id = (
            lambda fmt, object_id, *args, **kwargs: fmt.format(object_id)
        )
        patcher = patch.dict(sys.modules, stubs)
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("custom_components.buspro.cover", None)
        self.addCleanup(sys.modules.pop, "custom_components.buspro.cover", None)
        self.cover = importlib.import_module("custom_components.buspro.cover")

    def _channel(self, number, name, **extra):
        return {
            "number": number,
            "name": name,
            "enabled": bool(name),
            "object_id": f"obj_{number}",
            "unique_id": f"{DOMAIN}-5.1-cover-{number}",
            **extra,
        }

    def test_reverse_and_travel_time_reach_the_protocol_and_entity_objects(self):
        device_config = {
            "address": "5.1",
            "name": "Curtains",
            "model": "HDL-MW02.431",
            "device_type": "cover",
            "channels": [
                self._channel(1, "Main", reverse=True, travel_time_seconds=18),
                self._channel(2, "Sheer"),
            ],
        }
        entry = types.SimpleNamespace(
            entry_id="e1", options={"managed_devices": [device_config]}
        )
        hass = types.SimpleNamespace(
            data={
                DATA_BUSPRO_CONFIG: {
                    "entry_modules": {"e1": types.SimpleNamespace(hdl=MagicMock())}
                }
            }
        )
        created_covers = []

        from custom_components.buspro.pybuspro.devices import Cover as real_cover

        def _track_cover(*args, **kwargs):
            cover = real_cover(*args, **kwargs)
            created_covers.append((args, kwargs, cover))
            return cover

        created_entities = []

        def _track_entity(*args, **kwargs):
            entity = MagicMock(travel_time=kwargs.get("travel_time"))
            created_entities.append((args, kwargs, entity))
            return entity

        added = []
        registry = MagicMock()
        registry.async_get_entity_id.return_value = None
        with patch.object(self.cover.er, "async_get", return_value=registry), patch(
            "asyncio.ensure_future", side_effect=_no_op_ensure_future
        ), patch(
            "custom_components.buspro.pybuspro.devices.Cover", side_effect=_track_cover
        ), patch.object(self.cover, "BusproCover", side_effect=_track_entity):
            asyncio.run(
                self.cover.async_setup_entry(hass, entry, lambda ents: added.extend(ents))
            )

        by_channel = {cover._channel: (args, kwargs, cover) for args, kwargs, cover in created_covers}
        self.assertEqual(set(by_channel), {1, 2})

        # Channel 1: reverse=True reaches the protocol Cover object.
        self.assertTrue(by_channel[1][2]._reverse)
        # Channel 2 keeps the pre-existing default (unreversed).
        self.assertFalse(by_channel[2][2]._reverse)

        # Match entities to channels by travel_time, since the entity itself
        # only sees the already-built Cover device, not the channel number.
        travel_times = sorted(
            (kwargs.get("travel_time") for _args, kwargs, _entity in created_entities),
            key=lambda value: (value is None, value),
        )
        self.assertEqual(travel_times, [18, None])
        self.assertEqual(len(added), 2)


if __name__ == "__main__":
    unittest.main()
