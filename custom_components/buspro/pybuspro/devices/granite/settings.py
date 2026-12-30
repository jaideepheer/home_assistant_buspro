"""Reads and writes the configuration parameters of one Granite panel."""

import asyncio
import logging
from collections import namedtuple

from ..device import startup_read_delay
from ..settings_base import SettingsDevice
from ...helpers.enums import OperateCode

_LOGGER = logging.getLogger(__name__)

_READ_SPACING_SECONDS = 1
_RETRY_SECONDS = 60
_REFRESH_SECONDS = 30 * 60
_WRITE_TIMEOUT_SECONDS = 5
_SENSOR_SECONDS = 60

# 0xE440 [id, 0] -> 0xE441 [id, 0, value...]
_HUMIDITY_ID = 0x45  # one byte, percent
_VOLTAGE_ID = 0x02  # two bytes, tenths of a volt

# Parameter: scope bytes, id, bytes returned by a read, bytes written.
_Parameter = namedtuple("_Parameter", "scope id length write_length")

_DEVICE_SCOPE = (0x00, 0x00, 0x01)
_PROXIMITY_SCOPE = (0x05, 0x01, 0x01)

BRIGHTNESS = "brightness"
ECO = "eco"
LANGUAGE_BLOCK = "language_block"
BROADCAST = "broadcast"
ENVIRONMENT = "environment"
DISPLAY = "display"
HUMIDITY = "humidity"
PROXIMITY = "proximity"
ACCURACY = "accuracy"
SCREENSAVER = "screensaver"
PAGES = "pages"
FUNCTIONS = "functions"
SCENE_SHORTCUTS = "scene_shortcuts"
PROXIMITY_LEVEL = "proximity_level"
GLOBAL_TEMPERATURE_TYPE = "global_temperature_type"
TIME_DATE_DISPLAY_MODE = "time_date_display_mode"
SCREEN_TIME = "screen_time"
UI_STYLE = "ui_style"
SLEEP_MODE = "sleep_mode"
SLEEPLIGHT = "sleeplight"

PARAMETERS = {
    BRIGHTNESS: _Parameter(_DEVICE_SCOPE, 0x05, 1, 1),
    ECO: _Parameter(_DEVICE_SCOPE, 0x10, 2, 2),
    LANGUAGE_BLOCK: _Parameter(_DEVICE_SCOPE, 0x13, 1, 1),
    BROADCAST: _Parameter(_DEVICE_SCOPE, 0x07, 5, 4),
    ENVIRONMENT: _Parameter(_DEVICE_SCOPE, 0x15, 14, 14),
    DISPLAY: _Parameter(_DEVICE_SCOPE, 0x17, 8, 8),
    ACCURACY: _Parameter(_DEVICE_SCOPE, 0x21, 1, 1),
    SCREENSAVER: _Parameter(_DEVICE_SCOPE, 0x1B, 6, 6),
    PAGES: _Parameter(_DEVICE_SCOPE, 0x14, 1, 1),
    FUNCTIONS: _Parameter(_DEVICE_SCOPE, 0x0F, 5, 5),
    SCENE_SHORTCUTS: _Parameter(_DEVICE_SCOPE, 0x0E, 4, 4),
    HUMIDITY: _Parameter(_DEVICE_SCOPE, 0x19, 1, 1),
    PROXIMITY: _Parameter(_PROXIMITY_SCOPE, 0x01, 1, 1),
    PROXIMITY_LEVEL: _Parameter(_PROXIMITY_SCOPE, 0x02, 1, 1),
    GLOBAL_TEMPERATURE_TYPE: _Parameter(_DEVICE_SCOPE, 0x06, 1, 1),
    TIME_DATE_DISPLAY_MODE: _Parameter(_DEVICE_SCOPE, 0x09, 2, 2),
    SCREEN_TIME: _Parameter(_DEVICE_SCOPE, 0x11, 2, 2),
    UI_STYLE: _Parameter(_DEVICE_SCOPE, 0x12, 1, 1),
    SLEEP_MODE: _Parameter(_DEVICE_SCOPE, 0x18, 5, 5),
    SLEEPLIGHT: _Parameter(_DEVICE_SCOPE, 0x1D, 2, 2),
}

# Field names shared with the TILE.48 panels keep the same value.
ON_BRIGHTNESS = "on_brightness"
ECO_MODE = "eco_mode"
ECO_DELAY = "eco_delay"
LANGUAGE = "language"
BROADCAST_TEMPERATURE = "broadcast_temperature"
BROADCAST_SUBNET = "broadcast_subnet"
BROADCAST_DEVICE = "broadcast_device"
BROADCAST_COMPENSATION = "temperature_compensation"
DISPLAY_HUMIDITY = "display_humidity"
DISPLAY_TEMPERATURE = "display_temperature"
TEMPERATURE_ACCURACY = "temperature_accuracy"
BROADCAST_VOLTAGE = "broadcast_voltage"
SCREENSAVER_PASSWORD = "screensaver_password"
UNIVERSAL_PASSWORD = "universal_password"
PASSWORD_CODE = "password_code"

# Pages in the order of their bit in the page mask (parameter 0x14).
PAGE_NAMES = (
    "scene",
    "lighting",
    "shading",
    "music",
    "hvac",
    "floor_heating",
    "fresh_air",
)
# Function shortcut codes: 0 disabled, otherwise the page's bit + 1.
FUNCTION_NAMES = {
    0: "disabled",
    **{bit + 1: name for bit, name in enumerate(PAGE_NAMES)},
}
FUNCTION_COUNT = 4
SCENE_SHORTCUT_COUNT = 3


def page_field(page):
    return f"page_{page}"


def function_shortcut_field(number):
    return f"function_shortcut_{number}"


def scene_shortcut_field(number):
    return f"scene_shortcut_{number}"
HUMIDITY_COMPENSATION = "humidity_compensation"
PROXIMITY_SENSING = "proximity_sensing"
PROXIMITY_SENSITIVITY = "proximity_sensitivity"
TEMPERATURE_UNIT = "temperature_unit"
CLOCK_FORMAT = "clock_format"
DATE_FORMAT = "date_format"
SCREEN_DELAY = "screen_delay"
UI_STYLE_MODE = "ui_style_mode"
SLEEP_MODE_ENABLED = "sleep_mode_enabled"
SLEEPLIGHT_ENABLED = "sleeplight_enabled"
SLEEPLIGHT_LEVEL = "sleeplight_level"

FLAG, PERCENT, BYTE, ECO_KIND, OFFSET, BIT, DIGITS, WORD = (
    "flag",
    "percent",
    "byte",
    "eco",
    "offset",
    "bit",
    "digits",
    "word",
)

# field -> (parameter, byte index, kind)
FIELDS = {
    ON_BRIGHTNESS: (BRIGHTNESS, 0, PERCENT),
    ECO_MODE: (ECO, 1, ECO_KIND),
    ECO_DELAY: (ECO, 1, ECO_KIND),
    LANGUAGE: (LANGUAGE_BLOCK, 0, BYTE),
    BROADCAST_TEMPERATURE: (BROADCAST, 0, FLAG),
    BROADCAST_SUBNET: (BROADCAST, 1, BYTE),
    BROADCAST_DEVICE: (BROADCAST, 2, BYTE),
    BROADCAST_COMPENSATION: (BROADCAST, 3, OFFSET),
    DISPLAY_HUMIDITY: (ENVIRONMENT, 1, BIT),
    DISPLAY_TEMPERATURE: (ENVIRONMENT, 1, BIT),
    TEMPERATURE_ACCURACY: (ACCURACY, 0, BYTE),
    BROADCAST_VOLTAGE: (DISPLAY, 2, FLAG),
    SCREENSAVER_PASSWORD: (SCREENSAVER, 0, FLAG),
    UNIVERSAL_PASSWORD: (SCREENSAVER, 1, FLAG),
    PASSWORD_CODE: (SCREENSAVER, 2, DIGITS),
    HUMIDITY_COMPENSATION: (HUMIDITY, 0, OFFSET),
    PROXIMITY_SENSING: (PROXIMITY, 0, FLAG),
    PROXIMITY_SENSITIVITY: (PROXIMITY_LEVEL, 0, PERCENT),
    TEMPERATURE_UNIT: (GLOBAL_TEMPERATURE_TYPE, 0, BYTE),
    CLOCK_FORMAT: (TIME_DATE_DISPLAY_MODE, 0, BYTE),
    DATE_FORMAT: (TIME_DATE_DISPLAY_MODE, 1, BYTE),
    SCREEN_DELAY: (SCREEN_TIME, 0, WORD),
    UI_STYLE_MODE: (UI_STYLE, 0, BYTE),
    SLEEP_MODE_ENABLED: (SLEEP_MODE, 0, FLAG),
    SLEEPLIGHT_ENABLED: (SLEEPLIGHT, 0, FLAG),
    SLEEPLIGHT_LEVEL: (SLEEPLIGHT, 1, BYTE),
}

BIT_MASKS = {DISPLAY_HUMIDITY: 0x01, DISPLAY_TEMPERATURE: 0x02}
ECO_DISABLED = 0
ECO_DELAY_RANGE = (10, 99)
# Display languages in the order of the Setup Tool's dropdown; the position is
# the code (Russian == 4 was read from the panel, 3..11 were written in turn).
LANGUAGES = {
    0: "Simplified Chinese",
    1: "Traditional Chinese",
    2: "Lower case English",
    3: "Capital English",
    4: "Russian",
    5: "French",
    6: "Italian",
    7: "Serbian",
    8: "Spanish",
    9: "Czech",
    10: "Ukrainian",
    11: "Turkish",
}
LANGUAGE_RANGE = (0, len(LANGUAGES) - 1)
TEMPERATURE_COMPENSATION_RANGE = (-8, 8)
HUMIDITY_COMPENSATION_RANGE = (-10, 10)
COMPENSATION_OFFSET = 10
PASSWORD_LENGTH = 4

OFFSET_RANGES = {
    BROADCAST_COMPENSATION: TEMPERATURE_COMPENSATION_RANGE,
    HUMIDITY_COMPENSATION: HUMIDITY_COMPENSATION_RANGE,
}
# Maximum value a BYTE field may take.
BYTE_LIMITS = {
    LANGUAGE: LANGUAGE_RANGE[1],
    BROADCAST_SUBNET: 254,
    BROADCAST_DEVICE: 254,
    TEMPERATURE_ACCURACY: 1,  # 0 == 0.5 degree, 1 == 1 degree
    TEMPERATURE_UNIT: 1,  # 0 == Celsius, 1 == Fahrenheit
    CLOCK_FORMAT: 1,
    DATE_FORMAT: 24,
    UI_STYLE_MODE: 1,  # clamped to 0/1 by the Setup Tool for this panel family
    SLEEPLIGHT_LEVEL: 20,
}
for _bit, _page in enumerate(PAGE_NAMES):
    FIELDS[page_field(_page)] = (PAGES, 0, BIT)
    BIT_MASKS[page_field(_page)] = 1 << _bit
for _number in range(1, SCENE_SHORTCUT_COUNT + 1):
    FIELDS[scene_shortcut_field(_number)] = (SCENE_SHORTCUTS, 0, BIT)
    BIT_MASKS[scene_shortcut_field(_number)] = 1 << (_number - 1)
for _number in range(1, FUNCTION_COUNT + 1):
    FIELDS[function_shortcut_field(_number)] = (FUNCTIONS, _number, BYTE)
    BYTE_LIMITS[function_shortcut_field(_number)] = max(FUNCTION_NAMES)

# The Setup Tool writes 2 where the panel reports 3.
DISPLAY_FIXED_BITS = 0x01
# ...and 0x0F where the panel reports 0xF3 as the first function byte.
FUNCTIONS_FIRST_BYTE = 0x0F


class GraniteSettings(SettingsDevice):
    """Reads and writes the configuration parameters of one Granite panel."""

    def __init__(self, buspro, device_address):
        super().__init__(buspro, device_address)
        self._values = {}
        self._humidity = None
        self._voltage = None
        self._eco_delay = ECO_DELAY_RANGE[0]  # last delay seen, used to re-enable eco
        self._write_lock = asyncio.Lock()
        self._write_ack = {}
        self._closed = False
        self._by_parameter = {
            (parameter.scope, parameter.id): name
            for name, parameter in PARAMETERS.items()
        }
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._refresh_task = asyncio.ensure_future(self._refresh_loop())
        self._sensor_task = asyncio.ensure_future(self._sensor_loop())

    def _parameter_of(self, payload):
        """The parameter name and its data of a response payload."""
        if len(payload) < 4:
            return None, None
        name = self._by_parameter.get((tuple(payload[:3]), payload[3]))
        if name is None:
            return None, None
        return name, payload[4:]

    def _telegram_received_cb(self, telegram):
        if tuple(telegram.source_address or ()) != tuple(self._device_address):
            return
        payload = list(telegram.payload or ())
        code = telegram.operate_code

        if code == OperateCode.ReadGraniteParameterResponse:
            name, data = self._parameter_of(payload)
            if name is None or len(data) < PARAMETERS[name].length:
                return
            self._values[name] = data[: PARAMETERS[name].length]
            self._remember_eco_delay()
            self._on_confirmed_update()
        elif code == OperateCode.BroadcastLuminanceResponse:
            # 0xE441 also carries other sensors' lux; only these two ids with
            # a zero sub-type are the panel's own readings.
            if len(payload) >= 3 and payload[:2] == [_HUMIDITY_ID, 0]:
                self._humidity = None if payload[2] == 0xFF else payload[2]
                self._on_confirmed_update()
            elif len(payload) >= 4 and payload[:2] == [_VOLTAGE_ID, 0]:
                self._voltage = ((payload[2] << 8) | payload[3]) / 10
                self._on_confirmed_update()
        elif code == OperateCode.WriteGraniteParameterResponse:
            name, _data = self._parameter_of(payload)
            if name is not None:
                self._resolve_ack(self._write_ack, name, True)

    def _remember_eco_delay(self):
        data = self._values.get(ECO)
        if data:
            delay = (data[0] << 8) | data[1]
            if ECO_DELAY_RANGE[0] <= delay <= ECO_DELAY_RANGE[1]:
                self._eco_delay = delay

    async def read(self, name=None):
        """Read one parameter, or every parameter when none is given."""
        names = [name] if name is not None else list(PARAMETERS)

        def _request(parameter_name):
            parameter = PARAMETERS[parameter_name]
            return OperateCode.ReadGraniteParameter, [*parameter.scope, parameter.id]

        await self._read_spaced(names, _request, _READ_SPACING_SECONDS)

    @property
    def humidity(self):
        """Measured humidity in percent; None until read."""
        return self._humidity

    @property
    def voltage(self):
        """Supply voltage in volts; None until read."""
        return self._voltage

    async def read_sensors(self):
        """Ask for the humidity and the voltage."""
        for index, sensor_id in enumerate((_HUMIDITY_ID, _VOLTAGE_ID)):
            if index:
                await asyncio.sleep(_READ_SPACING_SECONDS)
            await self._send(OperateCode.ReadGraniteSensor, [sensor_id, 0])

    async def _sensor_loop(self):
        try:
            await asyncio.sleep(startup_read_delay(self._device_address, base=30))
            while not self._closed:
                await self.read_sensors()
                await asyncio.sleep(_SENSOR_SECONDS)
        except asyncio.CancelledError:
            pass

    async def _refresh_loop(self):
        try:
            await asyncio.sleep(startup_read_delay(self._device_address, base=25))
            while not self._closed:
                await self.read()
                await asyncio.sleep(
                    _REFRESH_SECONDS
                    if len(self._values) == len(PARAMETERS)
                    else _RETRY_SECONDS
                )
        except asyncio.CancelledError:
            pass

    def has_field(self, field):
        return field in FIELDS

    def loaded(self, field):
        return FIELDS[field][0] in self._values

    def value(self, field):
        name, index, kind = FIELDS[field]
        data = self._values.get(name)
        if data is None:
            return None
        if kind == ECO_KIND:
            # The panel reports the delay as a 16-bit big-endian value
            # (b0 high byte, b1 low byte); today it never exceeds 99, but
            # decode both bytes so a larger value would not be misread.
            raw = (data[0] << 8) | data[1]
            if field == ECO_MODE:
                return raw != ECO_DISABLED
            # Unknown while eco mode is off; setting it turns eco mode on.
            return raw if raw != ECO_DISABLED else None
        if kind == WORD:
            return (data[0] << 8) | data[1]
        raw = data[index]
        if kind == OFFSET:
            return raw - COMPENSATION_OFFSET
        if kind == FLAG:
            return raw != 0
        if kind == BIT:
            return bool(raw & BIT_MASKS[field])
        if kind == DIGITS:
            return "".join(str(digit) for digit in data[index : index + PASSWORD_LENGTH])
        return raw

    def build_write_payload(self, field, value):
        """Return the write payload of ``field``'s parameter with it set."""
        name, index, kind = FIELDS[field]
        if name not in self._values:
            raise RuntimeError("Panel settings have not been read yet")
        data = list(self._values[name])
        if kind == FLAG:
            data[index] = 1 if value else 0
        elif kind == BIT:
            mask = BIT_MASKS[field]
            data[index] = (data[index] | mask) if value else (data[index] & ~mask)
        elif kind == ECO_KIND:
            if field == ECO_MODE:
                delay = self._eco_delay if value else ECO_DISABLED
            else:
                delay = int(round(value))
            low, high = ECO_DELAY_RANGE
            if (field == ECO_DELAY or delay != ECO_DISABLED) and not (
                low <= delay <= high
            ):
                raise ValueError(f"{delay} is out of range {low}..{high}")
            data[0] = delay >> 8
            data[1] = delay & 0xFF
        elif kind == WORD:
            value = int(round(value))
            if not 0 <= value <= 0xFFFF:
                raise ValueError(f"{value} is out of range 0..65535")
            data[0] = value >> 8
            data[1] = value & 0xFF
        elif kind == DIGITS:
            code = str(value)
            if len(code) != PASSWORD_LENGTH or not code.isascii() or not code.isdigit():
                raise ValueError(f"The password is {PASSWORD_LENGTH} digits")
            data[index : index + PASSWORD_LENGTH] = [int(digit) for digit in code]
        elif kind == OFFSET:
            value = int(round(value))
            low, high = OFFSET_RANGES[field]
            if not low <= value <= high:
                raise ValueError(f"{value} is out of range {low}..{high}")
            data[index] = value + COMPENSATION_OFFSET
        else:
            value = int(round(value))
            maximum = 100 if kind == PERCENT else BYTE_LIMITS.get(field, 0xFF)
            if not 0 <= value <= maximum:
                raise ValueError(f"{value} is out of range 0..{maximum}")
            data[index] = value
        if name == DISPLAY:
            data[0] &= ~DISPLAY_FIXED_BITS
        elif name == FUNCTIONS:
            data[0] = FUNCTIONS_FIRST_BYTE
        return data[: PARAMETERS[name].write_length]

    async def write(self, field, value):
        """Write one setting; returns True once the panel acknowledged it."""
        name, _index, _kind = FIELDS[field]
        parameter = PARAMETERS[name]
        async with self._write_lock:
            payload = self.build_write_payload(field, value)
            try:
                await self._write_with_ack(
                    self._write_ack,
                    name,
                    lambda: self._send(
                        OperateCode.WriteGraniteParameter,
                        [*parameter.scope, parameter.id, *payload],
                    ),
                    _WRITE_TIMEOUT_SECONDS,
                )
            except asyncio.TimeoutError:
                _LOGGER.warning(
                    "No reply from %s to %s settings write",
                    self._device_address,
                    name,
                )
                return False
            # Reflect the change right away; the re-read triggered by the
            # acknowledgement confirms it.
            stored = self._values[name]
            stored[: len(payload)] = payload
            self._remember_eco_delay()
            self._on_optimistic_update()
            return True

    def close(self):
        self._close_settings(self._refresh_task, self._sensor_task)
