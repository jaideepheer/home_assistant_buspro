"""Climate and floor-heating models."""

from ..const import DEVICE_TYPE_AC, DEVICE_TYPE_FLOOR_HEATING
from .model_spec import DeviceSpec

# "climate" must stay first: async_setup_entry (climate.py) takes the AC
# entity's own channel from CONF_CHANNELS[0]. "lock_ac" is the AC-panel
# lock switch (pybuspro/devices/panel_control.py's "lock_ac" field) - same
# capability mechanism panel_control.py's own model used to add
# backlight_on/wake_trigger after launch, so an already-configured AC
# device simply doesn't offer it until the user re-opens/re-saves it.
CLIMATE_MODELS = {
    "HDL-MFH04.432": DeviceSpec(device_type=DEVICE_TYPE_FLOOR_HEATING, channels=4),
    "HDL-MFH06.432": DeviceSpec(device_type=DEVICE_TYPE_FLOOR_HEATING, channels=6),
    "HDL-M/HVAC8.1": DeviceSpec(
        device_type=DEVICE_TYPE_AC, capabilities=("climate", "lock_ac")
    ),
    "HDL-MPED4.431": DeviceSpec(
        device_type=DEVICE_TYPE_AC, capabilities=("climate", "lock_ac")
    ),
    "HDL Buspro AC Controller": DeviceSpec(
        device_type=DEVICE_TYPE_AC,
        capabilities=("climate", "lock_ac"),
        generic=True,
    ),
}
