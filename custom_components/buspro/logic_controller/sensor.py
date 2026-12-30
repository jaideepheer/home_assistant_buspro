"""Diagnostic sensors of HDL logic controllers (firmware, last seen, logic
group remarks)."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory

from . import logic_controller_coordinator, logic_controller_definitions
from ..pybuspro.devices.logic_controller import MAX_LOGIC_GROUP, MIN_LOGIC_GROUP


def logic_controller_diagnostic_sensors(hass, module, config_entry):
    """Create firmware and last-seen diagnostics for logic controllers."""
    entities = []
    for address, device_info in logic_controller_definitions(
        hass, config_entry
    ).items():
        coordinator = logic_controller_coordinator(module, address)
        entities.extend(
            (
                BusproLogicControllerDiagnosticSensor(
                    coordinator,
                    address,
                    "firmware",
                    "Firmware version",
                    device_info,
                    module=module,
                ),
                BusproLogicControllerDiagnosticSensor(
                    coordinator,
                    address,
                    "last_seen",
                    "Last seen",
                    device_info,
                    module=module,
                ),
            )
        )
    return entities


class BusproLogicControllerDiagnosticSensor(SensorEntity):
    """Read-only logic-controller diagnostic value."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator, address, sensor_type, name, device_info, module=None):
        self._coordinator = coordinator
        self._sensor_type = sensor_type
        self._module = module
        self._device_update_cb = None
        self._attr_name = name
        self._attr_device_info = device_info
        self._attr_unique_id = f"buspro-{address}-logic-{sensor_type}"
        if sensor_type == "last_seen":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP

    async def async_added_to_hass(self):
        await super().async_added_to_hass()

        async def _updated(_device):
            self.async_write_ha_state()

        self._device_update_cb = _updated
        self._coordinator.register_device_updated_cb(_updated)

    async def async_will_remove_from_hass(self):
        if self._device_update_cb is not None:
            self._coordinator.unregister_device_updated_cb(
                self._device_update_cb
            )
            self._device_update_cb = None
        await super().async_will_remove_from_hass()

    @property
    def available(self):
        connected = self._module.connected if self._module is not None else True
        return connected and self.native_value is not None

    @property
    def native_value(self):
        if self._sensor_type == "firmware":
            return self._coordinator.firmware_version
        return self._coordinator.last_seen

    @property
    def extra_state_attributes(self):
        if self._sensor_type != "firmware":
            return None
        return {"raw_payload": self._coordinator.firmware_payload}


def logic_controller_group_remark_sensors(hass, module, config_entry):
    """Create one read-only sensor per logic controller's 12 logic groups,
    each showing that group's remark (name), as set up in HDL's own Setup
    Tool. Read-only: this pass does not expose writing a remark, or any of
    the rest of the group's own rule configuration (pin conditions,
    targets, table remarks, ...)."""
    entities = []
    for address, device_info in logic_controller_definitions(
        hass, config_entry
    ).items():
        coordinator = logic_controller_coordinator(module, address)
        for group in range(MIN_LOGIC_GROUP, MAX_LOGIC_GROUP + 1):
            entities.append(
                BusproLogicControllerGroupRemarkSensor(
                    coordinator, address, group, device_info, module=module,
                )
            )
    return entities


class BusproLogicControllerGroupRemarkSensor(SensorEntity):
    """Read-only remark of one of a logic controller's 12 logic groups."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator, address, group, device_info, module=None):
        self._coordinator = coordinator
        self._group = group
        self._module = module
        self._device_update_cb = None
        self._attr_name = f"Logic group {group} remark"
        self._attr_device_info = device_info
        self._attr_unique_id = f"buspro-{address}-logic-group-{group}-remark"

    async def async_added_to_hass(self):
        await super().async_added_to_hass()

        async def _updated(_device):
            self.async_write_ha_state()

        self._device_update_cb = _updated
        self._coordinator.register_device_updated_cb(_updated)

    async def async_will_remove_from_hass(self):
        if self._device_update_cb is not None:
            self._coordinator.unregister_device_updated_cb(
                self._device_update_cb
            )
            self._device_update_cb = None
        await super().async_will_remove_from_hass()

    @property
    def available(self):
        connected = self._module.connected if self._module is not None else True
        return connected and self.native_value is not None

    @property
    def native_value(self):
        return self._coordinator.group_remark(self._group)
