"""Tests for the SensorDecoder used by the diagnostics capture system."""

import unittest

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.diagnostics.decoders.sensor import SensorDecoder  # noqa: E402
from custom_components.buspro.pybuspro.helpers.enums import OperateCode  # noqa: E402


class SensorDecoderTests(unittest.TestCase):
    def setUp(self):
        self.decoder = SensorDecoder()

    def test_broadcast_luminance_sub_type_1_decodes_lux(self):
        # payload = [?, sub_type, HIGH, LOW, ?, ?]; same shape Sensor
        # ._handle_telegram already decodes for the lux broadcast.
        payload = [0, 1, 0, 51, 0, 0]
        self.assertTrue(
            self.decoder.can_decode(OperateCode.BroadcastLuminanceResponse, payload)
        )
        decoded = self.decoder.decode_payload(
            OperateCode.BroadcastLuminanceResponse, payload
        )
        self.assertEqual(decoded["brightness_lux"], 51)
        self.assertEqual(decoded["sub_type"], 1)

    def test_broadcast_luminance_other_sub_type_has_no_lux(self):
        payload = [0, 2, 0, 51, 0, 0]
        decoded = self.decoder.decode_payload(
            OperateCode.BroadcastLuminanceResponse, payload
        )
        self.assertIsNone(decoded["brightness_lux"])

    def test_broadcast_luminance_short_payload_decodes_to_empty(self):
        decoded = self.decoder.decode_payload(
            OperateCode.BroadcastLuminanceResponse, [0, 1]
        )
        self.assertEqual(decoded, {})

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

    def test_broadcast_temperature_response_not_claimed(self):
        # Owned by ClimateDecoder (registered before SensorDecoder in
        # module.py), so SensorDecoder must not shadow it.
        self.assertFalse(
            self.decoder.can_decode(OperateCode.BroadcastTemperatureResponse, [0, 21])
        )


if __name__ == "__main__":
    unittest.main()
