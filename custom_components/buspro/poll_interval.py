"""Live, per-entity override of the reconcile-poll interval.

YAML (``CONF_CHANNEL_POLL_INTERVAL``) is the declarative default; the
paired ``BusproPollIntervalNumber`` entity in number.py lets the value be
changed live, without a reload - matching this project's convention that
the UI is for experiments and YAML is the persistent source of truth. A
live edit here does not get written back to YAML and so does not survive
a restart; it falls back to the YAML default (or the gateway-wide
interval, if neither is set) the next time the entity is created.
"""


class PollIntervalOverride:
    """Mutable holder shared between one polled entity and its paired
    number entity, with change notification so the entity can re-arm its
    timer immediately instead of waiting for the next restart/reload."""

    def __init__(self, value: float | None = None):
        self.value = value
        self._listeners = []

    def add_listener(self, callback) -> None:
        self._listeners.append(callback)

    def remove_listener(self, callback) -> None:
        try:
            self._listeners.remove(callback)
        except ValueError:
            pass

    def set(self, value: float | None) -> None:
        self.value = value
        for callback in list(self._listeners):
            callback(value)
