import asyncio
import struct

from .control import (
    _ReadFloorHeatingStatus,
    _ControlFloorHeatingStatus,
    _ReadFloorHeatingModuleStatus,
    _ControlFloorHeatingModuleStatus,
    _ReadFloorHeatingTemperatureNew,
    _ReadFloorHeatingTemperatureLegacy,
    _ReadPanelAC,
    _ControlPanelAC,
)
from .device import Device, read_until_answered, startup_read_delay
from ..helpers.enums import (
    OperateCode,
    PanelACCommand,
    PanelACMode,
    SuccessOrFailure,
    TemperatureType,
    TemperatureMode,
    WorkType,
    FloorHeatingDeviceType,
)
from ..helpers.generics import Generics

# Valid WorkType enum values, precomputed for O(1) membership checks on the
# per-telegram hot path (was rebuilt as a list on every frame).
_WORK_TYPE_VALUES = frozenset(w.value for w in WorkType)


class ControlFloorHeatingStatus:
    def __init__(self):
        self.temperature_type = None
        self.status = None
        self.mode = None
        self.normal_temperature = None
        self.day_temperature = None
        self.night_temperature = None
        self.away_temperature = None
        self.work_type = None


class ControlPanelAC:
    def __init__(self):
        self.status = None
        self.mode = None
        self.normal_temperature = None
        # Heat/auto/dry-mode setpoints, each the mode-specific counterpart
        # of normal_temperature (the cool setpoint) - see PanelACCommand.
        self.heating_temperature = None
        self.auto_temperature = None
        self.dry_temperature = None
        self.fan_speed = None


class Climate(Device):
    """Panel AC climate using E3DA/E3D8 opcodes."""

    def __init__(self, buspro, device_address, name=""):
        super().__init__(buspro, device_address, name)
        self._buspro = buspro
        self._device_address = device_address

        self._status = None
        self._mode = None
        self._current_temperature = None
        self._normal_temperature = None
        # Heat/auto/dry-mode setpoints - the mode-specific counterparts of
        # _normal_temperature (the cool setpoint), read and tracked the
        # same way so switching hvac mode shows the right number even
        # before a write in that mode has happened.
        self._heating_temperature = None
        self._auto_temperature = None
        self._dry_temperature = None
        self._fan_speed = None
        # True once a reply has arrived at least once for that field; each
        # startup read is retried until its own flag is set, while
        # self._status_received (set by Device) covers the status/mode read.
        self._temperature_received = False
        self._heating_temperature_received = False
        self._auto_temperature_received = False
        self._dry_temperature_received = False
        self._fan_speed_received = False

        self._closed = False
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._call_read_current_panel_status(run_from_init=True)
        self._call_read_current_panel_temp(run_from_init=True)
        self._call_read_current_panel_heating_temp(run_from_init=True)
        self._call_read_current_panel_auto_temp(run_from_init=True)
        self._call_read_current_panel_dry_temp(run_from_init=True)
        self._call_read_current_panel_fan_speed(run_from_init=True)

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
        if telegram.operate_code in (OperateCode.ReadPanelACResponse, OperateCode.ControlPanelACResponse):
            if len(telegram.payload) < 2:
                return
            command = telegram.payload[0]
            value = telegram.payload[1]

            if command == PanelACCommand.STATUS.value:
                self._status = value
                self._status_received = True
                self._on_confirmed_update()
            elif command == PanelACCommand.MODE.value:
                self._mode = value
                self._status_received = True
                self._on_confirmed_update()
            elif command == PanelACCommand.TEMPERATURE.value:
                # Per the official opcode PDF ("6. Panel control", 0xE3D8/
                # E3DA) command 4 is explicitly "Cooling Temp" - the AC's
                # cool-mode setpoint, 0-84 range - never the live ambient
                # reading. The Setup Tool's own live panel forms (frmDLP.cs/
                # frmPanel.cs) confirm this split too: the setpoint
                # (sbCoolTemp) and the displayed ambient (lbACTempValue) are
                # always distinct fields, never the same byte. Writing this
                # into self._current_temperature as well used to clobber the
                # true ambient (from BroadcastTemperatureResponse below)
                # with the setpoint on every status read/confirmation - the
                # AC showed its ~27 C cool setpoint as "current temperature"
                # while the room was 11-15 C.
                self._normal_temperature = value
                self._temperature_received = True
                self._on_confirmed_update()
            elif command == PanelACCommand.HEATING_TEMP.value:
                self._heating_temperature = value
                self._heating_temperature_received = True
                self._on_confirmed_update()
            elif command == PanelACCommand.AUTO_TEMP.value:
                self._auto_temperature = value
                self._auto_temperature_received = True
                self._on_confirmed_update()
            elif command == PanelACCommand.DRY_TEMP.value:
                self._dry_temperature = value
                self._dry_temperature_received = True
                self._on_confirmed_update()
            elif command == PanelACCommand.FAN_SPEED.value:
                self._fan_speed = value
                self._fan_speed_received = True
                self._on_confirmed_update()

        elif telegram.operate_code == OperateCode.BroadcastTemperatureResponse:
            # The AC's own ambient reading - see Generics.decode_broadcast_
            # temperature for the two confirmed payload forms.
            temperature = Generics.decode_broadcast_temperature(telegram.payload)
            if temperature is not None:
                self._current_temperature = temperature
                self._temperature_received = True
                self._on_confirmed_update()

    async def _read_panel_ac_field(self, field: PanelACCommand) -> None:
        req = _ReadPanelAC(self._buspro)
        req.subnet_id, req.device_id = self._device_address
        req.command = field.value
        await req.send()

    async def read_status(self) -> None:
        """Refresh on/off status and the current operating mode."""
        await self._read_panel_ac_field(PanelACCommand.STATUS)
        await self._read_panel_ac_field(PanelACCommand.MODE)

    async def read_mode(self) -> None:
        await self._read_panel_ac_field(PanelACCommand.MODE)

    async def read_temperature(self) -> None:
        await self._read_panel_ac_field(PanelACCommand.TEMPERATURE)

    async def read_heating_temperature(self) -> None:
        await self._read_panel_ac_field(PanelACCommand.HEATING_TEMP)

    async def read_auto_temperature(self) -> None:
        await self._read_panel_ac_field(PanelACCommand.AUTO_TEMP)

    async def read_dry_temperature(self) -> None:
        await self._read_panel_ac_field(PanelACCommand.DRY_TEMP)

    async def read_fan_speed(self) -> None:
        await self._read_panel_ac_field(PanelACCommand.FAN_SPEED)

    async def control_ac_status(self, panel_status: ControlPanelAC):
        req = _ControlPanelAC(self._buspro)
        req.subnet_id, req.device_id = self._device_address
        req.command = PanelACCommand.STATUS.value
        req.mode = panel_status.status if panel_status.status is not None else panel_status.mode
        await self._send_confirmed("AC status", req.send, self._ac_confirmation(PanelACCommand.STATUS.value))

    async def control_ac_mode(self, panel_status: ControlPanelAC):
        req = _ControlPanelAC(self._buspro)
        req.subnet_id, req.device_id = self._device_address
        req.command = PanelACCommand.MODE.value
        req.mode = panel_status.mode
        await self._send_confirmed("AC mode", req.send, self._ac_confirmation(PanelACCommand.MODE.value))

    async def control_ac_temperature(self, panel_status: ControlPanelAC):
        await self._control_ac_temperature_field(PanelACCommand.TEMPERATURE, panel_status.normal_temperature)

    async def control_ac_heating_temperature(self, panel_status: ControlPanelAC):
        await self._control_ac_temperature_field(PanelACCommand.HEATING_TEMP, panel_status.heating_temperature)

    async def control_ac_auto_temperature(self, panel_status: ControlPanelAC):
        await self._control_ac_temperature_field(PanelACCommand.AUTO_TEMP, panel_status.auto_temperature)

    async def control_ac_dry_temperature(self, panel_status: ControlPanelAC):
        await self._control_ac_temperature_field(PanelACCommand.DRY_TEMP, panel_status.dry_temperature)

    async def _control_ac_temperature_field(self, field: PanelACCommand, value):
        req = _ControlPanelAC(self._buspro)
        req.subnet_id, req.device_id = self._device_address
        req.command = field.value
        req.mode = value
        await self._send_confirmed(f"AC {field.name.lower()}", req.send, self._ac_confirmation(field.value))

    async def control_ac_fan_speed(self, panel_status: ControlPanelAC):
        req = _ControlPanelAC(self._buspro)
        req.subnet_id, req.device_id = self._device_address
        req.command = PanelACCommand.FAN_SPEED.value
        req.mode = panel_status.fan_speed
        await self._send_confirmed("AC fan speed", req.send, self._ac_confirmation(PanelACCommand.FAN_SPEED.value))

    @staticmethod
    def _ac_confirmation(command):
        def matches(telegram):
            payload = telegram.payload
            return (
                telegram.operate_code == OperateCode.ControlPanelACResponse
                and payload is not None
                and len(payload) >= 2
                and payload[0] == command
            )

        return matches

    def _call_read_current_panel_status(self, run_from_init=False):
        async def read_current_panel_status():
            if not run_from_init:
                await self.read_status()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(self.read_status, lambda: self._status_received)

        self._spawn(read_current_panel_status())

    def _call_read_current_panel_temp(self, run_from_init=False):
        async def read_current_panel_temp():
            if not run_from_init:
                await self.read_temperature()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(self.read_temperature, lambda: self._temperature_received)

        self._spawn(read_current_panel_temp())

    def _call_read_current_panel_heating_temp(self, run_from_init=False):
        async def read_current_panel_heating_temp():
            if not run_from_init:
                await self.read_heating_temperature()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(
                self.read_heating_temperature, lambda: self._heating_temperature_received
            )

        self._spawn(read_current_panel_heating_temp())

    def _call_read_current_panel_auto_temp(self, run_from_init=False):
        async def read_current_panel_auto_temp():
            if not run_from_init:
                await self.read_auto_temperature()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(
                self.read_auto_temperature, lambda: self._auto_temperature_received
            )

        self._spawn(read_current_panel_auto_temp())

    def _call_read_current_panel_dry_temp(self, run_from_init=False):
        async def read_current_panel_dry_temp():
            if not run_from_init:
                await self.read_dry_temperature()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(
                self.read_dry_temperature, lambda: self._dry_temperature_received
            )

        self._spawn(read_current_panel_dry_temp())

    def _call_read_current_panel_fan_speed(self, run_from_init=False):
        async def read_current_panel_fan_speed():
            if not run_from_init:
                await self.read_fan_speed()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(self.read_fan_speed, lambda: self._fan_speed_received)

        self._spawn(read_current_panel_fan_speed())

    @property
    def is_on(self):
        return self._status == 1

    @property
    def mode(self):
        return self._mode

    @property
    def temperature(self):
        return self._current_temperature

    @property
    def normal_temperature(self):
        return self._normal_temperature

    @property
    def heating_temperature(self):
        return self._heating_temperature

    @property
    def auto_temperature(self):
        return self._auto_temperature

    @property
    def dry_temperature(self):
        return self._dry_temperature

    @property
    def fan_speed(self):
        return self._fan_speed

    @property
    def target_temperature(self):
        # Each hvac mode has its own setpoint on the wire (see
        # PanelACCommand); FAN_ONLY has none, so it falls back to the
        # cool setpoint like every mode used to share before this existed.
        if self._mode == PanelACMode.HEAT.value:
            return self._heating_temperature
        if self._mode == PanelACMode.AUTO.value:
            return self._auto_temperature
        if self._mode == PanelACMode.DRY.value:
            return self._dry_temperature
        return self._normal_temperature

    # device_identifier: inherits Device's default (str(self._device_address)) -
    # same value this override used to return explicitly.


class FloorHeating(Device):
    def __init__(self, buspro, device_address, name="", channel_number=None, device_type=FloorHeatingDeviceType.DLP):
        super().__init__(buspro, device_address, name)

        self._buspro = buspro
        self._device_address = device_address
        self._channel_number = channel_number
        self._device_type = device_type

        self._temperature_type = None
        self._status = None
        self._mode = None
        self._current_temperature = None
        self._normal_temperature = None
        self._day_temperature = None
        self._night_temperature = None
        self._away_temperature = None
        self._work_type = WorkType.Heating
        self._valve = None
        self._watering_time = None

        self._closed = False
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._call_read_current_status(run_from_init=True)

    @property
    def device_type(self):
        return self._device_type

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
        if telegram.operate_code == OperateCode.ReadFloorHeatingStatusResponse:
            if len(telegram.payload) < 8:
                return
            self._temperature_type = telegram.payload[0]
            # Sign-magnitude byte, per HDL's own "Floor heating: Read status
            # feedback" (0x1945) spec: high bit 0/1 positive/negative, the
            # rest is the magnitude - same encoding as the legacy temperature
            # read below, just previously missed here.
            self._current_temperature = Generics.decode_sign_magnitude_byte(telegram.payload[1])
            self._status = telegram.payload[2]
            self._mode = telegram.payload[3]
            self._normal_temperature = telegram.payload[4]
            self._day_temperature = telegram.payload[5]
            self._night_temperature = telegram.payload[6]
            self._away_temperature = telegram.payload[7]
            self._status_received = True
            self._on_confirmed_update()

        elif telegram.operate_code == OperateCode.ControlFloorHeatingStatusResponse:
            if len(telegram.payload) < 8:
                return
            success_or_fail = telegram.payload[0]
            self._temperature_type = telegram.payload[1]
            self._status = telegram.payload[2]
            self._mode = telegram.payload[3]
            self._normal_temperature = telegram.payload[4]
            self._day_temperature = telegram.payload[5]
            self._night_temperature = telegram.payload[6]
            self._away_temperature = telegram.payload[7]
            if success_or_fail == SuccessOrFailure.Success.value[0]:
                self._on_confirmed_update()

        elif telegram.operate_code in (
            OperateCode.ReadFloorHeatingModuleStatusResponse,
            OperateCode.ControlFloorHeatingModuleStatusResponse,
        ):
            # Verified against HDL Buspro Setup Tool's decompiled FH.cs/
            # frmFH.cs (arayWorkControl, copied from the same two opcodes'
            # response bytes): the read response (0x1C5F) and the status
            # broadcast after a write (0x1C5D) share one layout:
            #   [channel, work, temp_type, mode, normal, day, night, away,
            #    ?, current_temperature, valve, heating_output(%), ...]
            if len(telegram.payload) < 10:
                return
            if self._channel_number is not None and telegram.payload[0] != self._channel_number:
                return

            work = telegram.payload[1]
            self._status = 1 if (work & 0x0F) else 0
            work_raw = (work >> 4) & 0x0F
            self._work_type = WorkType(work_raw) if work_raw in _WORK_TYPE_VALUES else WorkType.Heating
            self._temperature_type = telegram.payload[2]
            self._mode = telegram.payload[3]
            self._normal_temperature = telegram.payload[4]
            self._day_temperature = telegram.payload[5]
            self._night_temperature = telegram.payload[6]
            self._away_temperature = telegram.payload[7]
            # Sign-magnitude byte, per the Setup Tool's own decode of this
            # same field (frmFH.cs: high bit set -> negative, low 7 bits ->
            # magnitude, with raw 128 special-cased to 0 - already covered
            # by decode_sign_magnitude_byte since -(0) == 0). Was read as a
            # plain unsigned byte here, unlike every other current-
            # temperature field in this file.
            self._current_temperature = Generics.decode_sign_magnitude_byte(telegram.payload[9])
            if len(telegram.payload) > 10:
                self._valve = telegram.payload[10]
            self._status_received = True
            self._on_confirmed_update()

        elif telegram.operate_code == OperateCode.ReadFloorHeatingTemperatureNewResponse:
            if len(telegram.payload) < 5:
                return
            if self._channel_number is not None and telegram.payload[0] != self._channel_number:
                return
            try:
                self._current_temperature = struct.unpack("<f", bytes(telegram.payload[1:5]))[0]
                self._on_confirmed_update()
            except Exception:
                pass

        elif telegram.operate_code == OperateCode.ReadFloorHeatingTemperatureLegacyResponse:
            if len(telegram.payload) < 2:
                return
            if self._channel_number is not None and telegram.payload[0] != self._channel_number:
                return
            self._current_temperature = Generics.decode_sign_magnitude_byte(telegram.payload[1])
            self._on_confirmed_update()

        elif telegram.operate_code == OperateCode.BroadcastTemperatureResponse:
            if len(telegram.payload) >= 2:
                # A module broadcasts one temperature per sensor channel;
                # only take this channel's. See Generics.decode_broadcast_
                # temperature for the two confirmed payload forms.
                if self._channel_number is not None and telegram.payload[0] != self._channel_number:
                    return
                temperature = Generics.decode_broadcast_temperature(telegram.payload)
                if temperature is not None:
                    self._current_temperature = temperature
                    self._on_confirmed_update()

    async def read_status(self, dedup=True):
        if self._device_type == FloorHeatingDeviceType.Module:
            req = _ReadFloorHeatingModuleStatus(self._buspro)
            req.subnet_id, req.device_id = self._device_address
            req.channel_number = self._channel_number
            await req.send(dedup=dedup)
        else:
            req = _ReadFloorHeatingStatus(self._buspro)
            req.subnet_id, req.device_id = self._device_address
            await req.send(dedup=dedup)

    async def control_heating_status(self, floor_heating_status: ControlFloorHeatingStatus):
        """Read the current status, then write it back with the requested
        changes applied (the write is sent from the read response).

        With confirmation enabled this waits for the device's control
        response, repeating the read and write on timeout.
        """
        await self._send_confirmed(
            "floor heating status",
            lambda: self._start_heating_control(floor_heating_status),
            self._is_heating_confirmation,
        )

    def _is_heating_confirmation(self, telegram):
        payload = telegram.payload
        if payload is None:
            return False
        if self._device_type == FloorHeatingDeviceType.Module:
            return (
                telegram.operate_code == OperateCode.ControlFloorHeatingModuleStatusResponse
                and len(payload) >= 10
                and (self._channel_number is None or payload[0] == self._channel_number)
            )
        return (
            telegram.operate_code == OperateCode.ControlFloorHeatingStatusResponse
            and len(payload) >= 8
            and payload[0] == SuccessOrFailure.Success.value[0]
        )

    async def _start_heating_control(self, floor_heating_status):
        # A retry must not leave the previous attempt's read callback behind:
        # a late read response would then trigger a second write.
        for callback in (
            self._telegram_received_control_module_cb,
            self._telegram_received_control_dlp_cb,
        ):
            try:
                self.unregister_telegram_received_cb(callback, floor_heating_status)
            except ValueError:
                pass
        # The read drives the write, so it must not be dropped as a repeat
        # of a recent status read.
        if self._device_type == FloorHeatingDeviceType.Module:
            self.register_telegram_received_cb(self._telegram_received_control_module_cb, floor_heating_status)
            req = _ReadFloorHeatingModuleStatus(self._buspro)
            req.subnet_id, req.device_id = self._device_address
            req.channel_number = self._channel_number
            await req.send(dedup=False)
        else:
            self.register_telegram_received_cb(self._telegram_received_control_dlp_cb, floor_heating_status)
            req = _ReadFloorHeatingStatus(self._buspro)
            req.subnet_id, req.device_id = self._device_address
            await req.send(dedup=False)

    def _telegram_received_control_dlp_cb(self, telegram, floor_heating_status):
        if telegram.operate_code != OperateCode.ReadFloorHeatingStatusResponse:
            return

        self.unregister_telegram_received_cb(self._telegram_received_control_dlp_cb, floor_heating_status)

        if len(telegram.payload) < 8:
            return

        temperature_type = telegram.payload[0]
        status = telegram.payload[2]
        mode = telegram.payload[3]
        normal_temperature = telegram.payload[4]
        day_temperature = telegram.payload[5]
        night_temperature = telegram.payload[6]
        away_temperature = telegram.payload[7]

        if floor_heating_status.temperature_type is not None:
            temperature_type = floor_heating_status.temperature_type
        if floor_heating_status.status is not None:
            status = floor_heating_status.status
        if floor_heating_status.mode is not None:
            mode = floor_heating_status.mode
        if floor_heating_status.normal_temperature is not None:
            normal_temperature = floor_heating_status.normal_temperature
        if floor_heating_status.day_temperature is not None:
            day_temperature = floor_heating_status.day_temperature
        if floor_heating_status.night_temperature is not None:
            night_temperature = floor_heating_status.night_temperature
        if floor_heating_status.away_temperature is not None:
            away_temperature = floor_heating_status.away_temperature

        ctrl = _ControlFloorHeatingStatus(self._buspro)
        ctrl.subnet_id, ctrl.device_id = self._device_address
        ctrl.temperature_type = temperature_type
        ctrl.status = status
        ctrl.mode = mode
        ctrl.normal_temperature = normal_temperature
        ctrl.day_temperature = day_temperature
        ctrl.night_temperature = night_temperature
        ctrl.away_temperature = away_temperature

        async def send_control():
            await ctrl.send()

        self._spawn(send_control())

    def _telegram_received_control_module_cb(self, telegram, floor_heating_status):
        if telegram.operate_code != OperateCode.ReadFloorHeatingModuleStatusResponse:
            return
        if len(telegram.payload) < 10:
            return
        if self._channel_number is not None and telegram.payload[0] != self._channel_number:
            return

        self.unregister_telegram_received_cb(self._telegram_received_control_module_cb, floor_heating_status)

        work = telegram.payload[1]
        temperature_type = telegram.payload[2]
        mode = telegram.payload[3]
        normal_temperature = telegram.payload[4]
        day_temperature = telegram.payload[5]
        night_temperature = telegram.payload[6]
        away_temperature = telegram.payload[7]

        status = 1 if (work & 0x0F) else 0
        work_raw = (work >> 4) & 0x0F
        current_work_type = WorkType(work_raw) if work_raw in _WORK_TYPE_VALUES else WorkType.Heating

        if floor_heating_status.temperature_type is not None:
            temperature_type = floor_heating_status.temperature_type
        if floor_heating_status.status is not None:
            status = floor_heating_status.status
        if floor_heating_status.mode is not None:
            mode = floor_heating_status.mode
        if floor_heating_status.normal_temperature is not None:
            normal_temperature = floor_heating_status.normal_temperature
        if floor_heating_status.day_temperature is not None:
            day_temperature = floor_heating_status.day_temperature
        if floor_heating_status.night_temperature is not None:
            night_temperature = floor_heating_status.night_temperature
        if floor_heating_status.away_temperature is not None:
            away_temperature = floor_heating_status.away_temperature

        target_work_type = floor_heating_status.work_type if floor_heating_status.work_type is not None else current_work_type

        ctrl = _ControlFloorHeatingModuleStatus(self._buspro)
        ctrl.subnet_id, ctrl.device_id = self._device_address
        ctrl.channel_number = self._channel_number
        ctrl.work = (target_work_type.value << 4) | (1 if status else 0)
        ctrl.temperature_type = temperature_type
        ctrl.mode = mode
        ctrl.normal_temperature = normal_temperature
        ctrl.day_temperature = day_temperature
        ctrl.night_temperature = night_temperature
        ctrl.away_temperature = away_temperature

        async def send_control():
            await ctrl.send()

        self._spawn(send_control())

    def _call_read_current_status(self, run_from_init=False):
        async def read_current_status():
            if not run_from_init:
                await self.read_status()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(
                lambda: self.read_status(dedup=False), lambda: self._status_received
            )

        self._spawn(read_current_status())

    @property
    def unit_of_measurement(self):
        generics = Generics()
        return generics.get_enum_value(TemperatureType, self._temperature_type)

    @property
    def is_on(self):
        return self._status == 1

    @property
    def mode(self):
        return self._mode

    @property
    def work_type(self):
        return self._work_type

    @property
    def temperature(self):
        return self._current_temperature

    @property
    def device_identifier(self):
        channel = f".{self._channel_number}" if self._channel_number is not None else ""
        return f"{self._device_address}{channel}"

    @property
    def target_temperature(self):
        if self._mode == TemperatureMode.Normal.value:
            return self._normal_temperature
        if self._mode == TemperatureMode.Day.value:
            return self._day_temperature
        if self._mode == TemperatureMode.Away.value:
            return self._away_temperature
        if self._mode == TemperatureMode.Night.value:
            return self._night_temperature
        return self._normal_temperature
