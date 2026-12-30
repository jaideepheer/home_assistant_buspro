"""gateway_schema's reconcile-interval validator (flow/helpers.py), and
schema.py's CHANNEL_SCHEMA per-channel poll-interval validator.

CONF_STATE_RECONCILE_INTERVAL used to accept any positive integer, so a
user could configure e.g. a 1-second interval - with many channels on a
real installation that floods the bus with status-read telegrams every
second. It must now reject anything below MIN_STATE_RECONCILE_INTERVAL_SECONDS
while still accepting the existing valid range.

The test suite has no real ``voluptuous`` available (see tests/bootstrap.py,
which stubs it permissively so unrelated tests can import schema-building
code). To genuinely exercise the new minimum, this test swaps in small but
real implementations of just ``vol.Schema``, ``vol.All`` and ``vol.Range``
for the duration of the test, then pulls the actual validator gateway_schema
built for CONF_STATE_RECONCILE_INTERVAL and calls it directly.
"""

import unittest

from tests.bootstrap import ensure_homeassistant_stubs

ensure_homeassistant_stubs()

import voluptuous as vol  # noqa: E402

from custom_components.buspro.const import (  # noqa: E402
    CONF_CHANNEL_POLL_INTERVAL,
    CONF_STATE_RECONCILE_INTERVAL,
    MIN_STATE_RECONCILE_INTERVAL_SECONDS,
)
from custom_components.buspro.flow.helpers import gateway_schema  # noqa: E402


class _Invalid(Exception):
    pass


def _real_schema(schema_dict, **_kwargs):
    # gateway_schema() only needs the raw {key: validator} mapping back.
    return schema_dict


def _real_all(*validators):
    def _validate(value):
        for validator in validators:
            value = validator(value)
        return value

    return _validate


def _real_range(min=None, max=None):  # noqa: A002 - matches voluptuous's own name
    def _validate(value):
        if min is not None and value < min:
            raise _Invalid(f"value must be at least {min}")
        if max is not None and value > max:
            raise _Invalid(f"value must be at most {max}")
        return value

    return _validate


def _real_coerce(type_):
    def _validate(value):
        return type_(value)

    return _validate


class ReconcileIntervalMinimumTest(unittest.TestCase):
    def _validator(self):
        original_schema, original_all, original_range = (
            vol.Schema,
            vol.All,
            vol.Range,
        )
        vol.Schema, vol.All, vol.Range = _real_schema, _real_all, _real_range
        try:
            schema_dict = gateway_schema(default_reconcile_interval=120)
        finally:
            vol.Schema, vol.All, vol.Range = (
                original_schema,
                original_all,
                original_range,
            )
        return schema_dict[CONF_STATE_RECONCILE_INTERVAL]

    def test_rejects_below_the_minimum(self):
        validator = self._validator()
        with self.assertRaises(_Invalid):
            validator(MIN_STATE_RECONCILE_INTERVAL_SECONDS - 1)

    def test_accepts_the_minimum_itself(self):
        validator = self._validator()
        self.assertEqual(
            validator(MIN_STATE_RECONCILE_INTERVAL_SECONDS),
            MIN_STATE_RECONCILE_INTERVAL_SECONDS,
        )

    def test_accepts_the_existing_default(self):
        validator = self._validator()
        self.assertEqual(validator(3600), 3600)

    def test_field_is_absent_when_no_default_is_supplied(self):
        """A brand-new entry (config flow) has no value to edit yet."""
        original_schema, original_all, original_range = (
            vol.Schema,
            vol.All,
            vol.Range,
        )
        vol.Schema, vol.All, vol.Range = _real_schema, _real_all, _real_range
        try:
            schema_dict = gateway_schema()
        finally:
            vol.Schema, vol.All, vol.Range = (
                original_schema,
                original_all,
                original_range,
            )
        self.assertNotIn(CONF_STATE_RECONCILE_INTERVAL, schema_dict)


class ChannelPollIntervalSchemaTest(unittest.TestCase):
    """schema.py's CHANNEL_SCHEMA (the device-centric YAML per-channel
    schema) must accept CONF_CHANNEL_POLL_INTERVAL - it was never added
    there when the poll_interval_override feature was first built (only
    ever tested through the live BusproPollIntervalNumber UI edit, which
    bypasses this schema entirely), and the first real device-centric YAML
    declaration of it (devices.nix setting it on a motion channel) failed
    the whole integration's setup live this session: 'poll_interval_seconds
    is an invalid option for buspro'."""

    def _validator(self):
        import importlib

        import custom_components.buspro.schema as schema_module

        original = (vol.Schema, vol.Optional, vol.All, vol.Range, vol.Coerce)
        vol.Schema = _real_schema
        vol.Optional = lambda key, default=None: key
        vol.All = _real_all
        vol.Range = _real_range
        vol.Coerce = _real_coerce
        try:
            importlib.reload(schema_module)
            channel_schema = schema_module.CHANNEL_SCHEMA
        finally:
            vol.Schema, vol.Optional, vol.All, vol.Range, vol.Coerce = original
            importlib.reload(schema_module)
        return channel_schema[CONF_CHANNEL_POLL_INTERVAL]

    def test_rejects_below_the_minimum(self):
        validator = self._validator()
        with self.assertRaises(_Invalid):
            validator(MIN_STATE_RECONCILE_INTERVAL_SECONDS - 1)

    def test_accepts_a_value_at_or_above_the_minimum(self):
        validator = self._validator()
        self.assertEqual(validator(3), 3.0)


if __name__ == "__main__":
    unittest.main()
