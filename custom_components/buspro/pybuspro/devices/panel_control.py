"""A wall panel's own UI-element controls (lock, backlight, ...) - the
same ReadPanelAC/ControlPanelAC (0xE3DA/0xE3D8) opcode and bus address as
its room's AC appliance (``Climate``), but a different physical concern:
the panel is the box on the wall, the AC is what it can control. Kept as
its own device class so the two are never conflated into one HA device -
see ``PanelControlCommand`` in helpers/enums.py for the full field list
this opcode carries, most of it not yet implemented here.

``lock_ac`` is the one exception: it is a ``PanelACCommand`` field (the
AC-panel-specific lock, distinct from the panel's own keypad lock at
``PanelControlCommand.LOCK``), not a ``PanelControlCommand`` one - but it
lives on this same shared opcode and has the identical [command, value]
shape, so it is read/written through this class too rather than
duplicating this file for one field.

One instance tracks exactly one field (``lock``, ``backlight_on``,
``backlight_level`` or ``lock_ac``), set at construction - matching how
every managed entity gets its own fresh instance (see ``lock.py``/
``switch.py``/``number.py``). This keeps each field's
``device_identifier`` (and so its own bus-wide freshness stamp)
independent: a poll of one field must never let the reconcile-skip logic
believe a sibling field, which shares the same bus address but was never
actually read, is fresh too.
"""

import asyncio

from .control import _ReadPanelAC, _ControlPanelAC
from .device import Device, read_until_answered, startup_read_delay
from ..helpers.enums import OperateCode, PanelACCommand, PanelControlCommand

#: Each supported field's command byte on the shared ReadPanelAC/
#: ControlPanelAC opcode, and whether its value is a bool or a raw int.
_FIELDS = {
    "lock": (PanelControlCommand.LOCK, bool),
    "backlight_on": (PanelControlCommand.LCD_BACKLIGHT_STATUS, bool),
    "backlight_level": (PanelControlCommand.BACKLIGHT, int),
    "lock_ac": (PanelACCommand.LOCK_AC, bool),
}


class PanelControl(Device):
    """One of a panel's own UI-element fields, read/written over its AC opcode."""

    def __init__(self, buspro, device_address, name="", field="lock"):
        super().__init__(buspro, device_address, name)
        self._buspro = buspro
        self._device_address = device_address
        if field not in _FIELDS:
            raise ValueError(f"Unknown PanelControl field: {field!r}")
        self._field = field
        self._command, self._value_type = _FIELDS[field]

        self._value = None

        self._closed = False
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._call_read_current_value(run_from_init=True)

    def close(self):
        """Detach from the bus and cancel pending tasks (called on removal)."""
        if self._closed:
            return
        self._closed = True
        super().close()
        try:
            self.unregister_telegram_received_cb(self._telegram_received_cb)
        except ValueError:
            pass

    def _telegram_received_cb(self, telegram):
        if telegram.operate_code not in (
            OperateCode.ReadPanelACResponse,
            OperateCode.ControlPanelACResponse,
        ):
            return
        if len(telegram.payload) < 2:
            return
        if telegram.payload[0] != self._command.value:
            return
        raw = telegram.payload[1]
        self._value = bool(raw) if self._value_type is bool else raw
        self._status_received = True
        self._on_confirmed_update()

    async def read_value(self) -> None:
        req = _ReadPanelAC(self._buspro)
        req.subnet_id, req.device_id = self._device_address
        req.command = self._command.value
        await req.send()

    async def control_value(self, value) -> None:
        req = _ControlPanelAC(self._buspro)
        req.subnet_id, req.device_id = self._device_address
        req.command = self._command.value
        req.mode = int(value)
        await self._send_confirmed(
            f"panel {self._field}", req.send, self._value_confirmation()
        )

    def _value_confirmation(self):
        command = self._command.value

        def matches(telegram):
            payload = telegram.payload
            return (
                telegram.operate_code == OperateCode.ControlPanelACResponse
                and payload is not None
                and len(payload) >= 1
                and payload[0] == command
            )

        return matches

    def _call_read_current_value(self, run_from_init=False):
        async def read_current_value():
            if not run_from_init:
                await self.read_value()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(self.read_value, lambda: self._status_received)

        self._spawn(read_current_value())

    @property
    def value(self):
        return self._value

    @property
    def device_identifier(self) -> str:
        return f"{self._device_address}-panel-{self._field}"
