"""Shared freshness bookkeeping for one gateway.

Two tiers, deliberately not conflated:

- ``last_activity`` is coarse and address-only, stamped for every telegram
  seen regardless of content or why it was sent - safe only for "is this
  address alive at all", never for "do we know a specific channel's value".
- ``confirmed_at`` is precise and per-channel (keyed by a device's own
  ``device_identifier``), stamped only when a device class has decoded a
  genuinely wire-confirmed value - a real status read/broadcast, or a
  write's device-echoed resulting state - never an optimistic assumption
  from our own write. Safe to use for "do we already know this value is
  current", e.g. to skip a redundant reconcile poll.
"""

from __future__ import annotations

import time


class BusState:
    """Last-seen bookkeeping, shared by every device on one Buspro gateway."""

    def __init__(self) -> None:
        self._activity: dict[tuple, float] = {}
        self._confirmed: dict[str, float] = {}

    def mark_activity(self, address) -> None:
        """Record that any telegram from ``address`` was just seen."""
        self._activity[tuple(address)] = time.monotonic()

    def mark_confirmed(self, identifier: str) -> None:
        """Record that ``identifier``'s value was just independently confirmed."""
        self._confirmed[identifier] = time.monotonic()

    def last_activity(self, address) -> float | None:
        return self._activity.get(tuple(address))

    def confirmed_at(self, identifier: str) -> float | None:
        return self._confirmed.get(identifier)

    def is_confirmed_within(self, identifier: str, seconds: float) -> bool:
        """True if ``identifier`` was confirmed less than ``seconds`` ago."""
        stamp = self._confirmed.get(identifier)
        return stamp is not None and (time.monotonic() - stamp) < seconds
