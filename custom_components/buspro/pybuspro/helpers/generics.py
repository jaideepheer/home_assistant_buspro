import struct

from .enums import DeviceType, OperateCode

# OperateCode.BroadcastTemperatureResponse (0xE3E5) payload length at or
# above which the broadcast carries the long (float) form rather than the
# short (single sign-magnitude byte) form - confirmed against HDL Buspro
# Setup Tool's own live telegram decoder (frmTool.cs, case "E3E5": branches
# on ``Tmp.Length > 30``, where Tmp[25] is payload[0], so this is payload
# length > 5, i.e. >= 6: [channel, redundant rounded byte, float0..float3]).
_BROADCAST_TEMPERATURE_LONG_FORM_MIN_LEN = 6

# Offset of the float within the long form above (frmTool.cs copies
# Tmp[27:31] into the float buffer, i.e. payload[2:6] - one byte later than
# the official opcode PDF's documented 5-byte payload ([channel, float0..3]
# at payload[1:5]); payload[1] itself is a redundant integer-rounded
# duplicate of the float, not used by the Setup Tool's own decoder.
_BROADCAST_TEMPERATURE_FLOAT_OFFSET = 2

# little-endian float32 - matches BitConverter.ToSingle on the Setup Tool's
# own x86/x64 host, which does not byte-swap.
_FLOAT32_STRUCT_FORMAT = "<f"
_FLOAT32_BYTE_LEN = struct.calcsize(_FLOAT32_STRUCT_FORMAT)

# OperateCode.BroadcastTemperatureResponse short form is [channel,
# sign-magnitude temperature byte] - the minimum payload that can carry it.
_BROADCAST_TEMPERATURE_SHORT_FORM_MIN_LEN = 2

# The 8in1/12in1/sensors-in-one wire protocol encodes temperature as
# raw = actual_celsius + 20 (so 0 can represent -20C), the same fixed
# protocol constant on every opcode that carries this frame layout -
# not a per-installation calibration value (HDL operation-codes spec,
# "8in1"/"12in1"/"Sensors in One" sections: "Temperature (0-80 : -20
# C-60 C)"), see feedback-no-hardcoded-calibration.
_RAW_TEMPERATURE_ZERO_OFFSET = 20


class Generics:

    @staticmethod
    def calculate_minutes_seconds(seconds):
        return divmod(seconds, 60)  # (minutes, seconds)

    @staticmethod
    def integer_list_to_hex(list_):
        hex_ = bytearray(list_)
        return hex_

    @staticmethod
    def hex_to_integer_list(hex_value):
        list_of_integer = []
        for string in hex_value:
            list_of_integer.append(string)
        return list_of_integer

    @staticmethod
    def enum_has_value(enum, value):
        return value in enum._value2member_map_

    @staticmethod
    def get_enum_value(enum, value):
        # O(1) reverse lookup on the enum's built-in value map; returns None
        # for unknown values instead of scanning every member per datagram.
        try:
            return enum(value)
        except ValueError:
            return None

    @staticmethod
    def decode_sign_magnitude_byte(raw: int) -> int:
        """Decode HDL's sign-magnitude temperature byte: high bit 0 is
        positive, 1 is negative, the remaining 7 bits are the magnitude
        (operation-codes spec, "Read temperature"/"Floor heating" sections)."""
        magnitude = raw & 0x7F
        return -magnitude if (raw >> 7) else magnitude

    @staticmethod
    def decode_big_endian_u16(high: int, low: int) -> int:
        """Combine two bytes into one big-endian unsigned 16-bit value -
        HDL's standard encoding for any value too wide for a single byte
        (brightness/lux, voltage, delays, ...). Was duplicated inline as
        ``(high << 8) | low`` across several decode sites; call this
        instead of re-deriving it."""
        return (high << 8) | low

    @staticmethod
    def decode_8in1_temperature(raw: int) -> int:
        """Shared decode for every 8in1/12in1/sensors-in-one frame's
        temperature byte - one place for the ``- 20`` offset instead of
        repeating it (or a bare magic ``20``) at each opcode's handler, in
        either the live device status path or the diagnostics decoder."""
        return raw - _RAW_TEMPERATURE_ZERO_OFFSET

    @staticmethod
    def decode_broadcast_temperature(payload):
        """Decode an OperateCode.BroadcastTemperatureResponse (0xE3E5)
        payload - shared by Climate and FloorHeating (both receive this
        same opcode for their own ambient sensor) so the quirk below is
        handled in one place instead of twice.

        Confirmed against HDL Buspro Setup Tool's own live telegram
        decoder (frmTool.cs, case "E3E5") to have two forms, picked by
        payload length - the device sends whichever its firmware supports:

        - Long form (>= _BROADCAST_TEMPERATURE_LONG_FORM_MIN_LEN bytes):
          ``[channel, <redundant rounded byte>, float0, float1, float2,
          float3]``. The float at _BROADCAST_TEMPERATURE_FLOAT_OFFSET is
          decoded as little-endian float32 (``BitConverter.ToSingle`` on
          the Setup Tool's own x86/x64 host); the byte at payload[1] is
          not used by the Setup Tool's decoder either - it is a redundant
          integer-rounded duplicate (round(float) == payload[1] in two
          independently captured frames in this fork's test suite).
        - Short form (>= 2 bytes): payload[1] is a sign-magnitude byte
          (same encoding as decode_sign_magnitude_byte, and the Setup
          Tool's own fallback for this same case: ``byte - 128`` when the
          high bit is set).

        Returns a float, an int, or None if the payload is too short to
        contain either form.
        """
        if len(payload) >= _BROADCAST_TEMPERATURE_LONG_FORM_MIN_LEN:
            offset = _BROADCAST_TEMPERATURE_FLOAT_OFFSET
            float_bytes = payload[offset:offset + _FLOAT32_BYTE_LEN]
            try:
                return struct.unpack(_FLOAT32_STRUCT_FORMAT, bytes(float_bytes))[0]
            except struct.error:
                return None
        if len(payload) >= _BROADCAST_TEMPERATURE_SHORT_FORM_MIN_LEN:
            return Generics.decode_sign_magnitude_byte(payload[1])
        return None
