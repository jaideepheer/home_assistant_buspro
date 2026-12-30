"""A wall panel's own screen/button lock.

Not the AC it can also control - a panel and its room's AC share one bus
address and opcode family, but are separate physical concerns (see
pybuspro/devices/panel_control.py and DEVICE_TYPE_PANEL). Confirmed
against HDL's own official "Panel control" (0xE3D8) opcode documentation.
"""

import logging

from homeassistant.components.lock import LockEntity
from homeassistant.const import CONF_NAME
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import generate_entity_id

from .entity import BusproDeviceEntity
from .helpers.entity import device_info_for_address, managed_channel_state
from .const import (
    CONF_CHANNEL_NUMBER,
    CONF_CHANNELS,
    CONF_DEVICE_TYPE,
    CONF_OBJECT_ID,
    CONF_UNIQUE_ID,
    DATA_BUSPRO_CONFIG,
    DEVICE_TYPE_PANEL,
)
from .managed import managed_device_info, runtime_managed_devices

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up UI-managed Buspro panel lock entities."""
    from .pybuspro.devices import PanelControl

    module = hass.data[DATA_BUSPRO_CONFIG]["entry_modules"][config_entry.entry_id]
    entity_registry = er.async_get(hass)
    entities = []
    for device_config in runtime_managed_devices(hass, config_entry):
        if device_config[CONF_DEVICE_TYPE] != DEVICE_TYPE_PANEL:
            continue
        address = tuple(
            int(part) for part in device_config["address"].split(".")
        )
        info = managed_device_info(device_config)
        for channel in device_config[CONF_CHANNELS]:
            if channel[CONF_CHANNEL_NUMBER] != "lock":
                continue
            channel_enabled, create = managed_channel_state(
                entity_registry, "lock", channel
            )
            if not create:
                continue
            device = PanelControl(module.hdl, address, channel[CONF_NAME])
            if not channel_enabled:
                # Home Assistant never adds a disabled entity, so nothing
                # would close this device later. Release its bus callback
                # and startup read now instead of leaking them.
                device.close()
            entities.append(
                BusproPanelLock(
                    hass,
                    device,
                    channel[CONF_OBJECT_ID],
                    channel[CONF_UNIQUE_ID],
                    device_info=info,
                    module=module,
                    channel_enabled=channel_enabled,
                )
            )
    async_add_entities(entities)


# noinspection PyAbstractClass
class BusproPanelLock(BusproDeviceEntity, LockEntity):
    """Representation of a Buspro wall panel's screen/button lock."""

    def __init__(
        self,
        hass,
        device,
        object_id,
        unique_id=None,
        device_info=None,
        module=None,
        channel_enabled=True,
    ):
        self._hass = hass
        self._device = device
        self._module = module
        self._configured_unique_id = unique_id
        self._channel_enabled = channel_enabled
        self._attr_entity_registry_enabled_default = channel_enabled
        self._attr_device_info = device_info or device_info_for_address(
            hass, device.device_address
        )
        self._polling_interval = self._reconcile_interval(module)
        self.entity_id = generate_entity_id("lock.{}", object_id, None, hass)

    async def async_update(self, *args):
        await self._device.read_value()

    @property
    def is_locked(self):
        return self._device.value

    async def async_lock(self, **kwargs):
        if not self._channel_enabled:
            raise HomeAssistantError("Buspro channel is not configured")
        await self._device.control_value(True)
        self.async_write_ha_state()

    async def async_unlock(self, **kwargs):
        if not self._channel_enabled:
            raise HomeAssistantError("Buspro channel is not configured")
        await self._device.control_value(False)
        self.async_write_ha_state()
