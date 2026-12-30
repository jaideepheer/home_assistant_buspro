"""The Universal Switch itself (``UniversalSwitch``), plus the separate
auto-off setting a sensor-logic rule on an HDL multi-function sensor can
apply to one of its universal-switch output targets (``UniversalSwitchAutoOff``
- see that class for why it is not the same device concept).
"""

import asyncio

from .control import _GenericControl, _UniversalSwitch, _ReadStatusOfUniversalSwitch
from .device import Device, read_until_answered, startup_read_delay
from ..helpers.enums import *


class UniversalSwitch(Device):
    def __init__(self, buspro, device_address, switch_number, name="", delay_read_current_state_seconds=0):
        super().__init__(buspro, device_address, name)
        # device_address = (subnet_id, device_id, switch_number)

        self._buspro = buspro
        self._device_address = device_address
        self._switch_number = switch_number
        self._switch_status = SwitchStatusOnOff.OFF.value
        self._closed = False
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._call_read_current_status_of_universal_switch(run_from_init=True)

    def close(self):
        if self._closed:
            return
        self._closed = True
        super().close()
        try:
            self.unregister_telegram_received_cb(self._telegram_received_cb)
        except ValueError:
            pass

    def _telegram_received_cb(self, telegram):
        # Both replies are [switch_number, status]. Only this switch's reply
        # applies: "<=" let a reply for switch 5 overwrite switches 1-5.
        if telegram.operate_code not in (
            OperateCode.UniversalSwitchControlResponse,
            OperateCode.ReadStatusOfUniversalSwitchResponse,
        ):
            return
        payload = telegram.payload or []
        if len(payload) >= 2 and payload[0] == self._switch_number:
            self._switch_status = int(payload[1])
            self._status_received = True
            self._on_confirmed_update()

    async def set_on(self):
        await self._set(OnOff.ON)

    async def set_off(self):
        await self._set(OnOff.OFF)

    async def read_status(self):
        await self._send_read_status()

    @property
    def is_on(self):
        # Status is stored as the raw byte; comparing it with an enum made
        # every switch report "on".
        return self._switch_status != SwitchStatusOnOff.OFF.value

    @property
    def channel_number(self):
        return self._switch_number

    @property
    def device_identifier(self):
        return f"{self._device_address}-{self._switch_number}"

    async def _set(self, switch_status):
        self._switch_status = switch_status.value

        us = _UniversalSwitch(self._buspro)
        us.subnet_id, us.device_id = self._device_address
        us.switch_number = self._switch_number
        us.switch_status = switch_status
        await us.send()

    async def _send_read_status(self):
        read_status_of_universal_switch = _ReadStatusOfUniversalSwitch(self._buspro)
        read_status_of_universal_switch.subnet_id, read_status_of_universal_switch.device_id = self._device_address
        read_status_of_universal_switch.switch_number = self._switch_number
        await read_status_of_universal_switch.send()

    def _call_read_current_status_of_universal_switch(self, run_from_init=False):

        async def read_current_state_of_universal_switch():
            if not run_from_init:
                await self._send_read_status()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=1))
            await read_until_answered(self._send_read_status, lambda: self._status_received)

        self._spawn(read_current_state_of_universal_switch())


# Remark is a fixed-width ASCII field, like every other remark field in this
# protocol (see e.g. dimmer/settings.py, panel_wake_trigger.py).
_AUTO_OFF_REMARK_LENGTH = 20
# HDL Setup Tool's MSOUT.cs clamps writes to 3600s and, on read, falls back
# to 1s (not 3600s) for any value it decodes above that - confirmed in
# DownloadSensorInfosToDevice's ternary. Preserved here rather than
# "fixed" into a clamp, since that is what the firmware itself does.
AUTO_OFF_MAX_DELAY_SECONDS = 3600


def decode_universal_switch_auto_off(payload):
    """Decode a ``ReadUniversalSwitchAutoOffResponse``/
    ``WriteUniversalSwitchAutoOffResponse`` payload - ``[id, remark(20
    bytes ASCII), isAutoOff(1 byte flag), autoOffDelay(2 bytes BE)]`` - into
    ``(id, {"remark": ..., "auto_off": ..., "delay_seconds": ...})``, or
    ``None`` if the payload is too short to hold the fixed layout.
    """
    if len(payload) < 1 + _AUTO_OFF_REMARK_LENGTH + 3:
        return None
    uv_id = payload[0]
    remark_bytes = bytes(payload[1:1 + _AUTO_OFF_REMARK_LENGTH])
    remark = remark_bytes.rstrip(b"\x00").decode("ascii", errors="ignore").strip()
    auto_off = payload[1 + _AUTO_OFF_REMARK_LENGTH] == 1
    delay_offset = 2 + _AUTO_OFF_REMARK_LENGTH
    raw_delay = payload[delay_offset] * 256 + payload[delay_offset + 1]
    delay_seconds = raw_delay if raw_delay <= AUTO_OFF_MAX_DELAY_SECONDS else 1
    return uv_id, {
        "remark": remark,
        "auto_off": auto_off,
        "delay_seconds": delay_seconds,
    }


def encode_universal_switch_auto_off(uv_id, remark, auto_off, delay_seconds):
    """Build the write payload for ``WriteUniversalSwitchAutoOff`` - the
    same ``[id, remark, isAutoOff, autoOffDelay]`` layout ``decode_...``
    reads back. ``delay_seconds`` is clamped to the firmware's own
    0-3600s range."""
    remark_bytes = (remark or "").encode("ascii", errors="ignore")
    remark_bytes = remark_bytes[:_AUTO_OFF_REMARK_LENGTH].ljust(_AUTO_OFF_REMARK_LENGTH, b"\x00")
    delay = max(0, min(AUTO_OFF_MAX_DELAY_SECONDS, int(delay_seconds)))
    return [
        int(uv_id),
        *remark_bytes,
        1 if auto_off else 0,
        delay // 256,
        delay % 256,
    ]


class UniversalSwitchAutoOff(Device):
    """A sensor logic rule's "turn back off after" setting for one of its
    universal-switch output targets (id 201-248).

    This is a different protocol object from ``UniversalSwitch`` above,
    despite sharing a name: an HDL multi-function sensor (MS/MSW/
    MiniSensor/MSPU/Sensor_7in1, ...) runs up to 24 internal sensor-logic
    rules, each able to drive up to two universal-switch output ids
    (201-248 - see MSOUT.cs/UniversalSwitchSet.cs), and each id's own
    remark/auto-off/delay is read and written independently of the rule
    body that targets it (which this pass does not implement - see
    enums.py's comment on ``ReadUniversalSwitchAutoOff`` and the
    CHANGELOG/handoff notes for why).

    No Home Assistant entity wires this yet. Up to 48 ids exist per
    device and nothing in this integration's catalog/schema currently
    records which of them a given installation's sensor-logic rules
    actually use, so exposing all 48 as entities would be pure guesswork;
    this class exists so a future catalog-aware entity (or a service
    call) has a tested protocol layer to call into.
    """

    def __init__(self, buspro, device_address):
        super().__init__(buspro, device_address)
        self._values = {}
        self._closed = False
        self.register_telegram_received_cb(self._telegram_received_cb)

    def close(self):
        if self._closed:
            return
        self._closed = True
        super().close()
        try:
            self.unregister_telegram_received_cb(self._telegram_received_cb)
        except ValueError:
            pass

    def _telegram_received_cb(self, telegram):
        if tuple(telegram.source_address or ()) != tuple(self._device_address):
            return
        if telegram.operate_code != OperateCode.ReadUniversalSwitchAutoOffResponse:
            return
        decoded = decode_universal_switch_auto_off(list(telegram.payload or ()))
        if decoded is None:
            return
        uv_id, value = decoded
        self._values[uv_id] = value
        self._on_confirmed_update(identifier=self._field_identifier(uv_id))

    def _field_identifier(self, uv_id):
        return f"{self._device_address}-uv-auto-off-{uv_id}"

    async def read(self, uv_id):
        """Request id ``uv_id``'s remark/auto-off/delay."""
        control = _GenericControl(self._buspro)
        control.subnet_id, control.device_id = self._device_address
        control.operate_code = OperateCode.ReadUniversalSwitchAutoOff
        control.payload = [int(uv_id)]
        await control.send()

    async def write(self, uv_id, remark, auto_off, delay_seconds):
        """Write id ``uv_id``'s remark/auto-off/delay. All three fields
        are sent together - the device has no partial-update opcode."""
        control = _GenericControl(self._buspro)
        control.subnet_id, control.device_id = self._device_address
        control.operate_code = OperateCode.WriteUniversalSwitchAutoOff
        control.payload = encode_universal_switch_auto_off(
            uv_id, remark, auto_off, delay_seconds
        )
        # WriteUniversalSwitchAutoOffResponse is a bare ack (no echoed
        # value, same convention as PanelWakeTrigger's
        # WritePanelBehaviourResponse) - optimistic local patch, not a
        # re-confirmed read.
        await self._send_confirmed(
            f"universal-switch auto-off setting for id {uv_id}",
            control.send,
            self._write_confirmation(),
        )
        self._values[int(uv_id)] = {
            "remark": remark or "",
            "auto_off": bool(auto_off),
            "delay_seconds": max(0, min(AUTO_OFF_MAX_DELAY_SECONDS, int(delay_seconds))),
        }
        self._on_optimistic_update()

    def _write_confirmation(self):
        def matches(telegram):
            return telegram.operate_code == OperateCode.WriteUniversalSwitchAutoOffResponse

        return matches

    def value(self, uv_id):
        """The last known ``{"remark", "auto_off", "delay_seconds"}`` for
        ``uv_id``, or ``None`` if it has not been read yet."""
        return self._values.get(uv_id)
