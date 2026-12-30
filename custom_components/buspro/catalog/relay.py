"""Relay actuator models."""

from ..const import DEVICE_TYPE_RELAY
from .model_spec import DeviceSpec


# Every plain relay module below sends its ON delay and protection delay
# unconditionally (see pybuspro/devices/relay/settings.py); the OFF-delay,
# stair-light and power-on-scene groups need a live capture to confirm per
# model before being enabled here too.
_STANDARD_RELAY_SETTINGS = ("on_delay", "protect_delay")


RELAY_MODELS = {
    "HDL-MR0410.431": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=4, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR0810.432": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=8, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR1210.433": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=12, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR1610.433": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=16, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR0416.431": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=4, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR0416C.431": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=4, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR0416D.431": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=4, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR0816.432": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=8, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR0816C.232": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=8, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR0816D.432": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=8, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR1216.433": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=12, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR1616.434": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=16, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR1216D.433": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=12, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR0420C.431": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=4, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR0820C.432": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=8, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
    "HDL-MR1220C.433": DeviceSpec(
        device_type=DEVICE_TYPE_RELAY, channels=12, relay_settings=_STANDARD_RELAY_SETTINGS
    ),
}
