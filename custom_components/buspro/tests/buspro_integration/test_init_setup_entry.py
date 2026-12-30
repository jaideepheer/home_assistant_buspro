import unittest
from unittest.mock import patch

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

import custom_components.buspro as buspro_init
from custom_components.buspro.const import (
    CONF_HOST,
    CONF_PORT,
    CONF_SEND_PORT,
    CONF_RECEIVE_PORT,
    CONF_CLIENT_ADDRESS,
    CONF_MANAGED_DEVICES,
    CONF_STATE_RECONCILE_INTERVAL,
    DEFAULT_CLIENT_ADDRESS,
    DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS,
    DOMAIN,
)
from custom_components.buspro.managed import managed_device_info


class _FakeConfigEntry:
    def __init__(self, data, options=None, entry_id='e1'):
        self.data = data
        self.options = options or {}
        self.entry_id = entry_id

    def async_on_unload(self, listener):
        pass

    def add_update_listener(self, listener):
        return lambda: None


class _FakeConfigEntries:
    def __init__(self):
        self.updated = []

    def async_update_entry(self, entry, data=None, options=None):
        if data is not None:
            entry.data = data
        if options is not None:
            entry.options = options
        self.updated.append(entry.entry_id)

    async def async_forward_entry_setups(self, entry, platforms):
        pass

    async def async_reload(self, entry_id):
        pass


class _FakeHass:
    def __init__(self):
        self.data = {}
        self.config_entries = _FakeConfigEntries()


class _FakeModule:
    created = []

    def __init__(
        self,
        hass,
        host,
        port,
        send_port=None,
        receive_port=None,
        client_address=None,
        state_reconcile_interval_seconds=None,
    ):
        self.hass = hass
        self.host = host
        self.port = port
        self.send_port = send_port
        self.receive_port = receive_port
        self.client_address = client_address
        self.state_reconcile_interval_seconds = state_reconcile_interval_seconds
        self.started = False
        self.services_registered = False
        _FakeModule.created.append(self)

    async def start(self):
        self.started = True

    def register_services(self, force=False):
        self.services_registered = True


class SetupEntryTests(unittest.IsolatedAsyncioTestCase):
    async def test_setup_entry_prefers_options_over_data(self):
        orig = buspro_init.BusproModule
        _FakeModule.created.clear()
        buspro_init.BusproModule = _FakeModule
        try:
            hass = _FakeHass()
            entry = _FakeConfigEntry(
                data={
                    CONF_HOST: '1.1.1.1',
                    CONF_PORT: 6000,
                    CONF_SEND_PORT: 6000,
                    CONF_RECEIVE_PORT: 6000,
                    CONF_CLIENT_ADDRESS: DEFAULT_CLIENT_ADDRESS,
                },
                options={
                    CONF_HOST: '2.2.2.2',
                    CONF_PORT: 6001,
                    CONF_SEND_PORT: 6002,
                    CONF_RECEIVE_PORT: 6003,
                    CONF_CLIENT_ADDRESS: DEFAULT_CLIENT_ADDRESS,
                },
            )

            ok = await buspro_init.async_setup_entry(hass, entry)

            self.assertTrue(ok)
            self.assertEqual(len(_FakeModule.created), 1)
            mod = _FakeModule.created[0]
            self.assertEqual(mod.host, '2.2.2.2')
            self.assertEqual(mod.port, 6001)
            self.assertEqual(mod.send_port, 6002)
            self.assertEqual(mod.receive_port, 6003)
            self.assertTrue(mod.started)
            self.assertTrue(mod.services_registered)
        finally:
            buspro_init.BusproModule = orig


class LegacyYamlSetupReconcileIntervalTests(unittest.IsolatedAsyncioTestCase):
    """The legacy top-level ``buspro:`` YAML gateway (async_setup, as
    opposed to a config-entry's async_setup_entry) must also be able to
    tune the periodic safety-net reconcile interval - previously only the
    config-entry options step could."""

    async def _run_setup(self, domain_config):
        orig = buspro_init.BusproModule
        _FakeModule.created.clear()
        buspro_init.BusproModule = _FakeModule
        try:
            hass = _FakeHass()
            ok = await buspro_init.async_setup(hass, {DOMAIN: domain_config})
            self.assertTrue(ok)
            self.assertEqual(len(_FakeModule.created), 1)
            return _FakeModule.created[0]
        finally:
            buspro_init.BusproModule = orig

    async def test_configured_value_reaches_the_module(self):
        mod = await self._run_setup({
            CONF_HOST: '1.1.1.1',
            CONF_PORT: 6000,
            CONF_STATE_RECONCILE_INTERVAL: 120,
        })
        self.assertEqual(mod.state_reconcile_interval_seconds, 120)

    async def test_omitted_value_falls_back_to_the_default(self):
        mod = await self._run_setup({
            CONF_HOST: '1.1.1.1',
            CONF_PORT: 6000,
        })
        self.assertEqual(
            mod.state_reconcile_interval_seconds,
            DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS,
        )


class _FakeDevice:
    def __init__(self, id, identifiers, area_id=None):
        self.id = id
        self.identifiers = identifiers
        self.area_id = area_id


class _FakeArea:
    def __init__(self, id):
        self.id = id


class _FakeDeviceRegistryForAreas:
    def __init__(self, devices):
        self._devices = devices
        self.updated = []

    def async_get_device_by_identifier(self, identifier, config_entry_id):
        # Real signature requires both args (confirmed live: HA 2026.12.4
        # raises TypeError without config_entry_id) - this stub takes it
        # too, so a future call site regressing to the wrong arity fails
        # here instead of only in production.
        for device in self._devices:
            if identifier in device.identifiers:
                return device
        return None

    def async_update_device(self, device_id, **kwargs):
        for device in self._devices:
            if device.id == device_id:
                for key, value in kwargs.items():
                    setattr(device, key, value)
                self.updated.append((device_id, kwargs))
                return device
        return None


class _FakeAreaRegistryByName:
    def __init__(self, areas):
        self._areas = areas

    def async_get_area_by_name(self, name):
        return self._areas.get(name)


class ReconcileDeviceAreasTests(unittest.TestCase):
    def _device_config(self, suggested_area=None):
        config = {
            "address": "1.10",
            "name": "Sons Room AC",
            "model": "HDL Buspro AC Controller",
            "device_type": "ac",
            "channels": [{"number": "climate", "name": "Sons Room AC"}],
        }
        if suggested_area is not None:
            config["suggested_area"] = suggested_area
        return config

    def test_updates_an_existing_device_whose_area_drifted(self):
        device_config = self._device_config("Sons Room")
        identifiers = managed_device_info(device_config)["identifiers"]
        device = _FakeDevice(id="dev1", identifiers=identifiers, area_id=None)
        device_registry = _FakeDeviceRegistryForAreas([device])
        area_registry = _FakeAreaRegistryByName({"Sons Room": _FakeArea(id="area1")})

        entry = _FakeConfigEntry(data={}, options={CONF_MANAGED_DEVICES: [device_config]})
        hass = _FakeHass()

        with patch.object(buspro_init.dr, "async_get", return_value=device_registry), \
             patch.object(buspro_init.ar, "async_get", return_value=area_registry):
            buspro_init._reconcile_device_areas(hass, entry)

        self.assertEqual(device.area_id, "area1")
        self.assertEqual(device_registry.updated, [("dev1", {"area_id": "area1"})])

    def test_does_not_touch_a_device_already_in_the_right_area(self):
        device_config = self._device_config("Sons Room")
        identifiers = managed_device_info(device_config)["identifiers"]
        device = _FakeDevice(id="dev1", identifiers=identifiers, area_id="area1")
        device_registry = _FakeDeviceRegistryForAreas([device])
        area_registry = _FakeAreaRegistryByName({"Sons Room": _FakeArea(id="area1")})

        entry = _FakeConfigEntry(data={}, options={CONF_MANAGED_DEVICES: [device_config]})
        hass = _FakeHass()

        with patch.object(buspro_init.dr, "async_get", return_value=device_registry), \
             patch.object(buspro_init.ar, "async_get", return_value=area_registry):
            buspro_init._reconcile_device_areas(hass, entry)

        self.assertEqual(device_registry.updated, [])

    def test_no_suggested_area_is_a_no_op(self):
        device_config = self._device_config(suggested_area=None)
        device_registry = _FakeDeviceRegistryForAreas([])
        area_registry = _FakeAreaRegistryByName({})

        entry = _FakeConfigEntry(data={}, options={CONF_MANAGED_DEVICES: [device_config]})
        hass = _FakeHass()

        with patch.object(buspro_init.dr, "async_get", return_value=device_registry), \
             patch.object(buspro_init.ar, "async_get", return_value=area_registry):
            buspro_init._reconcile_device_areas(hass, entry)  # must not raise

        self.assertEqual(device_registry.updated, [])

    def test_unresolvable_area_name_is_skipped(self):
        """The Area CRD hasn't been created yet - don't guess, wait for
        the next reload once it exists."""
        device_config = self._device_config("Nonexistent Room")
        device_registry = _FakeDeviceRegistryForAreas([])
        area_registry = _FakeAreaRegistryByName({})

        entry = _FakeConfigEntry(data={}, options={CONF_MANAGED_DEVICES: [device_config]})
        hass = _FakeHass()

        with patch.object(buspro_init.dr, "async_get", return_value=device_registry), \
             patch.object(buspro_init.ar, "async_get", return_value=area_registry):
            buspro_init._reconcile_device_areas(hass, entry)  # must not raise

        self.assertEqual(device_registry.updated, [])


if __name__ == '__main__':
    unittest.main()
