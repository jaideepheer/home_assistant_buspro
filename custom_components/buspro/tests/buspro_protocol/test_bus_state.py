"""Tests for BusState: the gateway-shared freshness registry."""

import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[2]))

from pybuspro.bus_state import BusState  # noqa: E402


class BusStateTest(unittest.TestCase):
    def test_unmarked_identifier_has_no_activity_or_confirmation(self):
        state = BusState()
        self.assertIsNone(state.last_activity((1, 2)))
        self.assertIsNone(state.confirmed_at("1.2-3"))
        self.assertFalse(state.is_confirmed_within("1.2-3", 60))

    def test_mark_activity_and_mark_confirmed_are_independent(self):
        state = BusState()
        state.mark_activity((1, 2))
        # Activity alone never implies a specific channel is confirmed.
        self.assertIsNotNone(state.last_activity((1, 2)))
        self.assertIsNone(state.confirmed_at("1.2-3"))

        state.mark_confirmed("1.2-3")
        self.assertIsNotNone(state.confirmed_at("1.2-3"))

    def test_address_is_normalized_to_a_tuple(self):
        """A list and a tuple for the same address are the same key."""
        state = BusState()
        state.mark_activity([1, 2])
        self.assertIsNotNone(state.last_activity((1, 2)))

    def test_is_confirmed_within_respects_the_window(self):
        state = BusState()
        with patch("pybuspro.bus_state.time.monotonic", return_value=100.0):
            state.mark_confirmed("1.2-3")
        with patch("pybuspro.bus_state.time.monotonic", return_value=130.0):
            self.assertTrue(state.is_confirmed_within("1.2-3", 60))
        with patch("pybuspro.bus_state.time.monotonic", return_value=161.0):
            self.assertFalse(state.is_confirmed_within("1.2-3", 60))

    def test_confirmed_at_uses_a_monotonic_clock(self):
        state = BusState()
        before = time.monotonic()
        state.mark_confirmed("1.2-3")
        after = time.monotonic()
        self.assertLessEqual(before, state.confirmed_at("1.2-3"))
        self.assertLessEqual(state.confirmed_at("1.2-3"), after)


if __name__ == "__main__":
    unittest.main()
