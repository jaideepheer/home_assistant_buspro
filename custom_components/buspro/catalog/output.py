"""Cover, fan, and universal-switch output models."""

from ..const import DEVICE_TYPE_COVER, DEVICE_TYPE_FAN, DEVICE_TYPE_UNIVERSAL_SWITCH
from .model_spec import DeviceSpec

# Relay/switch curtain family (no real position feedback): per-channel motor
# run time, on/off delay and device-stored name, see pybuspro/devices/cover_settings.py.
CURTAIN_SETTINGS = ("run_time", "on_delay", "off_delay", "remark")

OUTPUT_MODELS = {
    "HDL-MW02.431": DeviceSpec(
        device_type=DEVICE_TYPE_COVER, channels=2, curtain_settings=CURTAIN_SETTINGS
    ),
    "HDL-MWM45.431": DeviceSpec(
        device_type=DEVICE_TYPE_COVER,
        channels=64,
        configurable_channels=True,
        curtain_settings=CURTAIN_SETTINGS,
    ),
    "HDL Buspro Curtain Controller": DeviceSpec(
        device_type=DEVICE_TYPE_COVER,
        channels=64,
        configurable_channels=True,
        generic=True,
        curtain_settings=CURTAIN_SETTINGS,
    ),
    "HDL Buspro Variable-speed Fan Output": DeviceSpec(
        device_type=DEVICE_TYPE_FAN,
        channels=64,
        configurable_channels=True,
        dimmable=True,
        generic=True,
    ),
    "HDL Buspro On/Off Fan Output": DeviceSpec(
        device_type=DEVICE_TYPE_FAN,
        channels=64,
        configurable_channels=True,
        dimmable=False,
        generic=True,
    ),
    "HDL Buspro Universal Switch": DeviceSpec(
        device_type=DEVICE_TYPE_UNIVERSAL_SWITCH,
        channels=64,
        configurable_channels=True,
        generic=True,
    ),
}
