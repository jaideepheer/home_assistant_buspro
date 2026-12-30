"""Tests for the LogicControllerDecoder used by the diagnostics capture
system."""

import unittest

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.diagnostics.decoders.logic_controller import (  # noqa: E402
    LogicControllerDecoder,
)
from custom_components.buspro.pybuspro.helpers.enums import OperateCode  # noqa: E402


class LogicControllerDecoderTests(unittest.TestCase):
    def setUp(self):
        self.decoder = LogicControllerDecoder()

    def test_can_decode_equipment_enable_codes(self):
        for code in (
            OperateCode.ReadLogicEquipmentEnable,
            OperateCode.ReadLogicEquipmentEnableResponse,
            OperateCode.WriteLogicEquipmentEnable,
            OperateCode.WriteLogicEquipmentEnableResponse,
        ):
            self.assertTrue(self.decoder.can_decode(code, []))

    def test_can_decode_group_remark_codes(self):
        for code in (
            OperateCode.ReadLogicGroupRemark,
            OperateCode.ReadLogicGroupRemarkResponse,
            OperateCode.WriteLogicGroupRemark,
            OperateCode.WriteLogicGroupRemarkResponse,
        ):
            self.assertTrue(self.decoder.can_decode(code, []))

    def test_cannot_decode_unrelated_code(self):
        self.assertFalse(
            self.decoder.can_decode(OperateCode.ReadStatusOfChannels, [])
        )

    def test_decode_equipment_enable_response_enabled(self):
        decoded = self.decoder.decode_payload(
            OperateCode.ReadLogicEquipmentEnableResponse, [1]
        )
        self.assertEqual(decoded["action"], "equipment_enable")
        self.assertTrue(decoded["enabled"])

    def test_decode_equipment_enable_response_disabled(self):
        decoded = self.decoder.decode_payload(
            OperateCode.ReadLogicEquipmentEnableResponse, [0]
        )
        self.assertFalse(decoded["enabled"])

    def test_decode_group_remark_response(self):
        payload = [0, 5] + list(b"Lighting") + [0] * 12
        decoded = self.decoder.decode_payload(
            OperateCode.ReadLogicGroupRemarkResponse, payload
        )
        self.assertEqual(decoded["action"], "logic_group_remark")
        self.assertEqual(decoded["group"], 5)
        self.assertEqual(decoded["remark"], "Lighting")


if __name__ == "__main__":
    unittest.main()
