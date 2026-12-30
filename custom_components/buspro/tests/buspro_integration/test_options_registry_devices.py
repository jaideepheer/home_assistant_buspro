"""BusproOptionsFlow._registry_devices() scoping (flow/options.py).

A device's buspro-domain identifier alone used to be enough to appear in
this gateway's device-editor list and edit-device menu option, with no
check that the device actually belongs to *this* config entry. A second
Buspro gateway configured as a second config entry would then leak its
devices into the first entry's list while editing it. Fixed to scope via
dr.async_entries_for_config_entry, the same pattern already used (and
already correct) by registry_device_definitions() in helpers/entity.py -
see tests/buspro_integration/test_registry_address_helpers.py for that
established pattern, mirrored here.
"""

import asyncio
import unittest
from unittest.mock import patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.const import DOMAIN  # noqa: E402
from custom_components.buspro.flow.options import BusproOptionsFlow  # noqa: E402


class _FakeDevice:
    def __init__(self, address, config_entries=()):
        self.identifiers = {(DOMAIN, address)}
        self.config_entries = config_entries


class _FakeEntry:
    def __init__(self, entry_id):
        self.entry_id = entry_id
        self.data = {}
        self.options = {}


def _entries_for_config_entry(registry, entry_id):
    """Mirror of dr.async_entries_for_config_entry, filtering by the
    fixtures' own `_FakeDevice.config_entries`, exactly like
    test_registry_address_helpers.py's own mirror of the same function."""
    return [d for d in registry.devices.values() if entry_id in d.config_entries]


class RegistryDevicesScopingTest(unittest.TestCase):
    def _flow(self, entry_id, devices):
        flow = BusproOptionsFlow(_FakeEntry(entry_id))
        flow.hass = type("H", (), {"data": {}})()
        fake_registry = type("R", (), {"devices": devices})()
        patchers = [
            patch(
                "custom_components.buspro.flow.options.dr.async_get",
                return_value=fake_registry,
            ),
            patch(
                "custom_components.buspro.flow.options.dr.async_entries_for_config_entry",
                side_effect=_entries_for_config_entry,
            ),
        ]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)
        return flow

    def test_another_entrys_devices_do_not_leak_into_the_list(self):
        devices = {
            "d1": _FakeDevice("1.10", config_entries={"mine"}),
            "d2": _FakeDevice("1.11", config_entries={"other"}),
        }
        flow = self._flow("mine", devices)

        addresses = [flow._device_address(d) for d in flow._registry_devices()]

        self.assertEqual(addresses, ["1.10"])

    def test_this_entrys_devices_are_still_listed(self):
        devices = {
            "d1": _FakeDevice("1.10", config_entries={"mine"}),
            "d2": _FakeDevice("1.9", config_entries={"mine"}),
        }
        flow = self._flow("mine", devices)

        addresses = [flow._device_address(d) for d in flow._registry_devices()]

        self.assertEqual(addresses, ["1.9", "1.10"])  # sorted by address

    def test_edit_device_menu_is_not_offered_for_another_entrys_devices_only(self):
        devices = {"d1": _FakeDevice("1.11", config_entries={"other"})}
        flow = self._flow("mine", devices)

        result = asyncio.run(flow.async_step_init(None))

        self.assertNotIn("edit_device", result["menu_options"])

    def test_edit_device_menu_is_offered_for_this_entrys_devices(self):
        devices = {"d1": _FakeDevice("1.11", config_entries={"mine"})}
        flow = self._flow("mine", devices)

        result = asyncio.run(flow.async_step_init(None))

        self.assertIn("edit_device", result["menu_options"])


if __name__ == "__main__":
    unittest.main()
