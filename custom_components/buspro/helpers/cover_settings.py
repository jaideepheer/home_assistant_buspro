"""Helper for curtain/cover channel configuration (motor timing, name).

Kept free of any ``homeassistant.components.*`` import, like
``helpers/sensor_settings.py``, so platforms other than ``cover`` can import
it without pulling in the cover platform's own dependencies.
"""

from ..catalog import DEVICE_CATALOG, DeviceSpec
from ..managed import channel_count, managed_device_info, runtime_managed_devices
from ..const import CONF_DEVICE_TYPE, CONF_MODEL, DEVICE_TYPE_COVER


def cover_settings_definitions(hass, config_entry):
    """Return ``{address: (blocks, channel_count, device_info)}`` of UI-managed
    curtain modules whose per-channel motor timing and channel name can be
    edited (the relay/switch curtain family, see
    pybuspro/devices/cover_settings.py). Covers are managed-UI-only in this
    fork, so unlike dimmer/sensor/panel there is no legacy registry path."""
    found = {}
    for device_config in runtime_managed_devices(hass, config_entry):
        if device_config.get(CONF_DEVICE_TYPE) != DEVICE_TYPE_COVER:
            continue
        spec = DEVICE_CATALOG.get(device_config.get(CONF_MODEL)) or DeviceSpec()
        if not spec.curtain_settings:
            continue
        found[device_config["address"]] = (
            tuple(spec.curtain_settings),
            channel_count(device_config),
            managed_device_info(device_config),
        )
    return found
