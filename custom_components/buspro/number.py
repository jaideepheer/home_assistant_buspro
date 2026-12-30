"""Configuration numbers for HDL Buspro multisensors and smart panels.

Multisensors: temperature / illuminance compensation, PIR sensitivity and
constant lighting parameters. Panels: backlight / standby brightness, press
times, minimum dimming brightness, proximity sensitivity and temperature
broadcast target. All are stored in the device itself (the same values HDL
Buspro Setup Tool edits).
"""

import logging

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import CONF_NAME, EntityCategory, PERCENTAGE, UnitOfTime
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import generate_entity_id

from .entity import BusproDeviceEntity
from .const import (
    CONF_CHANNEL_NUMBER,
    CONF_CHANNEL_POLL_INTERVAL,
    CONF_CHANNELS,
    CONF_DEVICE_TYPE,
    CONF_OBJECT_ID,
    CONF_UNIQUE_ID,
    DATA_BUSPRO_CONFIG,
    DEVICE_TYPE_MULTISENSOR,
    DEVICE_TYPE_PANEL,
    MIN_STATE_RECONCILE_INTERVAL_SECONDS,
    SENSOR_TYPES,
)
from .dimmer import dimmer_settings_definitions
from .helpers.cover_settings import cover_settings_definitions
from .helpers.entity import (
    device_info_for_address,
    managed_channel_state,
    parse_device_address,
    relay_settings_definitions,
)
from .managed import managed_device_info, runtime_managed_devices
from .panel import granite_settings_definitions, panel_settings_definitions
from .helpers.sensor_settings import sensor_settings_definitions
from .pybuspro.devices.cover_settings import (
    off_delay_field,
    on_delay_field,
    run_time_field,
)
from .pybuspro.devices.dimmer import (
    fail_level_field,
    high_limit_field,
    low_limit_field,
    max_dimming_field,
    power_on_level_field,
)
from .pybuspro.devices.relay import (
    off_delay_field,
    off_protect_delay_field,
    on_delay_field,
    POWER_ON_SCENE_ID_FIELD,
    protect_delay_field,
    stair_runtime_field,
)
from .pybuspro.devices import granite
from .pybuspro.devices.panel import (
    BACKLIGHT_BRIGHTNESS,
    BROADCAST_DEVICE,
    BROADCAST_COMPENSATION,
    BROADCAST_SUBNET,
    COMPENSATION_RANGE,
    ECO_DELAY,
    ECO_DELAY_RANGE,
    LONG_PRESS,
    MIN_DIMMING_BRIGHTNESS,
    PROXIMITY_SENSITIVITY,
    STANDBY_LEVEL,
    STANDBY_RETURN_DELAY,
    STANDBY_RETURN_DELAY_RANGE,
)
from .pybuspro.devices.sensor import (
    CONSTANT_LIGHTING_CYCLE,
    CONSTANT_LIGHTING_KI,
    CONSTANT_LIGHTING_KP,
    CONSTANT_LIGHTING_LUX,
    CONSTANT_LIGHTING_MIN_BRIGHTNESS,
    ILLUMINANCE_COMPENSATION,
    PIR_SENSITIVITY,
    PIR_SENSITIVITY_12IN1,
    RELAY_1_OFF_DURATION,
    RELAY_1_ON_DURATION,
    RELAY_1_OPEN_DELAY,
    RELAY_1_PROTECT_TIME,
    RELAY_2_OFF_DURATION,
    RELAY_2_ON_DURATION,
    RELAY_2_OPEN_DELAY,
    RELAY_2_PROTECT_TIME,
    TEMPERATURE_COMPENSATION,
    TEMPERATURE_COMPENSATION_12IN1,
)

_LOGGER = logging.getLogger(__name__)

# Ranges as shown by HDL Buspro Setup Tool.
CONSTANT_LIGHTING_NUMBERS = (
    (CONSTANT_LIGHTING_LUX, "Constant lighting value", (0, 5000), "lx", 1),
    (
        CONSTANT_LIGHTING_CYCLE,
        "Constant lighting control cycle",
        (0.1, 5.0),
        UnitOfTime.SECONDS,
        0.1,
    ),
    (
        CONSTANT_LIGHTING_MIN_BRIGHTNESS,
        "Constant lighting min dimming brightness",
        (0, 100),
        PERCENTAGE,
        1,
    ),
    (CONSTANT_LIGHTING_KP, "Constant lighting KP", (1, 100), PERCENTAGE, 1),
    (CONSTANT_LIGHTING_KI, "Constant lighting KI", (1, 100), PERCENTAGE, 1),
)


def _relay_setup_12in1_numbers(channel, open_delay, protect_time, on_duration, off_duration):
    """Number fields for one of the 12in1 sensor's 2 built-in relay
    channels - see ``RELAY_1_SETUP_12IN1_BLOCK``'s module docstring entry
    in ``pybuspro/devices/sensor/settings.py`` for the byte citations.
    Ranges: open delay 0..25.0s (frm12in1.cs's numOpen1/numOpen2, capped
    at 25.0 - see the module docstring); protect time 0..59s (only
    meaningful under 60, frm12in1.cs:833); durations 0..3600s (1 hour,
    the UI clamp for both)."""
    return (
        (open_delay, f"Relay {channel} open delay", (0, 25.0), UnitOfTime.SECONDS, 0.1),
        (protect_time, f"Relay {channel} protect time", (0, 59), UnitOfTime.SECONDS, 1),
        (on_duration, f"Relay {channel} on duration", (0, 3600), UnitOfTime.SECONDS, 1),
        (off_duration, f"Relay {channel} off duration", (0, 3600), UnitOfTime.SECONDS, 1),
    )


RELAY_1_SETUP_12IN1_NUMBERS = _relay_setup_12in1_numbers(
    1, RELAY_1_OPEN_DELAY, RELAY_1_PROTECT_TIME, RELAY_1_ON_DURATION, RELAY_1_OFF_DURATION
)
RELAY_2_SETUP_12IN1_NUMBERS = _relay_setup_12in1_numbers(
    2, RELAY_2_OPEN_DELAY, RELAY_2_PROTECT_TIME, RELAY_2_ON_DURATION, RELAY_2_OFF_DURATION
)


# (field, name, (min, max), unit, step); ranges as shown by HDL Buspro Setup Tool.
PANEL_NUMBERS = (
    (ECO_DELAY, "Eco mode delay", ECO_DELAY_RANGE, UnitOfTime.SECONDS, 1),
    # The Setup Tool's persisted "Backlight Brightness:" default - not
    # confirmed to be the same value as the live PanelControl backlight_level
    # field (a different opcode), so kept as a separate entity.
    (BACKLIGHT_BRIGHTNESS, "Backlight brightness (default)", (0, 100), PERCENTAGE, 1),
    (STANDBY_LEVEL, "Standby level", (0, 100), PERCENTAGE, 1),
    (
        STANDBY_RETURN_DELAY,
        "Standby return delay",
        STANDBY_RETURN_DELAY_RANGE,
        UnitOfTime.SECONDS,
        1,
    ),
    (LONG_PRESS, "Long press time", (0.3, 25.0), UnitOfTime.SECONDS, 0.1),
    (MIN_DIMMING_BRIGHTNESS, "Min dimming brightness", (0, 100), PERCENTAGE, 1),
    (PROXIMITY_SENSITIVITY, "Proximity sensitivity", (0, 100), PERCENTAGE, 1),
    (
        BROADCAST_COMPENSATION,
        "Temperature compensation",
        COMPENSATION_RANGE,
        "°C",
        1,
    ),
    (BROADCAST_SUBNET, "Temperature broadcast subnet", (0, 254), None, 1),
    (BROADCAST_DEVICE, "Temperature broadcast device", (0, 254), None, 1),
)


async def async_setup_entry(hass, config_entry, async_add_entities):
    module = hass.data[DATA_BUSPRO_CONFIG]["entry_modules"][config_entry.entry_id]
    entities = _sensor_settings_entities(module, hass, config_entry)
    entities.extend(_panel_settings_entities(module, hass, config_entry))
    entities.extend(_granite_settings_entities(module, hass, config_entry))
    entities.extend(_dimmer_settings_entities(module, hass, config_entry))
    entities.extend(_relay_settings_entities(module, hass, config_entry))
    entities.extend(_panel_backlight_level_entities(module, hass, config_entry))
    entities.extend(_cover_settings_entities(module, hass, config_entry))
    entities.extend(_poll_interval_numbers(module, hass, config_entry))
    async_add_entities(entities)


def _poll_interval_numbers(module, hass, config_entry):
    """Live override of the reconcile-poll interval for a multisensor
    channel that has no passive push path fast enough on its own
    (currently: illuminance on the "sensors_in_one" family - see sensor.py's
    ``needs_poll`` - and motion, whose only update path on some families is
    a fixed, slow broadcast heartbeat - see binary_sensor.py's ``needs_poll``).
    Shares one PollIntervalOverride per (address, sensor_type) with the
    matching BusproSensor/BusproBinarySensor - see
    module.get_poll_interval_override."""
    entity_registry = er.async_get(hass)
    entities = []
    # Device-centric YAML channel keys are always these plain strings
    # (sensor.py's ILLUMINANCE_TYPES/binary_sensor.py's CONF_MOTION also
    # match HA's own constants, needed only for their own entity-creation
    # path) - not imported from .sensor/.binary_sensor to avoid pulling
    # those whole platform modules (and their homeassistant.components
    # imports) into number.py's own test/setup path. Each maps to the HA
    # domain its own entity is actually created under, so the registry
    # enabled-state check below looks at the right entity.
    _POLLABLE_CHANNEL_DOMAINS = {"illuminance": "sensor", "motion": "binary_sensor"}
    for device_config in runtime_managed_devices(hass, config_entry):
        if device_config.get(CONF_DEVICE_TYPE) != DEVICE_TYPE_MULTISENSOR:
            continue
        address = parse_device_address(device_config["address"])
        info = managed_device_info(device_config)
        for channel in device_config[CONF_CHANNELS]:
            sensor_type = channel[CONF_CHANNEL_NUMBER]
            domain = _POLLABLE_CHANNEL_DOMAINS.get(sensor_type)
            if domain is None:
                continue
            channel_enabled, create = managed_channel_state(
                entity_registry, domain, channel
            )
            if not create:
                continue
            override = module.get_poll_interval_override(
                address, sensor_type, default=channel.get(CONF_CHANNEL_POLL_INTERVAL)
            )
            entities.append(
                BusproPollIntervalNumber(
                    override,
                    f"{channel[CONF_UNIQUE_ID]}-poll_interval",
                    info,
                    module,
                    # A device with more than one pollable channel (e.g. a
                    # 12in1 multisensor's illuminance and motion both opt
                    # in) would otherwise create two entities both named
                    # the plain "Poll interval", indistinguishable in the
                    # UI - live-confirmed confusing this session.
                    name=f"{sensor_type.capitalize()} poll interval",
                )
            )
    return entities


class BusproPollIntervalNumber(NumberEntity):
    """Live, per-entity override of the reconcile-poll interval (see
    poll_interval.py) - not written to the device, purely local. Changing
    it does not persist across a restart unless also set via
    CONF_CHANNEL_POLL_INTERVAL in YAML; this entity is for experimenting
    with a value before committing it there, matching this project's
    "YAML is declarative, the UI is for experiments" convention."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = MIN_STATE_RECONCILE_INTERVAL_SECONDS
    _attr_native_max_value = 3600
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS

    def __init__(self, override, unique_id, device_info, module, name="Poll interval"):
        self._override = override
        self._module = module
        self._attr_name = name
        self._attr_unique_id = unique_id
        self._attr_device_info = device_info

    @property
    def available(self):
        connected = self._module.connected if self._module is not None else True
        return connected

    @property
    def native_value(self):
        return self._override.value

    async def async_set_native_value(self, value: float) -> None:
        self._override.set(value)
        self.async_write_ha_state()


def _panel_backlight_level_entities(module, hass, config_entry):
    """Wall panels' own LCD backlight brightness (0-100) - same
    ReadPanelAC/ControlPanelAC opcode and bus address as the room's AC
    (see pybuspro/devices/panel_control.py), never the AC itself."""
    from .pybuspro.devices import PanelControl

    entity_registry = er.async_get(hass)
    entities = []
    for device_config in runtime_managed_devices(hass, config_entry):
        if device_config.get(CONF_DEVICE_TYPE) != DEVICE_TYPE_PANEL:
            continue
        address = tuple(int(part) for part in device_config["address"].split("."))
        info = managed_device_info(device_config)
        for channel in device_config[CONF_CHANNELS]:
            if channel[CONF_CHANNEL_NUMBER] != "backlight_level":
                continue
            channel_enabled, create = managed_channel_state(
                entity_registry, "backlight_level", channel
            )
            if not create:
                continue
            device = PanelControl(
                module.hdl, address, channel[CONF_NAME], field="backlight_level"
            )
            if not channel_enabled:
                device.close()
            entities.append(
                BusproPanelBacklightLevel(
                    hass,
                    device,
                    channel[CONF_OBJECT_ID],
                    channel[CONF_UNIQUE_ID],
                    device_info=info,
                    module=module,
                    channel_enabled=channel_enabled,
                )
            )
    return entities


def _panel_settings_entities(module, hass, config_entry):
    entities = []
    for address, (spec, device_info) in panel_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_panel_settings(
            parse_device_address(address), button_count=spec["button_count"]
        )
        for field, name, (minimum, maximum), unit, step in PANEL_NUMBERS:
            entities.append(
                BusproPanelSettingNumber(
                    settings,
                    address,
                    field,
                    name,
                    minimum,
                    maximum,
                    unit,
                    device_info,
                    module,
                    step,
                )
            )
    return entities


# Granite panels; ranges as shown by HDL Buspro Setup Tool.
GRANITE_NUMBERS = (
    (granite.ON_BRIGHTNESS, "Indicator brightness (on)", (0, 100), PERCENTAGE, 1),
    (granite.ECO_DELAY, "Eco mode delay", granite.ECO_DELAY_RANGE, UnitOfTime.SECONDS, 1),
    (granite.PROXIMITY_SENSITIVITY, "Proximity sensitivity", (0, 100), PERCENTAGE, 1),
    (
        granite.BROADCAST_COMPENSATION,
        "Temperature compensation",
        granite.TEMPERATURE_COMPENSATION_RANGE,
        "°C",
        1,
    ),
    (
        granite.HUMIDITY_COMPENSATION,
        "Humidity compensation",
        granite.HUMIDITY_COMPENSATION_RANGE,
        PERCENTAGE,
        1,
    ),
    (granite.BROADCAST_SUBNET, "Temperature broadcast subnet", (0, 254), None, 1),
    (granite.BROADCAST_DEVICE, "Temperature broadcast device", (0, 254), None, 1),
    (granite.SCREEN_DELAY, "Screensaver time", (0, 65535), UnitOfTime.SECONDS, 1),
    (granite.SLEEPLIGHT_LEVEL, "Sleeplight level", (0, 20), None, 1),
    # UIStyle, clock format and date format are dropdowns in the Setup Tool,
    # but their option text lives in a resource file this fork does not have;
    # exposed as the raw index the Setup Tool reads and writes.
    (granite.UI_STYLE_MODE, "UI style", (0, 1), None, 1),
    (granite.CLOCK_FORMAT, "Clock format", (0, 1), None, 1),
    (granite.DATE_FORMAT, "Date format", (0, 24), None, 1),
)


def _granite_settings_entities(module, hass, config_entry):
    entities = []
    for address, (_spec, device_info) in granite_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_granite_settings(parse_device_address(address))
        for field, name, (minimum, maximum), unit, step in GRANITE_NUMBERS:
            entities.append(
                BusproPanelSettingNumber(
                    settings,
                    address,
                    field,
                    name,
                    minimum,
                    maximum,
                    unit,
                    device_info,
                    module,
                    step,
                )
            )
    return entities


# block -> (field name builder, label)
DIMMER_NUMBERS = (
    ("low", low_limit_field, "low limit"),
    ("high", high_limit_field, "high limit"),
    ("max", max_dimming_field, "max dimming"),
    ("fail", fail_level_field, "fail level"),
    ("power_on", power_on_level_field, "power on level"),
)

# Modules with more channels than this (DALI) get their per-channel entities
# disabled; enable the channels in use from the entity registry.
DIMMER_ENABLED_CHANNELS = 8

# block -> (field name builder, label); seconds, as shown by HDL Buspro
# Setup Tool (0 - 65535s).
COVER_NUMBERS = (
    ("run_time", run_time_field, "run time"),
    ("on_delay", on_delay_field, "on delay"),
    ("off_delay", off_delay_field, "off delay"),
)


def _cover_settings_entities(module, hass, config_entry):
    entities = []
    for address, (blocks, channels, device_info) in cover_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_cover_settings(
            parse_device_address(address), channels, blocks
        )
        for channel in range(1, channels + 1):
            for block, field_for, label in COVER_NUMBERS:
                if block not in blocks:
                    continue
                entities.append(
                    BusproCoverSettingNumber(
                        settings,
                        address,
                        field_for(channel),
                        f"Channel {channel} {label}",
                        0,
                        65535,
                        UnitOfTime.SECONDS,
                        device_info,
                        module,
                    )
                )
    return entities


def _dimmer_settings_entities(module, hass, config_entry):
    entities = []
    for address, (blocks, channel_count, device_info) in dimmer_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_dimmer_settings(
            parse_device_address(address), channel_count, blocks
        )
        for channel in range(1, channel_count + 1):
            for block, field_for, label in DIMMER_NUMBERS:
                if block not in blocks:
                    continue
                entity = BusproDimmerSettingNumber(
                    settings,
                    address,
                    field_for(channel),
                    f"Channel {channel} {label}",
                    0,
                    100,
                    PERCENTAGE,
                    device_info,
                    module,
                )
                entity._attr_entity_registry_enabled_default = (
                    channel_count <= DIMMER_ENABLED_CHANNELS
                )
                entities.append(entity)
    return entities


# (group, field builder, label, (min, max), unit, step), one entity per
# channel; ranges as shown by HDL Buspro Setup Tool. Minutes is spelled out
# as "min" rather than UnitOfTime.MINUTES: nothing else in this fork needs
# that member, so it is missing from the lightweight test stubs.
RELAY_CHANNEL_NUMBERS = (
    ("on_delay", on_delay_field, "on delay", (0, 25.0), UnitOfTime.SECONDS, 0.1),
    ("protect_delay", protect_delay_field, "protection delay", (0, 60), "min", 1),
    ("off_delay", off_delay_field, "off delay", (0, 25.0), UnitOfTime.SECONDS, 0.1),
    (
        "off_delay",
        off_protect_delay_field,
        "off protection delay",
        (0, 60),
        "min",
        1,
    ),
    (
        "stair",
        stair_runtime_field,
        "stair light auto-off time",
        (0, 3600),
        UnitOfTime.SECONDS,
        1,
    ),
)

# (group, field, label, (min, max), unit, step), one entity per module - the
# scene to recall after a power loss is scoped to the relay's Area, not a
# channel.
RELAY_MODULE_NUMBERS = (
    (
        "power_on_scene",
        POWER_ON_SCENE_ID_FIELD,
        "power-on recovery scene",
        (0, 255),
        None,
        1,
    ),
)


def _relay_settings_entities(module, hass, config_entry):
    entities = []
    for address, (blocks, channel_count, device_info) in relay_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_relay_settings(
            parse_device_address(address), channel_count, blocks
        )
        for channel in range(1, channel_count + 1):
            for group, field_for, label, (minimum, maximum), unit, step in (
                RELAY_CHANNEL_NUMBERS
            ):
                if group not in blocks:
                    continue
                entities.append(
                    BusproRelaySettingNumber(
                        settings,
                        address,
                        field_for(channel),
                        f"Channel {channel} {label}",
                        minimum,
                        maximum,
                        unit,
                        device_info,
                        module,
                        step,
                    )
                )
        for group, field, label, (minimum, maximum), unit, step in RELAY_MODULE_NUMBERS:
            if group not in blocks:
                continue
            entities.append(
                BusproRelaySettingNumber(
                    settings,
                    address,
                    field,
                    label,
                    minimum,
                    maximum,
                    unit,
                    device_info,
                    module,
                    step,
                )
            )
    return entities


def _sensor_settings_entities(module, hass, config_entry):
    entities = []
    for address, (spec, device_info) in sensor_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_sensor_settings(
            parse_device_address(address), write_flag=spec.get("write_flag", 0)
        )
        fields = []
        # PIR_BLOCK (0x1600) only exists on the "sensors_in_one" family;
        # the 12in1 family (temperature_compensation_12in1 below) never
        # reads it, so this entity would otherwise sit permanently
        # unavailable on that model.
        if "temperature_compensation_12in1" not in spec:
            fields.append((PIR_SENSITIVITY, "PIR sensitivity", (0, 100), PERCENTAGE, 1))
        if spec.get("temperature_compensation"):
            fields.append(
                (
                    TEMPERATURE_COMPENSATION,
                    "Temperature compensation",
                    spec["temperature_compensation"],
                    "°C",
                    1,
                )
            )
        if spec.get("illuminance_compensation"):
            fields.append(
                (
                    ILLUMINANCE_COMPENSATION,
                    "Illuminance compensation",
                    spec["illuminance_compensation"],
                    "lx",
                    1,
                )
            )
        if spec.get("temperature_compensation_12in1"):
            fields.append(
                (
                    TEMPERATURE_COMPENSATION_12IN1,
                    "Temperature compensation",
                    spec["temperature_compensation_12in1"],
                    "°C",
                    1,
                )
            )
        if spec.get("pir_sensitivity_12in1"):
            fields.append(
                (
                    PIR_SENSITIVITY_12IN1,
                    "PIR sensitivity",
                    spec["pir_sensitivity_12in1"],
                    PERCENTAGE,
                    1,
                )
            )
        if spec.get("constant_lighting"):
            fields.extend(CONSTANT_LIGHTING_NUMBERS)
        if spec.get("relay_1_setup_12in1"):
            fields.extend(RELAY_1_SETUP_12IN1_NUMBERS)
        if spec.get("relay_2_setup_12in1"):
            fields.extend(RELAY_2_SETUP_12IN1_NUMBERS)
        for field, name, (minimum, maximum), unit, step in fields:
            entities.append(
                BusproSensorSettingNumber(
                    settings,
                    address,
                    field,
                    name,
                    minimum,
                    maximum,
                    unit,
                    device_info,
                    module,
                    step,
                )
            )
    return entities


class BusproSensorSettingNumber(NumberEntity):
    """One configuration value stored in a multisensor."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_mode = NumberMode.BOX
    _device_label = "Sensor"

    def __init__(
        self,
        settings,
        address,
        field,
        name,
        minimum,
        maximum,
        unit,
        device_info,
        module,
        step=1,
    ):
        self._settings = settings
        self._field = field
        self._module = module
        self._device_update_cb = None
        self._attr_name = name
        self._attr_unique_id = f"buspro-{address}-settings-{field}"
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_device_info = device_info

    async def async_added_to_hass(self):
        await super().async_added_to_hass()

        async def _updated(_device):
            self.async_write_ha_state()

        self._device_update_cb = _updated
        self._settings.register_device_updated_cb(_updated)

    async def async_will_remove_from_hass(self):
        if self._device_update_cb is not None:
            self._settings.unregister_device_updated_cb(self._device_update_cb)
            self._device_update_cb = None
        await super().async_will_remove_from_hass()

    @property
    def available(self):
        return bool(self._module.connected) and self._settings.loaded(self._field)

    @property
    def native_value(self):
        return self._settings.value(self._field)

    async def async_set_native_value(self, value):
        if not self._settings.loaded(self._field):
            raise HomeAssistantError(f"{self._device_label} settings have not been read yet")
        try:
            ok = await self._settings.write(
                self._field,
                value if self._attr_native_step < 1 else int(round(value)),
            )
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        if not ok:
            raise HomeAssistantError(
                f"{self._device_label} did not confirm the new {self.name.lower()}"
            )


class BusproPanelSettingNumber(BusproSensorSettingNumber):
    """One configuration value stored in a smart panel."""

    _device_label = "Panel"


class BusproCoverSettingNumber(BusproSensorSettingNumber):
    """One per-channel motor timing value stored in a curtain module."""

    _device_label = "Curtain"


class BusproDimmerSettingNumber(BusproSensorSettingNumber):
    """One per-channel configuration value stored in a dimmer."""

    _device_label = "Dimmer"


class BusproRelaySettingNumber(BusproSensorSettingNumber):
    """One per-channel (or Area-scoped) configuration value stored in a
    relay module."""

    _device_label = "Relay"


# noinspection PyAbstractClass
class BusproPanelBacklightLevel(BusproDeviceEntity, NumberEntity):
    """A wall panel's own LCD backlight brightness (0-100)."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.SLIDER
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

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
        self.entity_id = generate_entity_id("number.{}", object_id, None, hass)

    async def async_update(self, *args):
        await self._device.read_value()

    @property
    def native_value(self):
        return self._device.value

    async def async_set_native_value(self, value):
        if not self._channel_enabled:
            raise HomeAssistantError("Buspro channel is not configured")
        await self._device.control_value(int(round(value)))
        self.async_write_ha_state()
