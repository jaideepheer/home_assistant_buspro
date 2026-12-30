"""Tests for the ClimateDecoder used by the diagnostics capture system."""

import struct
import unittest

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.diagnostics.decoders.climate import ClimateDecoder  # noqa: E402
from custom_components.buspro.pybuspro.helpers.enums import OperateCode  # noqa: E402


class ClimateDecoderTests(unittest.TestCase):
    def setUp(self):
        self.decoder = ClimateDecoder()

    def test_read_floor_heating_status_response_includes_current_temperature(self):
        # [temp_type, current_temp(sign-magnitude), status, mode, normal,
        # day, night, away] - matches FloorHeating's own device-side decode.
        payload = [0, 128 + 5, 1, 1, 20, 23, 18, 16]
        self.assertTrue(
            self.decoder.can_decode(OperateCode.ReadFloorHeatingStatusResponse, payload)
        )
        decoded = self.decoder.decode_payload(OperateCode.ReadFloorHeatingStatusResponse, payload)
        self.assertEqual(decoded["current_temperature"], -5)
        self.assertTrue(decoded["status"])
        self.assertEqual(decoded["mode"], 1)
        self.assertEqual(decoded["normal_temperature"], 20)
        self.assertEqual(decoded["away_temperature"], 16)

    def test_read_floor_heating_module_status_response_decodes(self):
        # [channel, work, temp_type, mode, normal, day, night, away, ?,
        # current_temp(sign-magnitude), valve] - matches FloorHeating's own
        # device-side decode of this opcode.
        payload = [2, 0x01, 0, 1, 20, 23, 18, 16, 0, 128 + 5, 1]
        self.assertTrue(
            self.decoder.can_decode(OperateCode.ReadFloorHeatingModuleStatusResponse, payload)
        )
        decoded = self.decoder.decode_payload(OperateCode.ReadFloorHeatingModuleStatusResponse, payload)
        self.assertEqual(decoded["channel"], 2)
        self.assertTrue(decoded["status"])
        self.assertEqual(decoded["current_temperature"], -5)
        self.assertEqual(decoded["valve"], 1)

    def test_control_floor_heating_module_status_response_decodes_same_layout(self):
        payload = [2, 0x01, 0, 1, 20, 23, 18, 16, 0, 23, 1]
        decoded = self.decoder.decode_payload(OperateCode.ControlFloorHeatingModuleStatusResponse, payload)
        self.assertEqual(decoded["current_temperature"], 23)
        self.assertEqual(decoded["valve"], 1)

    def test_read_panel_ac_response_command4_is_temperature_setpoint(self):
        decoded = self.decoder.decode_payload(OperateCode.ReadPanelACResponse, [4, 23])
        self.assertEqual(decoded["command"], "temperature")
        self.assertEqual(decoded["value"], 23)

    def test_control_panel_ac_response_shares_command_layout(self):
        decoded = self.decoder.decode_payload(OperateCode.ControlPanelACResponse, [3, 1])
        self.assertEqual(decoded["command"], "status")
        self.assertEqual(decoded["value"], 1)

    def test_broadcast_temperature_response_short_form(self):
        decoded = self.decoder.decode_payload(OperateCode.BroadcastTemperatureResponse, [0, 128 + 5])
        self.assertEqual(decoded["temperature"], -5)

    def test_broadcast_temperature_response_long_form(self):
        float_bytes = list(struct.pack("<f", 13.5))
        payload = [0, 14] + float_bytes
        decoded = self.decoder.decode_payload(OperateCode.BroadcastTemperatureResponse, payload)
        self.assertAlmostEqual(decoded["temperature"], 13.5, places=3)


if __name__ == "__main__":
    unittest.main()
