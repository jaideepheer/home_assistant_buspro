"""Equipment-enable switch of HDL logic controllers."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from . import logic_controller_coordinator, logic_controller_definitions


def logic_controller_equipment_enable_switches(hass, module, config_entry):
    """Create the equipment/device-enable switch for registered logic
    controllers."""
    return [
        BusproLogicControllerEquipmentEnableSwitch(
            logic_controller_coordinator(module, address), address, device_info,
            module=module,
        )
        for address, device_info in logic_controller_definitions(
            hass, config_entry
        ).items()
    ]


class BusproLogicControllerEquipmentEnableSwitch(SwitchEntity):
    """Enable or disable an HDL logic controller's whole rule engine."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True
    _attr_name = "Logic engine enabled"
    _attr_should_poll = False

    def __init__(self, coordinator, address, device_info, module=None):
        self._coordinator = coordinator
        self._module = module
        self._device_update_cb = None
        self._attr_device_info = device_info
        self._attr_unique_id = f"buspro-{address}-logic-equipment-enable"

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
        return connected and self._coordinator.equipment_enable is not None

    @property
    def is_on(self):
        return self._coordinator.equipment_enable

    async def async_turn_on(self, **kwargs):
        await self._coordinator.write_equipment_enable(True)

    async def async_turn_off(self, **kwargs):
        await self._coordinator.write_equipment_enable(False)
