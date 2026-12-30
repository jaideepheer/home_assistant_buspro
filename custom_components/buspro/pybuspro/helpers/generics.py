from .enums import DeviceType, OperateCode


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
