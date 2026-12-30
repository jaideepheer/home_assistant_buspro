"""
This component provides switch support for Buspro.

For more details about this platform, please refer to the documentation at
https://home-assistant.io/components/...
"""

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import CONF_NAME, EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import generate_entity_id

from .entity import BusproDeviceEntity
from .helpers.entity import (
    device_info_for_address,
    managed_channel_state,
    parse_device_address,
    relay_settings_definitions,
    sync_registry_enabled_state,
)
from .logic_controller.switch import logic_controller_equipment_enable_switches
from .panel import granite_settings_definitions, panel_settings_definitions
from .helpers.sensor_settings import sensor_settings_definitions
from .pybuspro.devices import granite
from .pybuspro.devices.relay import (
    exclusion_field,
    POWER_ON_SCENE_ENABLED_FIELD,
    stair_enable_field,
)
from .pybuspro.devices.panel import (
    BROADCAST_TEMPERATURE,
    ECO_MODE,
    PROXIMITY_SENSING,
    SOUND_ENABLE,
    WAKE_UP,
)
from .const import (
    CONF_CHANNELS,
    CONF_DEVICE_TYPE,
    CONF_OBJECT_ID,
    CONF_UNIQUE_ID,
    CONF_CHANNEL_NUMBER,
    DATA_BUSPRO_CONFIG,
    DEVICE_TYPE_AC,
    DEVICE_TYPE_PANEL,
    DEVICE_TYPE_RELAY,
    DEVICE_TYPE_UNIVERSAL_SWITCH,
)
from .managed import (
    runtime_managed_devices,
    channels_for_device_type,
    is_runtime_channel,
    managed_device_info,
)
from homeassistant.helpers import entity_registry as er
from .yaml_compat.switch import PLATFORM_SCHEMA, async_setup_platform  # noqa: F401

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up UI-managed Buspro relay channels and universal switches."""
    from .pybuspro.devices import RelayModule, UniversalSwitch

    module = hass.data[DATA_BUSPRO_CONFIG]["entry_modules"][config_entry.entry_id]
    entity_registry = er.async_get(hass)
    entities = []
    relay_modules = {}
    for device_config in runtime_managed_devices(hass, config_entry):
        address = tuple(int(part) for part in device_config["address"].split("."))
        info = managed_device_info(device_config)
        for channel in channels_for_device_type(
            device_config, DEVICE_TYPE_RELAY
        ):
            channel_enabled = is_runtime_channel(channel)
            runtime_enabled = sync_registry_enabled_state(
                entity_registry,
                "switch",
                channel[CONF_UNIQUE_ID],
                channel_enabled,
            )
            if not runtime_enabled and channel_enabled:
                continue
            relay_module = relay_modules.get(address)
            if relay_module is None:
                relay_module = RelayModule(module.hdl, address)
                relay_modules[address] = relay_module
            device = relay_module.channel(
                channel[CONF_CHANNEL_NUMBER],
                channel[CONF_NAME] or f"Channel {channel[CONF_CHANNEL_NUMBER]}",
            )
            entities.append(
                BusproSwitch(
                    hass,
                    device,
                    channel[CONF_OBJECT_ID],
                    channel[CONF_UNIQUE_ID],
                    device_info=info,
                    channel_enabled=channel_enabled,
                    module=module,
                )
            )
        for channel in channels_for_device_type(
            device_config, DEVICE_TYPE_UNIVERSAL_SWITCH
        ):
            channel_enabled = is_runtime_channel(channel)
            runtime_enabled = sync_registry_enabled_state(
                entity_registry,
                "switch",
                channel[CONF_UNIQUE_ID],
                channel_enabled,
            )
            if not runtime_enabled and channel_enabled:
                continue
            # Unlike a relay channel, a universal switch owns its bus
            # callback directly (no shared coordinator), so a disabled
            # entity - never added, so never closed on removal - must be
            # closed here instead or its callback registration would leak.
            device = UniversalSwitch(
                module.hdl,
                address,
                int(channel[CONF_CHANNEL_NUMBER]),
                channel[CONF_NAME] or f"Switch {channel[CONF_CHANNEL_NUMBER]}",
            )
            if not channel_enabled:
                device.close()
            entities.append(
                BusproSwitch(
                    hass,
                    device,
                    channel[CONF_OBJECT_ID],
                    channel[CONF_UNIQUE_ID],
                    device_info=info,
                    channel_enabled=channel_enabled,
                    module=module,
                    # read_status() reuses the same ReadStatusOfUniversalSwitch
                    # read the device already sends once at startup, so the
                    # default periodic reconcile (polling=True) applies here
                    # too, same as a relay channel.
                )
            )
    entities.extend(_sensor_settings_switches(module, hass, config_entry))
    entities.extend(_relay_settings_switches(module, hass, config_entry))
    entities.extend(_panel_settings_switches(module, hass, config_entry))
    entities.extend(_granite_settings_switches(module, hass, config_entry))
    entities.extend(_panel_backlight_switches(module, hass, config_entry))
    entities.extend(_panel_wake_trigger_switches(module, hass, config_entry))
    entities.extend(_ac_lock_switches(module, hass, config_entry))
    entities.extend(logic_controller_equipment_enable_switches(hass, module, config_entry))
    async_add_entities(entities)


SENSOR_SETTING_SWITCH_NAMES = {
    "sensor_broadcast": "Sensor broadcast",
    "temperature_sensor": "Enable temperature sensor",
    "illuminance_sensor": "Enable brightness sensor",
    "pir_sensor": "Enable PIR sensor",
    "dry_contact_1": "Enable dry contact 1",
    "dry_contact_2": "Enable dry contact 2",
    "uv_switch_1": "Enable UV switch 1",
    "uv_switch_2": "Enable UV switch 2",
    "logic_condition": "Logic status as condition",
    "status_led": "Working status LED",
    "pir_led": "PIR LED",
    "constant_lighting": "Constant lighting",
    # ENABLE_12IN1_BLOCK (12in1 sensor family's own "Enable sensors" -
    # different opcode/byte layout than the sensors_in_one fields above,
    # see pybuspro/devices/sensor/settings.py).
    "temperature_sensor_12in1": "Enable temperature sensor",
    "illuminance_sensor_12in1": "Enable brightness sensor",
    "pir_sensor_12in1": "Enable PIR sensor",
    "ultrasonic_sensor_12in1": "Enable ultrasonic sensor",
    "dry_contact_1_12in1": "Enable dry contact 1",
    "dry_contact_2_12in1": "Enable dry contact 2",
    "uv_switch_1_12in1": "Enable UV switch 1",
    "uv_switch_2_12in1": "Enable UV switch 2",
    "logic_condition_12in1": "Logic status as condition",
    # RELAY_1_SETUP_12IN1_BLOCK/RELAY_2_SETUP_12IN1_BLOCK's mode byte - see
    # pybuspro/devices/sensor/settings.py's module docstring. True = Cycle
    # mode, False = Normal mode (frm12in1.cs's rbRelay1/rbRelay2, the
    # decompiled source's own "Clycle mode" typo not copied here).
    "relay_1_mode_12in1": "Relay 1 cycle mode",
    "relay_2_mode_12in1": "Relay 2 cycle mode",
}


def _sensor_settings_switches(module, hass, config_entry):
    """On/off configuration options stored in supported multisensors."""
    entities = []
    for address, (spec, device_info) in sensor_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_sensor_settings(
            parse_device_address(address), write_flag=spec.get("write_flag", 0)
        )
        for field in spec.get("switches", ()):
            entities.append(
                BusproSensorSettingSwitch(
                    settings,
                    address,
                    field,
                    SENSOR_SETTING_SWITCH_NAMES[field],
                    device_info,
                    module,
                )
            )
    return entities


def _relay_settings_switches(module, hass, config_entry):
    """On/off configuration options stored in supported relay modules."""
    entities = []
    for address, (blocks, channel_count, device_info) in relay_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_relay_settings(
            parse_device_address(address), channel_count, blocks
        )
        if "stair" in blocks:
            for channel in range(1, channel_count + 1):
                entities.append(
                    BusproRelaySettingSwitch(
                        settings,
                        address,
                        stair_enable_field(channel),
                        f"Channel {channel} stair light auto-off",
                        device_info,
                        module,
                    )
                )
            for pair in range(1, channel_count // 2 + 1):
                entities.append(
                    BusproRelaySettingSwitch(
                        settings,
                        address,
                        exclusion_field(pair),
                        f"Channel {pair * 2 - 1}/{pair * 2} exclusion",
                        device_info,
                        module,
                    )
                )
        if "power_on_scene" in blocks:
            entities.append(
                BusproRelaySettingSwitch(
                    settings,
                    address,
                    POWER_ON_SCENE_ENABLED_FIELD,
                    "Restore scene on power on",
                    device_info,
                    module,
                )
            )
    return entities


PANEL_SETTING_SWITCHES = (
    (ECO_MODE, "Eco mode"),
    (WAKE_UP, "Wake up and trigger"),
    (PROXIMITY_SENSING, "Proximity sensing"),
    (BROADCAST_TEMPERATURE, "Broadcast temperature"),
    (SOUND_ENABLE, "Key press beep"),
)


def _panel_settings_switches(module, hass, config_entry):
    """On/off configuration options stored in supported smart panels."""
    entities = []
    for address, (spec, device_info) in panel_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_panel_settings(
            parse_device_address(address), button_count=spec["button_count"]
        )
        for field, name in PANEL_SETTING_SWITCHES:
            entities.append(
                BusproPanelSettingSwitch(
                    settings, address, field, name, device_info, module
                )
            )
    return entities


def _panel_backlight_switches(module, hass, config_entry):
    """Wall panels' own LCD backlight on/off - same ReadPanelAC/
    ControlPanelAC opcode and bus address as the room's AC (see
    pybuspro/devices/panel_control.py), never the AC itself."""
    from .pybuspro.devices import PanelControl

    entity_registry = er.async_get(hass)
    entities = []
    for device_config in runtime_managed_devices(hass, config_entry):
        if device_config.get(CONF_DEVICE_TYPE) != DEVICE_TYPE_PANEL:
            continue
        address = tuple(int(part) for part in device_config["address"].split("."))
        info = managed_device_info(device_config)
        for channel in device_config[CONF_CHANNELS]:
            if channel[CONF_CHANNEL_NUMBER] != "backlight_on":
                continue
            channel_enabled, create = managed_channel_state(
                entity_registry, "backlight_on", channel
            )
            if not create:
                continue
            device = PanelControl(
                module.hdl, address, channel[CONF_NAME], field="backlight_on"
            )
            if not channel_enabled:
                device.close()
            entities.append(
                BusproPanelBacklightSwitch(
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


def _panel_wake_trigger_switches(module, hass, config_entry):
    """Wall panels' "touch that wakes the backlight also presses the
    button" setting - a different opcode family entirely (ReadPanelAC's
    sibling ReadPanelBehaviour, see pybuspro/devices/panel_wake_trigger.py),
    confirmed via this installation's own panel family's Setup Tool code
    path (EnviroPanel.cs), not fields.py's unrelated-model WAKE_UP."""
    from .pybuspro.devices import PanelWakeTrigger

    entity_registry = er.async_get(hass)
    entities = []
    for device_config in runtime_managed_devices(hass, config_entry):
        if device_config.get(CONF_DEVICE_TYPE) != DEVICE_TYPE_PANEL:
            continue
        address = tuple(int(part) for part in device_config["address"].split("."))
        info = managed_device_info(device_config)
        for channel in device_config[CONF_CHANNELS]:
            if channel[CONF_CHANNEL_NUMBER] != "wake_trigger":
                continue
            channel_enabled, create = managed_channel_state(
                entity_registry, "wake_trigger", channel
            )
            if not create:
                continue
            device = PanelWakeTrigger(module.hdl, address, channel[CONF_NAME])
            if not channel_enabled:
                device.close()
            entities.append(
                BusproPanelWakeTriggerSwitch(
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


def _ac_lock_switches(module, hass, config_entry):
    """An AC-panel's own lock (PanelACCommand.LOCK_AC) - distinct from the
    panel's keypad lock (PanelControlCommand.LOCK, see
    _panel_settings_switches) even though both are read/written through
    PanelControl on the same shared AC opcode."""
    from .pybuspro.devices import PanelControl

    entity_registry = er.async_get(hass)
    entities = []
    for device_config in runtime_managed_devices(hass, config_entry):
        if device_config.get(CONF_DEVICE_TYPE) != DEVICE_TYPE_AC:
            continue
        address = tuple(int(part) for part in device_config["address"].split("."))
        info = managed_device_info(device_config)
        for channel in device_config[CONF_CHANNELS]:
            if channel[CONF_CHANNEL_NUMBER] != "lock_ac":
                continue
            channel_enabled, create = managed_channel_state(
                entity_registry, "lock_ac", channel
            )
            if not create:
                continue
            device = PanelControl(
                module.hdl, address, channel[CONF_NAME], field="lock_ac"
            )
            if not channel_enabled:
                device.close()
            entities.append(
                BusproPanelBacklightSwitch(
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


GRANITE_SETTING_SWITCHES = (
    (granite.ECO_MODE, "Eco mode"),
    (granite.PROXIMITY_SENSING, "Proximity sensing"),
    (granite.BROADCAST_TEMPERATURE, "Broadcast temperature"),
    (granite.DISPLAY_HUMIDITY, "Display humidity"),
    (granite.DISPLAY_TEMPERATURE, "Display indoor temperature"),
    (granite.BROADCAST_VOLTAGE, "Broadcast voltage"),
    (granite.SCREENSAVER_PASSWORD, "Screensaver password"),
    (granite.UNIVERSAL_PASSWORD, "Universal password"),
    (granite.SLEEP_MODE_ENABLED, "Sleep mode"),
    (granite.SLEEPLIGHT_ENABLED, "Sleeplight"),
    *(
        (granite.page_field(page), f"Page {page.replace('_', ' ')}")
        for page in granite.PAGE_NAMES
    ),
    *(
        (granite.scene_shortcut_field(number), f"Scene shortcut {number}")
        for number in range(1, granite.SCENE_SHORTCUT_COUNT + 1)
    ),
)


def _granite_settings_switches(module, hass, config_entry):
    """On/off configuration options stored in Granite panels."""
    entities = []
    for address, (_spec, device_info) in granite_settings_definitions(
        hass, config_entry
    ).items():
        settings = module.get_granite_settings(parse_device_address(address))
        for field, name in GRANITE_SETTING_SWITCHES:
            entities.append(
                BusproPanelSettingSwitch(
                    settings, address, field, name, device_info, module
                )
            )
    return entities


class BusproSensorSettingSwitch(SwitchEntity):
    """One on/off option stored in a multisensor (HDL Setup Tool checkbox)."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True
    _attr_should_poll = False
    _device_label = "Sensor"

    def __init__(self, settings, address, field, name, device_info, module):
        self._settings = settings
        self._field = field
        self._module = module
        self._device_update_cb = None
        self._attr_name = name
        self._attr_unique_id = f"buspro-{address}-settings-{field}"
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
    def is_on(self):
        return self._settings.value(self._field)

    async def async_turn_on(self, **kwargs):
        await self._write(True)

    async def async_turn_off(self, **kwargs):
        await self._write(False)

    async def _write(self, value):
        if not self._settings.loaded(self._field):
            raise HomeAssistantError(f"{self._device_label} settings have not been read yet")
        if not await self._settings.write(self._field, value):
            raise HomeAssistantError(
                f"{self._device_label} did not confirm the change to {self._attr_name}"
            )


class BusproPanelSettingSwitch(BusproSensorSettingSwitch):
    """One on/off option stored in a smart panel."""

    _device_label = "Panel"


class BusproRelaySettingSwitch(BusproSensorSettingSwitch):
    """One on/off option stored in a relay module."""

    _device_label = "Relay"


# noinspection PyAbstractClass
class BusproPanelBacklightSwitch(BusproDeviceEntity, SwitchEntity):
    """A wall panel's own LCD backlight on/off."""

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
        self.entity_id = generate_entity_id("switch.{}", object_id, None, hass)

    async def async_update(self, *args):
        await self._device.read_value()

    @property
    def is_on(self):
        return self._device.value

    async def async_turn_on(self, **kwargs):
        if not self._channel_enabled:
            raise HomeAssistantError("Buspro channel is not configured")
        await self._device.control_value(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        if not self._channel_enabled:
            raise HomeAssistantError("Buspro channel is not configured")
        await self._device.control_value(False)
        self.async_write_ha_state()


class BusproPanelWakeTriggerSwitch(BusproPanelBacklightSwitch):
    """A wall panel's "touch that wakes the backlight also presses the
    button" setting - same read_value/control_value/value shape as
    backlight, different device class and opcode underneath."""


# noinspection PyAbstractClass
class BusproSwitch(BusproDeviceEntity, SwitchEntity):
    """Representation of a Buspro switch."""

    def __init__(
        self,
        hass,
        device,
        object_id,
        unique_id=None,
        device_info=None,
        channel_enabled=True,
        module=None,
        polling=True,
    ):
        self._hass = hass
        self._device = device
        self._module = module
        self._configured_unique_id = unique_id
        self._attr_device_info = device_info or device_info_for_address(
            hass, device.device_address
        )
        self._attr_extra_state_attributes = {
            "channel_number": device.channel_number,
            "channel_configured": channel_enabled,
        }
        self._channel_enabled = channel_enabled
        self._attr_entity_registry_enabled_default = channel_enabled
        # Some devices (e.g. a universal switch) have no bus command to
        # re-request status on demand, so there is nothing for a periodic
        # reconcile to read; async_update then stays a no-op.
        self._polling_interval = self._reconcile_interval(module) if polling else None
        self.entity_id = generate_entity_id("switch.{}", object_id, None, hass)

    async def async_update(self, *args):
        if self._polling_interval is not None:
            await self._device.read_status()

    @property
    def is_on(self):
        """Return true if the switch is on."""
        return self._device.is_on

    async def async_turn_on(self, **kwargs):
        """Instruct the switch to turn on."""
        if not self._channel_enabled:
            raise HomeAssistantError("Buspro channel is not configured")
        await self._async_send(self._device.set_on())
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        """Instruct the switch to turn off."""
        if not self._channel_enabled:
            raise HomeAssistantError("Buspro channel is not configured")
        await self._async_send(self._device.set_off())
        self.async_write_ha_state()
