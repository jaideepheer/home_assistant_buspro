"""Diagnostics, equipment enable and logic-group remarks for an HDL Buspro
logic controller (HDL-MClog.431 / SB-DN-Logic960).

The controller's full rule engine - 12 logic groups x up to 20 logic
tables each, with up to 4 pin conditions and 20 output targets per table
(see HDL's own Setup Tool, ``Logic.cs``, and the programming manual's
"17. Logic module setup") - is out of scope for this integration; it does
not map onto Home Assistant's entity model. What is implemented here is
the small, bounded subset documented on ``OperateCode`` in helpers/enums.py:
equipment/device enable (on/off for the whole rule engine) and each of the
12 groups' own remark (name).
"""

import asyncio
from datetime import datetime, timezone
import time

from .control import _GenericControl
from .device import Device
from ..helpers.enums import OnOff, OperateCode

# The 12 logic groups are numbered 1-12 on the wire (HDL Setup Tool's
# Logic.cs: readDesignRemark/saveDesignRemark send/receive ``bytIndex+1``).
MIN_LOGIC_GROUP = 1
MAX_LOGIC_GROUP = 12
_GROUP_REMARK_LENGTH = 20

# Fixed leading byte Logic.cs's readEquitmentEnable/saveEquitmentEnable send
# ahead of the enable flag; unexplained in that source too (not a group/
# channel index - the equipment-enable flag is a single, module-wide value).
_EQUIPMENT_ENABLE_HEADER_BYTE = 1

# Extra delay after initial_refresh_delay before the one-shot settings read
# starts, so it does not race _refresh_loop's own first read.
_SETTINGS_READ_START_OFFSET_SECONDS = 2
# Spacing between each of the 12 logic groups' remark reads below, same
# purpose as sibling settings modules' _READ_SPACING_SECONDS (see e.g.
# pybuspro/devices/relay/settings.py).
_GROUP_REMARK_READ_SPACING_SECONDS = 1


def decode_firmware_version(payload):
    """Decode firmware payloads without assuming one HDL firmware format."""
    values = bytes(payload or ())
    if not values:
        return None
    text = values.rstrip(b"\x00").decode("ascii", errors="ignore").strip()
    if text and all(32 <= value <= 126 for value in values.rstrip(b"\x00")):
        return text
    return ".".join(str(value) for value in values)


def decode_logic_group_remark(payload):
    """Decode a ``ReadLogicGroupRemarkResponse``/
    ``WriteLogicGroupRemarkResponse`` payload - ``[0, group, remark(20
    bytes ASCII)]`` - into ``(group, remark)``, or ``None`` if too short.
    """
    if len(payload) < 2 + _GROUP_REMARK_LENGTH:
        return None
    group = payload[1]
    remark_bytes = bytes(payload[2:2 + _GROUP_REMARK_LENGTH])
    remark = remark_bytes.rstrip(b"\x00").decode("ascii", errors="ignore").strip()
    return group, remark


def encode_logic_group_remark(group, remark):
    """Build the ``[0, group, remark(20 bytes)]`` payload
    ``WriteLogicGroupRemark`` and ``ReadLogicGroupRemark`` share."""
    remark_bytes = (remark or "").encode("ascii", errors="ignore")
    remark_bytes = remark_bytes[:_GROUP_REMARK_LENGTH].ljust(_GROUP_REMARK_LENGTH, b"\x00")
    return [0, int(group), *remark_bytes]


class LogicControllerDiagnostics(Device):
    """Shared status reader, settings reader/writer and telegram source
    for one logic controller."""

    def __init__(self, buspro, device_address, initial_refresh_delay=10):
        super().__init__(buspro, device_address)
        self._online = None
        self._firmware_version = None
        self._firmware_payload = None
        self._last_seen = None
        self._last_response = 0.0
        self._last_firmware_query = None
        self._equipment_enable = None
        self._group_remarks = {}
        self._telegram_cbs = []
        self._closed = False
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._refresh_task = asyncio.ensure_future(self._refresh_loop(initial_refresh_delay))
        self._settings_read_task = asyncio.ensure_future(
            self._read_settings_once(initial_refresh_delay)
        )

    def register_telegram_cb(self, callback):
        """Register a listener for telegrams transmitted by the controller."""
        self._telegram_cbs.append(callback)

    def unregister_telegram_cb(self, callback):
        """Remove a telegram listener."""
        try:
            self._telegram_cbs.remove(callback)
        except ValueError:
            pass

    def _telegram_received_cb(self, telegram):
        if tuple(telegram.source_address or ()) != self._device_address:
            return

        self._online = True
        self._last_response = time.monotonic()
        self._last_seen = datetime.now(timezone.utc)

        payload = list(telegram.payload or ())
        if telegram.operate_code == OperateCode.ReadFirmwareVersionResponse:
            self._firmware_payload = payload
            self._firmware_version = decode_firmware_version(
                self._firmware_payload
            )
        elif telegram.operate_code == OperateCode.ReadLogicEquipmentEnableResponse:
            if payload:
                self._equipment_enable = payload[0] != 0
                self._on_confirmed_update(identifier=self._equipment_enable_identifier)
        elif telegram.operate_code == OperateCode.ReadLogicGroupRemarkResponse:
            decoded = decode_logic_group_remark(payload)
            if decoded is not None:
                group, remark = decoded
                self._group_remarks[group] = remark
                self._on_confirmed_update(identifier=self._group_remark_identifier(group))

        for callback in list(self._telegram_cbs):
            callback(telegram)
        self._on_confirmed_update()

    async def _send_query(self, operate_code):
        control = _GenericControl(self._buspro)
        control.subnet_id, control.device_id = self._device_address
        control.operate_code = operate_code
        control.payload = []
        await control.send()

    async def refresh(self):
        """Refresh diagnostics using bounded read-only bus traffic."""
        now = time.monotonic()
        if self._last_response and now - self._last_response > 150:
            self._online = False
            self._on_confirmed_update()
        await self._send_query(OperateCode.IsDeviceOnline)
        if (
            self._last_firmware_query is None
            or now - self._last_firmware_query > 21600
        ):
            await asyncio.sleep(1)
            await self._send_query(OperateCode.ReadFirmwareVersion)
            self._last_firmware_query = time.monotonic()

    async def _refresh_loop(self, initial_refresh_delay):
        try:
            await asyncio.sleep(initial_refresh_delay)
            while not self._closed:
                await self.refresh()
                await asyncio.sleep(60)
        except asyncio.CancelledError:
            pass

    async def _read_settings_once(self, initial_refresh_delay):
        """One-shot startup read of the equipment-enable flag and the 12
        logic groups' remarks - rarely-changing configuration, spaced out
        so it never bursts 13 reads at once. Unlike online/firmware, these
        are not re-polled afterwards; a write already patches the local
        value optimistically, and an external change (e.g. made directly
        with HDL's own Setup Tool) is only picked up on the next reload.
        """
        try:
            await asyncio.sleep(
                initial_refresh_delay + _SETTINGS_READ_START_OFFSET_SECONDS
            )
            await self.read_equipment_enable()
            for group in range(MIN_LOGIC_GROUP, MAX_LOGIC_GROUP + 1):
                await asyncio.sleep(_GROUP_REMARK_READ_SPACING_SECONDS)
                await self.read_group_remark(group)
        except asyncio.CancelledError:
            pass

    @property
    def online(self):
        return self._online

    @property
    def firmware_version(self):
        return self._firmware_version

    @property
    def firmware_payload(self):
        return self._firmware_payload

    @property
    def last_seen(self):
        return self._last_seen

    @property
    def equipment_enable(self):
        return self._equipment_enable

    def group_remark(self, group):
        return self._group_remarks.get(group)

    @property
    def _equipment_enable_identifier(self):
        return f"{self._device_address}-logic-equipment-enable"

    def _group_remark_identifier(self, group):
        return f"{self._device_address}-logic-group-remark-{group}"

    async def read_equipment_enable(self):
        """Request the equipment/device enable flag (``ReadLogicEquipmentEnable``,
        ``0xF112``)."""
        control = _GenericControl(self._buspro)
        control.subnet_id, control.device_id = self._device_address
        control.operate_code = OperateCode.ReadLogicEquipmentEnable
        control.payload = [_EQUIPMENT_ENABLE_HEADER_BYTE]
        await control.send()

    async def write_equipment_enable(self, enabled):
        """Enable or disable the controller's logic engine
        (``WriteLogicEquipmentEnable``, ``0xF116``)."""
        control = _GenericControl(self._buspro)
        control.subnet_id, control.device_id = self._device_address
        control.operate_code = OperateCode.WriteLogicEquipmentEnable
        # The enable byte itself uses the same write-side 0xFF/0x00
        # convention as e.g. UniversalSwitchControl (``OnOff`` in
        # helpers/enums.py), not a plain 1/0 flag - confirmed against HDL
        # Setup Tool's FrmMHRCU.cs chbEnable_CheckedChanged, which builds
        # this exact [1, EquipmentEnable] payload with EquipmentEnable =
        # byte.MaxValue (255) when checked, 0 otherwise, before calling
        # Logic.cs's saveEquitmentEnable (opcode 61718 = 0xF116). The read
        # side already tolerates either byte value (``payload[0] != 0``).
        control.payload = [
            _EQUIPMENT_ENABLE_HEADER_BYTE,
            OnOff.ON.value if enabled else OnOff.OFF.value,
        ]
        await self._send_confirmed(
            "logic equipment enable", control.send, self._equipment_enable_confirmation()
        )
        # WriteLogicEquipmentEnableResponse is a bare ack (no echoed value,
        # same convention as PanelWakeTrigger's WritePanelBehaviourResponse)
        # - optimistic local patch, not a re-confirmed read.
        self._equipment_enable = bool(enabled)
        self._on_optimistic_update()

    def _equipment_enable_confirmation(self):
        def matches(telegram):
            return telegram.operate_code == OperateCode.WriteLogicEquipmentEnableResponse

        return matches

    async def read_group_remark(self, group):
        """Request one of the 12 logic groups' remark
        (``ReadLogicGroupRemark``, ``0xDA2C``)."""
        control = _GenericControl(self._buspro)
        control.subnet_id, control.device_id = self._device_address
        control.operate_code = OperateCode.ReadLogicGroupRemark
        control.payload = [0, int(group)]
        await control.send()

    async def write_group_remark(self, group, remark):
        """Write one of the 12 logic groups' remark (``WriteLogicGroupRemark``,
        ``0xDA2E``)."""
        control = _GenericControl(self._buspro)
        control.subnet_id, control.device_id = self._device_address
        control.operate_code = OperateCode.WriteLogicGroupRemark
        control.payload = encode_logic_group_remark(group, remark)
        await control.send()
        self._group_remarks[int(group)] = remark or ""
        self._on_optimistic_update()

    def close(self):
        """Stop polling and detach from the bus."""
        self._closed = True
        if not self._refresh_task.done():
            self._refresh_task.cancel()
        if not self._settings_read_task.done():
            self._settings_read_task.cancel()
        try:
            self.unregister_telegram_received_cb(self._telegram_received_cb)
        except ValueError:
            pass
