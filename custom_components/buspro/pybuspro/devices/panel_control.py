"""A wall panel's own UI-element controls (lock, ...) - the same
ReadPanelAC/ControlPanelAC (0xE3DA/0xE3D8) opcode and bus address as its
room's AC appliance (``Climate``), but a different physical concern: the
panel is the box on the wall, the AC is what it can control. Kept as its
own device class so the two are never conflated into one HA device - see
``PanelControlCommand`` in helpers/enums.py for the full field list this
opcode carries, most of it not yet implemented here.
"""

import asyncio

from .control import _ReadPanelAC, _ControlPanelAC
from .device import Device, read_until_answered, startup_read_delay
from ..helpers.enums import OperateCode, PanelControlCommand


class PanelControl(Device):
    """A panel's own lock state, read/written over its AC opcode."""

    def __init__(self, buspro, device_address, name=""):
        super().__init__(buspro, device_address, name)
        self._buspro = buspro
        self._device_address = device_address

        self._locked = None

        self._closed = False
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._call_read_current_lock(run_from_init=True)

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
        command = telegram.payload[0]
        value = telegram.payload[1]
        if command == PanelControlCommand.LOCK.value:
            self._locked = bool(value)
            self._status_received = True
            self._on_confirmed_update()

    async def read_lock(self) -> None:
        req = _ReadPanelAC(self._buspro)
        req.subnet_id, req.device_id = self._device_address
        req.command = PanelControlCommand.LOCK.value
        await req.send()

    async def control_lock(self, locked: bool) -> None:
        req = _ControlPanelAC(self._buspro)
        req.subnet_id, req.device_id = self._device_address
        req.command = PanelControlCommand.LOCK.value
        req.mode = 1 if locked else 0
        await self._send_confirmed("panel lock", req.send, self._lock_confirmation())

    def _lock_confirmation(self):
        def matches(telegram):
            payload = telegram.payload
            return (
                telegram.operate_code == OperateCode.ControlPanelACResponse
                and payload is not None
                and len(payload) >= 1
                and payload[0] == PanelControlCommand.LOCK.value
            )

        return matches

    def _call_read_current_lock(self, run_from_init=False):
        async def read_current_lock():
            if not run_from_init:
                await self.read_lock()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(self.read_lock, lambda: self._status_received)

        self._spawn(read_current_lock())

    @property
    def locked(self) -> bool | None:
        return self._locked

    @property
    def device_identifier(self) -> str:
        return f"{self._device_address}-panel"
