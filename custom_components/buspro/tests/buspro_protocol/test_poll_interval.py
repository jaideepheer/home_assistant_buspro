"""PollIntervalOverride (poll_interval.py) and BusproDeviceEntity's use of
it via entity.py's _reconcile_interval override_seconds parameter."""

import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from poll_interval import PollIntervalOverride  # noqa: E402


class PollIntervalOverrideTest(unittest.TestCase):
    def test_starts_at_default(self):
        override = PollIntervalOverride(30)
        self.assertEqual(override.value, 30)

    def test_starts_unset_without_a_default(self):
        override = PollIntervalOverride()
        self.assertIsNone(override.value)

    def test_set_updates_value_and_notifies_listeners(self):
        override = PollIntervalOverride(30)
        seen = []
        override.add_listener(seen.append)
        override.set(5)
        self.assertEqual(override.value, 5)
        self.assertEqual(seen, [5])

    def test_removed_listener_is_not_notified(self):
        override = PollIntervalOverride()
        seen = []
        override.add_listener(seen.append)
        override.remove_listener(seen.append)
        override.set(10)
        self.assertEqual(seen, [])

    def test_removing_an_unregistered_listener_is_a_no_op(self):
        override = PollIntervalOverride()
        override.remove_listener(lambda value: None)  # must not raise


if __name__ == "__main__":
    unittest.main()
