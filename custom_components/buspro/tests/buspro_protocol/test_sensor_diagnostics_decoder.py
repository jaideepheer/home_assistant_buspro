"""Tests for the SensorDecoder used by the diagnostics capture system."""

import unittest

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.diagnostics.decoders.sensor import SensorDecoder  # noqa: E402
from custom_components.buspro.pybuspro.helpers.enums import OperateCode  # noqa: E402


class SensorDecoderTests(unittest.TestCase):
    def setUp(self):
        self.decoder = SensorDecoder()

    def test_broadcast_luminance_never_reports_lux(self):
        # 0xE441 is confirmed (see Sensor._handle_telegram) to duplicate
        # BroadcastTemperatureResponse data, never real lux - the decoder
        # must not fabricate a brightness_lux field for it.
        self.assertTrue(
            self.decoder.can_decode(OperateCode.BroadcastLuminanceResponse, [0, 1, 0, 51, 0, 0])
        )
        decoded = self.decoder.decode_payload(
            OperateCode.BroadcastLuminanceResponse, [0, 1, 0, 51, 0, 0]
        )
        self.assertEqual(decoded, {"action": "broadcast_analog_value"})
        self.assertNotIn("brightness_lux", decoded)

    def test_universal_switch_control_response_decodes(self):
        self.assertTrue(
            self.decoder.can_decode(OperateCode.UniversalSwitchControlResponse, [201, 1])
        )
        decoded = self.decoder.decode_payload(
            OperateCode.UniversalSwitchControlResponse, [201, 1]
        )
        self.assertEqual(decoded["switch_number"], 201)
        self.assertEqual(decoded["status"], 1)

    def test_broadcast_status_of_universal_switch_decodes(self):
        self.assertTrue(
            self.decoder.can_decode(OperateCode.BroadcastStatusOfUniversalSwitch, [3, 0, 1, 0])
        )
        decoded = self.decoder.decode_payload(
            OperateCode.BroadcastStatusOfUniversalSwitch, [3, 0, 1, 0]
        )
        self.assertEqual(decoded["switch_count"], 3)
        self.assertEqual(decoded["switch_statuses"], [0, 1, 0])

    def test_broadcast_status_of_universal_switch_empty_payload(self):
        decoded = self.decoder.decode_payload(
            OperateCode.BroadcastStatusOfUniversalSwitch, []
        )
        self.assertEqual(decoded, {})

    def test_sensors_in_one_response_still_decodes(self):
        # Regression: adding the new branches must not disturb this one.
        payload = [0xF8, 41, 0x00, 0x7B, 46, 0, 0, 1, 0, 1]
        decoded = self.decoder.decode_payload(
            OperateCode.ReadSensorsInOneStatusResponse, payload
        )
        self.assertEqual(decoded["temperature"], 21)
        self.assertEqual(decoded["humidity"], 46)

    def test_read_sensor_status_response_applies_temperature_offset(self):
        # Regression: this decoder used to report the raw byte (e.g. 33)
        # instead of the actual -20C-60C value (13), unlike the real
        # Sensor._handle_telegram path - diverging decode logic for the
        # same opcode. [success, temp, lux_hi, lux_lo, pir, sonic, dry1, dry2]
        payload = [0xF8, 33, 0x00, 0x10, 0, 0, 1, 0]
        decoded = self.decoder.decode_payload(
            OperateCode.ReadSensorStatusResponse, payload
        )
        self.assertEqual(decoded["temperature"], 13)

    def test_broadcast_sensor_status_response_applies_temperature_offset(self):
        # Same fix as ReadSensorStatusResponse above, for the no-success-byte
        # broadcast frame layout. [temp, lux_hi, lux_lo, pir, sonic, dry1, dry2]
        payload = [33, 0x00, 0x10, 0, 0, 1, 0]
        decoded = self.decoder.decode_payload(
            OperateCode.BroadcastSensorStatusResponse, payload
        )
        self.assertEqual(decoded["temperature"], 13)

    def test_broadcast_temperature_response_not_claimed(self):
        # Owned by ClimateDecoder (registered before SensorDecoder in
        # module.py), so SensorDecoder must not shadow it.
        self.assertFalse(
            self.decoder.can_decode(OperateCode.BroadcastTemperatureResponse, [0, 21])
        )


if __name__ == "__main__":
    unittest.main()
