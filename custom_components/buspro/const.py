DOMAIN = "buspro"
DATA_BUSPRO = "buspro"
DATA_BUSPRO_CONFIG = "buspro_config"
CONF_HOST = "host"
CONF_PORT = "port"
CONF_SEND_PORT = "send_port"
CONF_RECEIVE_PORT = "receive_port"
CONF_CLIENT_ADDRESS = "client_address"
DEFAULT_CLIENT_ADDRESS = "200.200"

CONF_DEVICES = "devices"
CONF_ENTITIES = "entities"
CONF_PROFILE = "profile"
CONF_MODEL = "model"
CONF_MANUFACTURER = "manufacturer"
CONF_DEVICE = "device"
CONF_OBJECT_ID = "object_id"
DEFAULT_OBJECT_ID = ""
CONF_UNIQUE_ID = "unique_id"
CONF_OFFSET = "offset"
CONF_MANAGED_DEVICES = "managed_devices"
CONF_DEVICE_TYPE = "device_type"
CONF_CHANNEL_COUNT = "channel_count"
CONF_CHANNELS = "channels"
CONF_CHANNEL_NUMBER = "number"
CONF_CHANNEL_ENABLED = "enabled"
# A generic mixed-output channel's own relay/dimmer load type (see
# catalog "HDL Buspro Mixed Output").
CONF_CHANNEL_LOAD_TYPE = "load_type"
# Dimmer channels driven together as one RGB / RGBW light.
CONF_COLOR_GROUPS = "color_groups"
# Cover channels only. Swaps which physical command (open vs close) Home
# Assistant's open/close actions send, and how the module's own open/close
# status echo is read back - for a curtain motor wired so HDL's open/close
# sense is backwards relative to the room. Default: no swap, today's
# behavior.
CONF_CHANNEL_REVERSE = "reverse"
DEFAULT_CHANNEL_REVERSE = False
# Cover channels only. Seconds a curtain takes to fully open/close. The
# hardware reports no position of its own; setting this enables a
# client-side estimated position (and Home Assistant's set-position
# slider). Left unset (the default): no estimate, open/close/stop only,
# exactly as before this existed.
CONF_CHANNEL_TRAVEL_TIME = "travel_time_seconds"
# Fan channels only. A dimmer-capable output wired to a fan motor that
# doesn't actually tolerate/support variable speed - forces a plain on/off
# fan entity (no percentage) for this one channel, overriding the model's
# own `dimmable`. Left unset: the model's own dimmable flag applies,
# exactly as before this existed.
CONF_CHANNEL_DIMMABLE = "dimmable"
# Multisensor channels only (currently). Overrides the gateway-wide
# state_reconcile_interval for just this one entity - for a capability
# with no passive push path at all (e.g. illuminance on the
# "sensors_in_one" family, which only ever updates via its own active
# poll), the shared gateway interval is deliberately conservative and
# would otherwise be this capability's only update mechanism too. Left
# unset: the gateway-wide interval applies, exactly as before this
# existed. A paired BusproPollIntervalNumber entity (see number.py) lets
# this be adjusted live without a reload, for experimentation - that
# live value, not this YAML default, is what actually takes effect once
# either is set; see sensor.py.
CONF_CHANNEL_POLL_INTERVAL = "poll_interval_seconds"
# Splits one physical address's channels across several HA devices/areas; a
# device-centric YAML entry omitting this belongs to the default device (the
# whole address), keeping pre-existing Device Registry identity unchanged.
CONF_DEVICE_GROUP = "device_group"
DEFAULT_DEVICE_GROUP = None
# HA's suggested starting Area for a device-centric YAML device/group.
CONF_SUGGESTED_AREA = "suggested_area"

DEFAULT_MANUFACTURER = "HDL"
DEFAULT_SENSOR_MODEL = "Buspro device"
DEFAULT_SENSOR_PROFILE = "sensor_status"

COMPOUND_SENSOR_TYPES = {
    "temperature",
    "illuminance",
    "humidity",
    "motion",
    "dry_contact_1",
    "dry_contact_2",
}

DEVICE_TYPE_RELAY = "relay"
DEVICE_TYPE_DIMMER = "dimmer"
DEVICE_TYPE_MIXED_OUTPUT = "mixed_output"
DEVICE_TYPE_DRY_CONTACT = "dry_contact"
DEVICE_TYPE_MULTISENSOR = "multisensor"
DEVICE_TYPE_FLOOR_HEATING = "floor_heating"
DEVICE_TYPE_AC = "ac"
# A wall panel's own UI-element controls (lock, ...) - shares its bus
# address and AC opcode with DEVICE_TYPE_AC, but is a separate physical
# concern (the panel is the box on the wall, not the AC it can control);
# see pybuspro/devices/panel_control.py.
DEVICE_TYPE_PANEL = "panel"
DEVICE_TYPE_COVER = "cover"
DEVICE_TYPE_FAN = "fan"
DEVICE_TYPE_UNIVERSAL_SWITCH = "universal_switch"

# Confirmation state pattern configuration
CONF_ENABLE_CONFIRMATION = "enable_confirmation"
CONF_CONFIRMATION_TIMEOUT = "confirmation_timeout"
CONF_CONFIRMATION_RETRIES = "confirmation_retries"

DEFAULT_ENABLE_CONFIRMATION = False
DEFAULT_CONFIRMATION_TIMEOUT = 5.0
DEFAULT_CONFIRMATION_RETRIES = 3

# Sensor platform measurement types (YAML ``type`` and managed channels)
SENSOR_TYPES = {"illuminance", "temperature", "humidity"}

# Binary sensor types
CONF_MOTION = "motion"
CONF_DRY_CONTACT_1 = "dry_contact_1"
CONF_DRY_CONTACT_2 = "dry_contact_2"
CONF_UNIVERSAL_SWITCH = "universal_switch"
CONF_SINGLE_CHANNEL = "single_channel"
CONF_DRY_CONTACT = "dry_contact"
BINARY_SENSOR_TYPES = {
    CONF_MOTION,
    CONF_DRY_CONTACT_1,
    CONF_DRY_CONTACT_2,
    CONF_UNIVERSAL_SWITCH,
    CONF_SINGLE_CHANNEL,
    CONF_DRY_CONTACT,
}

# Climate presets and their HDL floor-heating mode numbers
PRESET_NONE = "none"
PRESET_AWAY = "away"
PRESET_HOME = "home"
PRESET_SLEEP = "sleep"
HA_PRESET_TO_HDL = {
    PRESET_NONE: 1,
    PRESET_HOME: 2,
    PRESET_SLEEP: 3,
    PRESET_AWAY: 4,
}
HDL_TO_HA_PRESET = {hdl: preset for preset, hdl in HA_PRESET_TO_HDL.items()}

# Per-device AC capability overrides (managed devices and device-centric
# YAML; the legacy ``climate:`` platform already has its own min/max temp
# keys in yaml_compat/climate.py). All optional: unset keeps every
# ``PanelACMode`` offered and the pre-existing 16-30 °C range, exactly as
# before these became configurable.
CONF_AC_HVAC_MODES = "hvac_modes"
CONF_MIN_TEMP = "min_temp"
CONF_MAX_TEMP = "max_temp"
DEFAULT_AC_MIN_TEMP = 16
DEFAULT_AC_MAX_TEMP = 30

# Periodic safety-net re-poll for push-based entities (light/switch/cover/
# climate): user-configurable in the gateway options step; this is only the
# fallback used until the user sets (or before they ever set) their own value.
CONF_STATE_RECONCILE_INTERVAL = "state_reconcile_interval"
DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS = 3600
# A status-read telegram is sent to every channel reconciled at this
# interval, so a low value is only safe when a user opts a *specific*
# channel into it on purpose (via CONF_CHANNEL_POLL_INTERVAL or
# BusproPollIntervalNumber - see poll_interval.py), not as this floor's own
# shared DEFAULT_STATE_RECONCILE_INTERVAL_SECONDS fallback above, which
# every un-overridden entity still uses regardless of this floor. 1 second
# is the real floor (HA's own event loop granularity; asyncio can't usefully
# go faster), deliberately low to let an important sensor with no faster
# passive-push path (e.g. a 12in1 multisensor's motion, confirmed this
# session to only broadcast on a fixed ~60s heartbeat with no faster
# passive mechanism found) be polled close to real-time if the user decides
# that trade-off is worth it for that one channel.
MIN_STATE_RECONCILE_INTERVAL_SECONDS = 1
