"""Tests for the RelayDecoder used by the diagnostics capture system."""

import unittest

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

from custom_components.buspro.pybuspro.diagnostics.decoders.relay import RelayDecoder  # noqa: E402
from custom_components.buspro.pybuspro.helpers.enums import OperateCode  # noqa: E402


class RelayDecoderTests(unittest.TestCase):
    def setUp(self):
        self.decoder = RelayDecoder()

    def test_single_channel_control_response_success(self):
        # 0x0032: payload[1] == 0xF8 ("success") per /tmp/hdl_opcodes.txt
        # lines 35-38.
        decoded = self.decoder.decode_payload(
            OperateCode.SingleChannelControlResponse, [1, 0xF8, 100]
        )
        self.assertTrue(decoded["success"])
        self.assertEqual(decoded["channel"], 1)
        self.assertEqual(decoded["brightness"], 100)

    def test_single_channel_control_response_failure(self):
        # Regression: payload[1] == 0xF5 ("fail") is also a truthy int and
        # must not be reported as success.
        decoded = self.decoder.decode_payload(
            OperateCode.SingleChannelControlResponse, [1, 0xF5, 0]
        )
        self.assertFalse(decoded["success"])

    def test_single_channel_control_response_short_payload(self):
        decoded = self.decoder.decode_payload(
            OperateCode.SingleChannelControlResponse, [1]
        )
        self.assertFalse(decoded["success"])
        self.assertIsNone(decoded["brightness"])


if __name__ == "__main__":
    unittest.main()
