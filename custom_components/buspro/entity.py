"""Shared behaviour for entities backed by one pybuspro device object."""

import logging
from datetime import timedelta

from homeassistant.core import callback

from .const import DATA_BUSPRO, DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS
from .helpers.entity import attach_entity_to_physical_device

_LOGGER = logging.getLogger(__name__)


class BusproDeviceEntity:
    """Mixin for entities that mirror a single pybuspro device.

    Put it before the Home Assistant entity class in the bases, e.g.
    ``class BusproLight(BusproDeviceEntity, RestoreEntity, LightEntity)``.

    Subclasses set ``self._hass``, ``self._device`` and optionally
    ``self._module``, ``self._configured_unique_id``, ``self._channel_enabled``
    and ``self._polling_interval``. A ``_polling_interval`` timedelta enables
    a periodic ``async_update`` (which the subclass must then define) that
    starts after a per-entity stagger so a restart does not read every
    device at once. Use ``self._reconcile_interval(module)`` to source that
    timedelta from the user-configurable gateway option instead of a literal.
    """

    _module = None
    _configured_unique_id = None
    _channel_enabled = True
    _polling_interval = None
    # Set from self._polling_interval the first time it's used (see
    # async_added_to_hass) - the value _reschedule_polling falls back to
    # when a live PollIntervalOverride edit clears back to None.
    _default_polling_interval = None
    # False when several entities share the device (multisensors); the
    # module that created it closes it instead.
    _owns_device = True
    _device_update_cb = None
    _unsub_start_poll = None
    _unsub_poll_interval = None

    @callback
    def async_register_callbacks(self):
        """Write state whenever the device reports a change."""

        async def after_update_callback(device):
            self.async_write_ha_state()

        self._device_update_cb = after_update_callback
        self._device.register_device_updated_cb(after_update_callback)

    async def async_added_to_hass(self):
        """Attach to the physical device, then start listening and polling.

        Callbacks and timers are registered here rather than in ``__init__``
        so nothing fires for an entity that never gets added.
        """
        await super().async_added_to_hass()
        attach_entity_to_physical_device(
            self._hass, self, self._device.device_address
        )
        self.async_register_callbacks()
        if self._polling_interval is not None:
            self._default_polling_interval = self._polling_interval
            self._schedule_polling()

    @staticmethod
    def _reconcile_interval(module, override_seconds=None):
        """Effective periodic re-poll interval.

        ``override_seconds``, when given, wins outright - this is for a
        capability with no passive push path at all (e.g. a "sensors in
        one" multisensor's illuminance, which only ever updates via its
        own active poll - see sensor/status.py), where the shared
        gateway-wide interval below is deliberately conservative (to avoid
        needless bus traffic for the many entities that *do* get pushed)
        and would otherwise be this capability's only update mechanism
        too. Declarative source: a channel's ``poll_interval_seconds``
        (see CONF_CHANNEL_POLL_INTERVAL) or a live
        BusproPollIntervalNumber edit - see sensor.py/number.py.

        Without an override, reads the module's configured value (edited
        in the gateway options step, applied on reload) and falls back to
        the default only when the entity has no module, e.g. a legacy
        YAML-configured device.
        """
        if override_seconds is not None:
            return timedelta(seconds=float(override_seconds))
        interval = getattr(module, "state_reconcile_interval", None)
        if interval is not None:
            return interval
        return timedelta(seconds=DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS)

    @property
    def _reconcile_identifier(self):
        """The bus_state identifier this entity's own reconcile-skip check
        tracks. Defaults to the whole device's identifier; a subclass
        where several entities share one device object for genuinely
        independent fields (e.g. a multisensor's temperature vs.
        illuminance) overrides this to a field-specific identifier, so one
        field's frequent updates can never starve another's own poll by
        making it look falsely fresh too.
        """
        return self._device.device_identifier

    def _reschedule_polling(self, interval_seconds):
        """Cancel the current poll timer (if any) and re-arm it with a new
        interval - for a live BusproPollIntervalNumber edit to take effect
        immediately instead of waiting for the entity to be re-added. A
        ``None`` interval falls back to this entity's own default, set
        once at construction time (see ``self._polling_interval``'s
        original value, kept in ``_default_polling_interval``)."""
        if self._unsub_start_poll is not None:
            self._unsub_start_poll()
            self._unsub_start_poll = None
        if self._unsub_poll_interval is not None:
            self._unsub_poll_interval()
            self._unsub_poll_interval = None
        self._polling_interval = (
            timedelta(seconds=float(interval_seconds))
            if interval_seconds is not None
            else self._default_polling_interval
        )
        if self._polling_interval is not None:
            self._schedule_polling()

    def _schedule_polling(self):
        _LOGGER.warning(
            "DIAG _schedule_polling id=%s interval=%s",
            self._reconcile_identifier,
            self._polling_interval,
        )
        from homeassistant.helpers import event

        # Spreads the first read after a restart across the entities
        # instead of all at once - bounded by the configured interval
        # itself, so that interval stays a real upper bound on staleness
        # rather than being dominated by an unrelated stagger window. Keyed
        # by the entity's own identifier (not the shared physical address),
        # so sibling channels on one multi-channel module poll at different
        # moments instead of colliding every cycle.
        interval_seconds = max(1, int(self._polling_interval.total_seconds()))
        stagger = hash(str(self._reconcile_identifier)) % interval_seconds

        async def _reconcile_if_stale(*args):
            # Skip this cycle if the device's own value was already
            # independently confirmed within the interval - by a push
            # update, another entity's read, or anything else seen on the
            # bus (see pybuspro/core/bus_state.py). A poll this entity
            # provoked itself already re-confirms through the same path,
            # so this only ever skips redundant, not missing, reads.
            bus_state = getattr(self._device, "bus_state", None)
            if bus_state is not None and bus_state.is_confirmed_within(
                self._reconcile_identifier, interval_seconds
            ):
                return
            await self.async_update(*args)

        @callback
        def _start_polling(_now):
            self._unsub_start_poll = None
            # async_track_time_interval only calls its action after a full
            # interval has elapsed, so without this the entity would keep
            # showing whatever state it restored to until the *next*
            # configured interval - up to twice the interval after a
            # restart, or after an options-flow reload that just changed
            # this very setting. Reconciling once right away closes that
            # gap instead of making the user wait for it - always, not
            # debounced, since nothing has necessarily confirmed this
            # entity yet at the moment it starts polling.
            self._hass.async_create_task(self.async_update())
            self._unsub_poll_interval = event.async_track_time_interval(
                self._hass, _reconcile_if_stale, self._polling_interval
            )

        self._unsub_start_poll = event.async_call_later(
            self._hass, stagger, _start_polling
        )

    async def async_will_remove_from_hass(self):
        """Cancel timers, drop callbacks and detach the device from the bus.

        Closing an owned device releases its telegram callback and pending
        tasks (ack watch, init read).
        """
        if self._unsub_start_poll is not None:
            self._unsub_start_poll()
            self._unsub_start_poll = None
        if self._unsub_poll_interval is not None:
            self._unsub_poll_interval()
            self._unsub_poll_interval = None
        if self._device_update_cb is not None:
            try:
                self._device.unregister_device_updated_cb(self._device_update_cb)
            except ValueError:
                pass
            self._device_update_cb = None
        close = getattr(self._device, "close", None) if self._owns_device else None
        if close is not None:
            close()
        await super().async_will_remove_from_hass()

    async def _async_send(self, command):
        """Await a device command; one the device never confirms (only
        possible with confirmation enabled) fails the Home Assistant action.
        """
        from homeassistant.exceptions import HomeAssistantError

        from .pybuspro.devices.device import CommandNotConfirmed

        try:
            await command
        except CommandNotConfirmed as err:
            self._command_not_confirmed()
            self.async_write_ha_state()
            raise HomeAssistantError(str(err)) from err

    def _command_not_confirmed(self):
        """Drop optimistic state after an unconfirmed command."""

    @property
    def should_poll(self):
        """Buspro pushes state; polling is driven by our own timer."""
        return False

    @property
    def name(self):
        return self._device.name

    @property
    def available(self):
        connected = bool(
            self._module.connected if self._module is not None
            else self._hass.data[DATA_BUSPRO].connected
        )
        return self._channel_enabled and connected

    @property
    def unique_id(self):
        return self._configured_unique_id or self._device.device_identifier
