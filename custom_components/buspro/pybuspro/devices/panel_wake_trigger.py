"""A wall panel's "trigger button on wake" setting: whether a touch that
wakes the backlight also registers as the actual button press underneath
it immediately, vs needing a separate second touch once lit.

Confirmed via HDL's own decompiled Setup Tool source (``EnviroPanel.cs``,
the class actually used for this installation's panel family, DeviceType
160/"DLP") - ``BasicInfo[18]``, read via ``ReadPanelBehaviour``
(0xE138/0xE139) and written back via ``WritePanelBehaviour`` (0xE13A),
at the same byte position (index 5) both there and in this fork's
``panel/fields.py`` WAKE_UP field - but that field was reverse-engineered
from a different, unrelated hardware model (HDL-MDLED0605.432); the
matching position is coincidental, not evidence either way. This class
uses EnviroPanel.cs's own confirmed mapping instead of fields.py's.

Reconstructing a safe write needs two separate reads (ReadPanelBehaviour
for most of the buffer, ReadPanelLevels for one more byte) - see
EnviroPanel.cs's own write function for the exact field order. Two of
the ten write bytes (EnviroPanel.cs's BasicInfo[3]/BasicInfo[9]) are
never answered by this firmware at all (confirmed live) and are always
written as 0 - exactly what HDL's own Setup Tool would also send here,
since its own object model has nothing else to fall back to either.
"""

import asyncio

from .control import _GenericControl
from .device import Device, read_until_answered, startup_read_delay
from ..helpers.enums import OperateCode


class PanelWakeTrigger(Device):
    """A panel's "wake touch also presses the button" flag."""

    def __init__(self, buspro, device_address, name=""):
        super().__init__(buspro, device_address, name)
        self._buspro = buspro
        self._device_address = device_address

        # EnviroPanel.cs's BasicInfo[...] fields, by their write-buffer role.
        self._basic_info_0 = None
        self._basic_info_1 = None
        self._basic_info_2 = None
        self._basic_info_6 = None
        self._basic_info_7 = None
        self._basic_info_8 = None
        self._basic_info_18 = None  # the field this class exposes

        self._behaviour_received = False
        self._levels_received = False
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
        payload = telegram.payload or []
        if telegram.operate_code == OperateCode.ReadPanelBehaviourResponse:
            if len(payload) < 6:
                return
            self._basic_info_0 = payload[0]
            self._basic_info_6 = payload[1]
            self._basic_info_7 = payload[2]
            self._basic_info_8 = payload[3]
            self._basic_info_1 = payload[4]
            self._basic_info_18 = payload[5]
            self._behaviour_received = True
            self._status_received = self._behaviour_received and self._levels_received
            self._on_confirmed_update()
        elif telegram.operate_code == OperateCode.ReadPanelLevelsResponse:
            if len(payload) < 1:
                return
            self._basic_info_2 = payload[0]
            self._levels_received = True
            self._status_received = self._behaviour_received and self._levels_received
            self._on_confirmed_update()

    async def read_value(self) -> None:
        behaviour = _GenericControl(self._buspro)
        behaviour.subnet_id, behaviour.device_id = self._device_address
        behaviour.operate_code = OperateCode.ReadPanelBehaviour
        behaviour.payload = []
        await behaviour.send()

        levels = _GenericControl(self._buspro)
        levels.subnet_id, levels.device_id = self._device_address
        levels.operate_code = OperateCode.ReadPanelLevels
        levels.payload = []
        await levels.send()

    async def control_value(self, enabled: bool) -> None:
        if not (self._behaviour_received and self._levels_received):
            raise RuntimeError(
                f"{self._name or self._device_address}: wake-trigger setting "
                "has not been read yet"
            )
        control = _GenericControl(self._buspro)
        control.subnet_id, control.device_id = self._device_address
        control.operate_code = OperateCode.WritePanelBehaviour
        control.payload = [
            self._basic_info_0,
            self._basic_info_6,
            self._basic_info_7,
            self._basic_info_8,
            self._basic_info_1,
            1 if enabled else 0,
            self._basic_info_2,
            0,
            0,  # BasicInfo[3] - never answered by this firmware
            0,  # BasicInfo[9] - never answered by this firmware
        ]
        await self._send_confirmed(
            "panel wake-trigger setting", control.send, self._value_confirmation()
        )
        # WritePanelBehaviourResponse is a bare ack (no echoed value, unlike
        # ControlPanelACResponse's [command, value] - confirmed live), so
        # this is an optimistic local patch, not a re-confirmed read -
        # matches the settings classes' write() convention.
        self._basic_info_18 = 1 if enabled else 0
        self._on_optimistic_update()

    def _value_confirmation(self):
        def matches(telegram):
            return telegram.operate_code == OperateCode.WritePanelBehaviourResponse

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
        return None if self._basic_info_18 is None else bool(self._basic_info_18)

    @property
    def device_identifier(self) -> str:
        return f"{self._device_address}-panel-wake_trigger"
