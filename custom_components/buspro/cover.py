"""
This component provides cover support for Buspro.
"""

import asyncio
import logging
import time

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.entity import generate_entity_id

from .entity import BusproDeviceEntity
from .helpers.entity import device_info_for_address
from .const import (
    CONF_CHANNEL_REVERSE,
    CONF_CHANNEL_TRAVEL_TIME,
    CONF_OBJECT_ID,
    CONF_UNIQUE_ID,
    CONF_CHANNELS,
    CONF_CHANNEL_NUMBER,
    CONF_DEVICE_TYPE,
    DATA_BUSPRO_CONFIG,
    DEFAULT_CHANNEL_REVERSE,
    DEVICE_TYPE_COVER,
)
from .managed import managed_device_info
from .managed import runtime_managed_devices
from .yaml_compat.cover import PLATFORM_SCHEMA, async_setup_platform  # noqa: F401
from .helpers.entity import managed_channel_state
from homeassistant.helpers import entity_registry as er

_LOGGER = logging.getLogger(__name__)

# A travel-time position estimate within this many percentage points of the
# requested target is treated as reached; closer than this isn't worth
# driving the motor for.
POSITION_TOLERANCE = 2


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up UI-managed Buspro curtain channels."""
    from .pybuspro.devices import Cover

    module = hass.data[DATA_BUSPRO_CONFIG]["entry_modules"][config_entry.entry_id]
    entity_registry = er.async_get(hass)
    entities = []
    for device_config in runtime_managed_devices(hass, config_entry):
        if device_config[CONF_DEVICE_TYPE] != DEVICE_TYPE_COVER:
            continue
        address = tuple(int(part) for part in device_config["address"].split("."))
        info = managed_device_info(device_config)
        for channel in device_config[CONF_CHANNELS]:
            channel_enabled, create = managed_channel_state(
                entity_registry, "cover", channel
            )
            if not create:
                continue
            device = Cover(
                module.hdl,
                address,
                int(channel[CONF_CHANNEL_NUMBER]),
                channel[CONF_NAME],
                reverse=bool(channel.get(CONF_CHANNEL_REVERSE, DEFAULT_CHANNEL_REVERSE)),
            )
            if not channel_enabled:
                # A disabled entity is never added, so nothing would close it.
                device.close()
            entities.append(
                BusproCover(
                    hass,
                    device,
                    False,
                    channel[CONF_OBJECT_ID],
                    channel[CONF_UNIQUE_ID],
                    device_info=info,
                    module=module,
                    channel_enabled=channel_enabled,
                    travel_time=channel.get(CONF_CHANNEL_TRAVEL_TIME),
                )
            )
    async_add_entities(entities)


class BusproCover(BusproDeviceEntity, CoverEntity):
    """Representation of a Buspro curtain/cover.

    The hardware itself reports only opening/closing/stopped - never a
    position. When ``travel_time`` (seconds for a full open or close) is
    configured, this entity derives a client-side 0-100% estimate from how
    long the hardware's own moving signal has been active, and offers
    ``SET_POSITION`` by driving open/close for the matching duration. Left
    unconfigured (``travel_time=None``), behavior is unchanged: open/close/
    stop only, no position ever reported.
    """

    def __init__(
        self,
        hass,
        device,
        invert,
        object_id,
        unique_id=None,
        device_info=None,
        module=None,
        channel_enabled=True,
        travel_time=None,
    ):
        self._hass = hass
        self._device = device
        self._module = module
        self._channel_enabled = channel_enabled
        self._attr_entity_registry_enabled_default = channel_enabled
        self._invert = invert
        self._configured_unique_id = unique_id
        self._attr_device_info = device_info or device_info_for_address(
            hass, device.device_address
        )
        self._polling_interval = self._reconcile_interval(module)
        self._attr_supported_features = (
            CoverEntityFeature.OPEN
            | CoverEntityFeature.CLOSE
            | CoverEntityFeature.STOP
        )
        # Travel-time position estimate (see class docstring); None disables
        # it entirely, matching pre-existing behavior.
        self._travel_time = float(travel_time) if travel_time else None
        if self._travel_time is not None:
            self._attr_supported_features |= CoverEntityFeature.SET_POSITION
        # Last committed estimate (0-100); nothing reports real position, so
        # a freshly configured cover is assumed closed until the hardware's
        # own opening/closing signal has driven it through at least one move.
        self._position = 0.0
        self._move_direction = 0  # +1 opening, -1 closing, 0 stopped
        self._move_started_at = None
        self._travel_update_cb = None
        self.entity_id = generate_entity_id("cover.{}", object_id, None, hass)

    @callback
    def async_register_callbacks(self):
        """Also track travel time, ahead of the base class writing state."""
        if self._travel_time is not None:
            self._travel_update_cb = self._async_travel_tick
            self._device.register_device_updated_cb(self._travel_update_cb)
        super().async_register_callbacks()

    async def async_will_remove_from_hass(self):
        if self._travel_update_cb is not None:
            try:
                self._device.unregister_device_updated_cb(self._travel_update_cb)
            except ValueError:
                pass
            self._travel_update_cb = None
        await super().async_will_remove_from_hass()

    async def _async_travel_tick(self, device):
        """Device-updated callback: note a move starting/ending."""
        self._update_travel_estimate()

    def _update_travel_estimate(self):
        """Commit the just-ended move's progress and (re)start timing for
        whichever direction the hardware now reports, if it changed."""
        direction = 1 if self.is_opening else (-1 if self.is_closing else 0)
        if direction == self._move_direction:
            return
        now = time.monotonic()
        if self._move_direction != 0:
            self._position = self._estimate_position(now)
        self._move_direction = direction
        self._move_started_at = now if direction != 0 else None

    def _estimate_position(self, now=None):
        """Live 0-100 estimate: the last committed value, extrapolated by
        elapsed time while a move is in progress."""
        if self._move_direction == 0 or self._move_started_at is None:
            return self._position
        now = time.monotonic() if now is None else now
        elapsed = max(0.0, now - self._move_started_at)
        delta = elapsed / self._travel_time * 100
        return min(100.0, max(0.0, self._position + self._move_direction * delta))

    async def async_update(self, *args):
        await self._device.read_status()

    @property
    def is_opening(self):
        return self._device.is_closing if self._invert else self._device.is_opening

    @property
    def is_closing(self):
        return self._device.is_opening if self._invert else self._device.is_closing

    @property
    def is_closed(self):
        # Buspro curtain status feedback does not expose absolute position/closed state.
        return None

    @property
    def current_cover_position(self):
        if self._travel_time is None:
            return None
        return round(self._estimate_position())

    async def async_open_cover(self, **kwargs):
        if self._invert:
            await self._async_send(self._device.close_cover())
        else:
            await self._async_send(self._device.open_cover())
        self.async_write_ha_state()

    async def async_close_cover(self, **kwargs):
        if self._invert:
            await self._async_send(self._device.open_cover())
        else:
            await self._async_send(self._device.close_cover())
        self.async_write_ha_state()

    async def async_stop_cover(self, **kwargs):
        await self._async_send(self._device.stop_cover())
        self.async_write_ha_state()

    async def async_set_cover_position(self, **kwargs):
        """Drive open/close for the duration a travel-time estimate puts
        between the current and requested position, then stop."""
        if self._travel_time is None:
            return
        target = float(kwargs[ATTR_POSITION])
        delta = target - self._estimate_position()
        if abs(delta) < POSITION_TOLERANCE:
            return
        if delta > 0:
            await self.async_open_cover()
        else:
            await self.async_close_cover()
        await asyncio.sleep(abs(delta) / 100 * self._travel_time)
        await self.async_stop_cover()

    async def async_open_cover_tilt(self, **kwargs):
        if self._invert:
            await self._async_send(self._device.close_cover_tilt())
        else:
            await self._async_send(self._device.open_cover_tilt())
        self.async_write_ha_state()

    async def async_close_cover_tilt(self, **kwargs):
        if self._invert:
            await self._async_send(self._device.open_cover_tilt())
        else:
            await self._async_send(self._device.close_cover_tilt())
        self.async_write_ha_state()

    async def async_stop_cover_tilt(self, **kwargs):
        await self._async_send(self._device.stop_cover_tilt())
        self.async_write_ha_state()
