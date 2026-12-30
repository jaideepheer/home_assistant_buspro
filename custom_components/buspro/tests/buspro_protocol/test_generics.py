import unittest

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.helpers.enums import DeviceType, OperateCode
from custom_components.buspro.pybuspro.helpers.generics import Generics


class GenericsTests(unittest.TestCase):
    def setUp(self):
        self.g = Generics()

    def test_calculate_minutes_seconds(self):
        self.assertEqual(self.g.calculate_minutes_seconds(125), (2, 5))

    def test_integer_hex_roundtrip(self):
        ints = [1, 2, 255]
        as_hex = self.g.integer_list_to_hex(ints)
        self.assertEqual(self.g.hex_to_integer_list(as_hex), ints)

    def test_get_enum_value_known(self):
        self.assertEqual(self.g.get_enum_value(DeviceType, DeviceType.PyBusPro.value), DeviceType.PyBusPro)
        self.assertEqual(
            self.g.get_enum_value(OperateCode, OperateCode.ReadStatusOfChannels.value),
            OperateCode.ReadStatusOfChannels,
        )

    def test_get_enum_value_unknown(self):
        self.assertIsNone(self.g.get_enum_value(DeviceType, b"\x12\x34"))
        self.assertIsNone(self.g.get_enum_value(OperateCode, b"\x12\x34"))

    def test_decode_sign_magnitude_byte_positive(self):
        self.assertEqual(self.g.decode_sign_magnitude_byte(22), 22)
        self.assertEqual(self.g.decode_sign_magnitude_byte(0), 0)

    def test_decode_sign_magnitude_byte_negative(self):
        # high bit set, low 7 bits = 5 -> -5
        self.assertEqual(self.g.decode_sign_magnitude_byte(0x80 | 5), -5)

    def test_decode_8in1_temperature(self):
        # raw = actual_celsius + 20 (HDL "8in1"/"12in1"/"Sensors in One" spec)
        self.assertEqual(self.g.decode_8in1_temperature(49), 29)
        self.assertEqual(self.g.decode_8in1_temperature(20), 0)
        self.assertEqual(self.g.decode_8in1_temperature(15), -5)

    def test_decode_broadcast_temperature_short_form(self):
        self.assertEqual(self.g.decode_broadcast_temperature([0, 22]), 22)
        # sign bit set, magnitude 5 -> -5
        self.assertEqual(self.g.decode_broadcast_temperature([0, 0x85]), -5)

    def test_decode_broadcast_temperature_long_form(self):
        # 23.0 as little-endian float32 is [0, 0, 184, 65]; payload[1]
        # (23) is a redundant rounded duplicate the real decoder ignores.
        self.assertEqual(
            self.g.decode_broadcast_temperature([1, 23, 0, 0, 184, 65]), 23.0
        )

    def test_decode_broadcast_temperature_too_short(self):
        self.assertIsNone(self.g.decode_broadcast_temperature([0]))
        self.assertIsNone(self.g.decode_broadcast_temperature([]))


if __name__ == "__main__":
    unittest.main()
