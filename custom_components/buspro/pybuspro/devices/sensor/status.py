import asyncio
import logging

from ..control import _ReadSensorStatus, _ReadStatusOfUniversalSwitch, _ReadStatusOfChannels, _ReadFloorHeatingStatus, \
    _ReadDryContactStatus, _ReadSensorsInOneStatus
from ...helpers.generics import Generics
from ..device import Device, read_until_answered, startup_read_delay
from ...helpers.enums import *

_LOGGER = logging.getLogger(__name__)

# Independently-pollable multisensor capabilities. A telegram that refreshes
# only some of these (e.g. a temperature-only broadcast) must stamp only
# those fields' own freshness, never every field - confirmed live that a
# frequent temperature broadcast otherwise starves illuminance's own
# reconcile poll forever, by making bus_state.is_confirmed_within() look
# falsely fresh for a field the telegram never actually touched.
TEMPERATURE_FIELD = "temperature"
ILLUMINANCE_FIELD = "illuminance"
HUMIDITY_FIELD = "humidity"
MOTION_FIELD = "motion"
DRY_CONTACT_1_FIELD = "dry_contact_1"
DRY_CONTACT_2_FIELD = "dry_contact_2"
# Fields a full sensors-in-one/8in1-style joint read refreshes together.
_JOINT_READ_FIELDS = (
    TEMPERATURE_FIELD,
    ILLUMINANCE_FIELD,
    MOTION_FIELD,
    DRY_CONTACT_1_FIELD,
    DRY_CONTACT_2_FIELD,
)


class Sensor(Device):
    def __init__(self, buspro, device_address, universal_switch_number=None, channel_number=None, device=None,
                 switch_number=None, motion_uv_switch=None, name="", delay_read_current_state_seconds=0):
        super().__init__(buspro, device_address, name)

        self._buspro = buspro
        self._device_address = device_address
        self._universal_switch_number = universal_switch_number
        self._channel_number = channel_number
        self._name = name
        self._device = device
        self._switch_number = switch_number
        self._motion_uv_switch = motion_uv_switch

        self._current_temperature = None
        self._current_humidity = None
        self._brightness = None
        self._motion_sensor = None
        self._sonic = None
        self._dry_contact_1_status = None
        self._dry_contact_2_status = None
        self._universal_switch_status = OnOffStatus.OFF
        self._channel_status = 0
        self._switch_status = 0
        self._closed = False

        self.register_telegram_received_cb(self._telegram_received_cb)
        self._call_read_current_status_of_sensor(run_from_init=True)

    def _mark_updated(self, *fields):
        """Record that a status telegram arrived (stops the startup retry),
        stamp bus-wide confirmation for exactly the capabilities this
        telegram actually refreshed, and tell entities to refresh.

        No ``fields`` stamps the whole device (a single-capability use of
        this class, e.g. a plain channel/dry-contact reader, where there is
        nothing else to conflate with). One or more ``fields`` stamps each
        capability's own identifier instead - see the module docstring
        above ``_JOINT_READ_FIELDS``.
        """
        self._status_received = True
        if not fields:
            self._on_confirmed_update()
            return
        for field in fields:
            self._on_confirmed_update(identifier=f"{self.device_identifier}-{field}")

    def _telegram_received_cb(self, telegram):
        # Several branches index fixed payload offsets; a short/malformed frame
        # would otherwise raise IndexError. Ignore such frames quietly.
        try:
            self._handle_telegram(telegram)
        except IndexError:
            _LOGGER.debug("Ignoring short sensor telegram: %s", telegram)

    def _handle_telegram(self, telegram):
        if telegram.operate_code == OperateCode.ReadSensorStatusResponse:
            if len(telegram.payload) < 8:
                return
            success_or_fail = telegram.payload[0]
            if self._is_response_for_client(telegram):
                # 12in1/8in1 "Read status feedback" (0x1646), same frame
                # family/offset as every other branch below.
                self._current_temperature = Generics.decode_8in1_temperature(telegram.payload[1])
            self._motion_sensor = telegram.payload[4]
            self._sonic = telegram.payload[5]
            self._dry_contact_1_status = telegram.payload[6]
            self._dry_contact_2_status = telegram.payload[7]
            if success_or_fail == SuccessOrFailure.Success.value[0]:
                self._brightness = Generics.decode_big_endian_u16(
                    telegram.payload[2], telegram.payload[3]
                )
                self._mark_updated(*_JOINT_READ_FIELDS)

        elif telegram.operate_code == OperateCode.ReadSensorsInOneStatusResponse:
            if len(telegram.payload) < 10:
                return
            if self._is_response_for_client(telegram):
                # The 0xE3E5 broadcast sends the actual value already, so
                # only this polled frame needs the offset. Confirmed on
                # HDL-MSP02.4C: raw 49 -> 29 C.
                self._current_temperature = Generics.decode_8in1_temperature(telegram.payload[1])
            # 0xFF marks "no humidity sensor" on this frame (e.g. MSP02.4C).
            humidity = telegram.payload[4]
            self._current_humidity = None if humidity == 0xFF else humidity
            self._motion_sensor = telegram.payload[7]
            self._dry_contact_1_status = telegram.payload[8]
            self._dry_contact_2_status = telegram.payload[9]

            self._brightness = Generics.decode_big_endian_u16(
                telegram.payload[2], telegram.payload[3]
            )

            self._mark_updated(*_JOINT_READ_FIELDS, HUMIDITY_FIELD)

        elif telegram.operate_code == OperateCode.BroadcastSensorStatusResponse:
            # Same frame layout/offset as ReadSensorStatusResponse above,
            # minus its leading success/fail byte - the same device, same
            # encoding, just sent unsolicited instead of in reply to a
            # poll. Left unsubtracted since the fork's first commit, this
            # made every broadcast show 20C high (e.g. raw 33 ->
            # incorrectly displayed as 33C instead of the correct 13C),
            # confirmed live against a known-correct room temperature.
            self._current_temperature = Generics.decode_8in1_temperature(telegram.payload[0])
            self._motion_sensor = telegram.payload[3]
            self._sonic = telegram.payload[4]
            self._dry_contact_1_status = telegram.payload[5]
            self._dry_contact_2_status = telegram.payload[6]
            self._brightness = Generics.decode_big_endian_u16(
                telegram.payload[1], telegram.payload[2]
            )
            self._mark_updated(*_JOINT_READ_FIELDS)

        elif telegram.operate_code == OperateCode.BroadcastSensorStatusAutoResponse:
            # Same fix as BroadcastSensorStatusResponse above - identical
            # frame layout, same missing offset.
            self._current_temperature = Generics.decode_8in1_temperature(telegram.payload[0])

            self._motion_sensor = telegram.payload[3]
            self._sonic = telegram.payload[4]
            self._dry_contact_1_status = telegram.payload[5]
            self._dry_contact_2_status = telegram.payload[6]
            self._brightness = Generics.decode_big_endian_u16(
                telegram.payload[1], telegram.payload[2]
            )
            self._mark_updated(*_JOINT_READ_FIELDS)

        elif telegram.operate_code == OperateCode.ReadFloorHeatingStatusResponse:
            # Sign-magnitude byte per HDL's "Floor heating: Read status
            # feedback" (0x1945) spec - see climate.py's own handler for the
            # same opcode.
            self._current_temperature = Generics.decode_sign_magnitude_byte(telegram.payload[1])
            self._mark_updated(TEMPERATURE_FIELD)

        elif telegram.operate_code == OperateCode.BroadcastTemperatureResponse:
            # 0xE3E5, shared with climate.py's own ambient-sensor handler
            # for the same opcode - see Generics.decode_broadcast_temperature
            # for the long-form (float32)/short-form (sign-magnitude byte)
            # quirk, confirmed against the Setup Tool's own live decoder.
            self._current_temperature = Generics.decode_broadcast_temperature(
                telegram.payload
            )
            self._mark_updated(TEMPERATURE_FIELD)

        elif telegram.operate_code == OperateCode.BroadcastLuminanceResponse:
            # 0xE441 is named "ReadAnalogValueACK" in HDL's own Setup Tool
            # source, not anything illuminance-specific - and confirmed
            # live, repeatedly, across many devices: its trailing 4 bytes
            # always exactly equal that same device's own
            # BroadcastTemperatureResponse value (decoded as a
            # little-endian IEEE754 float32, e.g. [0,0,184,65] -> 23.0),
            # never lux. Treating it as brightness was corrupting
            # illuminance with duplicated temperature data - and even
            # worse, its frequent firing was perpetually starving
            # illuminance's real source (the explicit sensors-in-one poll)
            # by making bus_state.is_confirmed_within() think illuminance
            # was already fresh. A genuine no-op now: it carries nothing
            # BroadcastTemperatureResponse doesn't already provide
            # correctly.
            pass

        elif telegram.operate_code == OperateCode.ReadStatusOfUniversalSwitchResponse:
            switch_number = telegram.payload[0]
            universal_switch_status = telegram.payload[1]

            if switch_number == self._universal_switch_number:
                self._universal_switch_status = universal_switch_status
                # Not part of the multisensor capability scheme (a
                # standalone universal-switch-as-sensor usage never
                # combines with one) - nothing else to conflate here.
                self._mark_updated()
            if self._update_motion_from_uv(telegram, switch_number, universal_switch_status):
                self._mark_updated(MOTION_FIELD)

        elif telegram.operate_code == OperateCode.BroadcastStatusOfUniversalSwitch:
            payload = telegram.payload
            if not payload:
                return
            # payload = [count, status_1, status_2, ...]; only trust switch
            # numbers the frame actually carries.
            #
            # UNRESOLVED (code audit): the official PDF phrases this opcode
            # as "Status of each switch(n B) ... n: means how many switches"
            # - the same wording it uses for sibling broadcast opcodes
            # (0xF12F, 0xF036, 0xE3E4) that do NOT have a leading count
            # byte, unlike opcodes phrased "X total number(1B); ... of each
            # X(n B)" (e.g. 0x0034) which do. That phrasing pattern is the
            # only evidence found either way - no parsing code for this
            # specific opcode exists in the decompiled Setup Tool source
            # (checked the sensor forms and the whole receive-dispatch
            # switch in HDLUDP.cs). If there truly is no leading count byte,
            # ``payload[0]`` is actually switch 1's own status (not a
            # count) and every switch below is off by one. Left as-is since
            # neither source gives decisive, non-guessed confirmation; a
            # live capture of this broadcast from a device with a known
            # switch count would settle it.
            available = min(payload[0], len(payload) - 1)
            if (
                self._universal_switch_number is not None
                and self._universal_switch_number <= available
            ):
                self._universal_switch_status = payload[self._universal_switch_number]
                self._mark_updated()
            if (
                self._motion_uv_switch is not None
                and self._motion_uv_switch <= available
                and self._update_motion_from_uv(
                    telegram,
                    self._motion_uv_switch,
                    payload[self._motion_uv_switch],
                )
            ):
                self._mark_updated(MOTION_FIELD)

        elif telegram.operate_code == OperateCode.UniversalSwitchControlResponse:
            switch_number = telegram.payload[0]
            universal_switch_status = telegram.payload[1]

            if switch_number == self._universal_switch_number:
                self._universal_switch_status = universal_switch_status
                self._mark_updated()
            elif self._update_motion_from_uv(telegram, switch_number, universal_switch_status):
                self._mark_updated(MOTION_FIELD)

        elif telegram.operate_code == OperateCode.ReadStatusOfChannelsResponse:
            if self._channel_number is None:
                _LOGGER.warning("Sensor channel number is not set, ignoring telegram")
                return
            if self._channel_number <= telegram.payload[0]:
                self._channel_status = telegram.payload[self._channel_number]
                self._mark_updated()

        elif telegram.operate_code == OperateCode.SingleChannelControlResponse:
            if self._channel_number == telegram.payload[0]:
                # if telegram.payload[1] == SuccessOrFailure.Success::
                self._channel_status = telegram.payload[2]
                self._mark_updated()

        elif telegram.operate_code == OperateCode.ReadDryContactStatusResponse:
            if self._switch_number == telegram.payload[1]:
                self._switch_status = telegram.payload[2]
                self._mark_updated()

    def _is_response_for_client(self, telegram):
        return tuple(telegram.target_address or ()) == self._buspro.client_address

    def _is_from_device(self, telegram):
        return tuple(telegram.source_address or ()) == tuple(self._device_address)

    def _update_motion_from_uv(self, telegram, switch_number, status):
        """Mirror the motion UV switch into the PIR state.

        Some multisensors (e.g. HDL-MSP02.4C) report motion via a UV switch
        (0xE01D / 0xE017 / 0xE019) in addition to the polled 0x1605 frame, so
        tracking it gives real-time motion without waiting for the next poll.
        Only frames sent by the sensor itself count: the bus also dispatches
        frames merely *targeted* at this address. The sensor cannot tell a
        PIR-driven UV change from one forced by another panel, so a forced
        change shows as motion until the next poll corrects it.
        """
        if (
            self._motion_uv_switch is None
            or switch_number != self._motion_uv_switch
            or not self._is_from_device(telegram)
        ):
            return False
        self._motion_sensor = status
        return True

    @property
    def motion_uv_switch(self):
        return self._motion_uv_switch

    @motion_uv_switch.setter
    def motion_uv_switch(self, value):
        self._motion_uv_switch = value

    async def read_sensor_status(self):
        if self._universal_switch_number is not None:
            rsous = _ReadStatusOfUniversalSwitch(self._buspro)
            rsous.subnet_id, rsous.device_id = self._device_address
            rsous.switch_number = self._universal_switch_number
            await rsous.send()
        elif self._channel_number is not None:
            rsoc = _ReadStatusOfChannels(self._buspro)
            rsoc.subnet_id, rsoc.device_id = self._device_address
            await rsoc.send()
        elif self._device is not None and self._device == "dlp":
            rfhs = _ReadFloorHeatingStatus(self._buspro)
            rfhs.subnet_id, rfhs.device_id = self._device_address
            await rfhs.send()
        elif self._device is not None and self._device == "dry_contact":
            rdcs = _ReadDryContactStatus(self._buspro)
            rdcs.subnet_id, rdcs.device_id = self._device_address
            rdcs.switch_number = self._switch_number
            await rdcs.send()
        elif self._device is not None and self._device == "sensors_in_one":
            rsios = _ReadSensorsInOneStatus(self._buspro)
            rsios.subnet_id, rsios.device_id = self._device_address
            await rsios.send()
        else:
            rss = _ReadSensorStatus(self._buspro)
            rss.subnet_id, rss.device_id = self._device_address
            await rss.send()

    @property
    def temperature(self):
        return self._current_temperature

    @property
    def brightness(self):
        return self._brightness

    @property
    def humidity(self):
        return self._current_humidity

    @property
    def movement(self):
        vals = [self._motion_sensor, self._sonic]
        if all(v is None for v in vals):
            return None
        return any((v or 0) != 0 for v in vals)

    @property
    def dry_contact_1_is_on(self):
        if self._dry_contact_1_status == 1:
            return True
        else:
            return False

    @property
    def dry_contact_2_is_on(self):
        if self._dry_contact_2_status == 1:
            return True
        else:
            return False

    @property
    def universal_switch_is_on(self):
        if self._universal_switch_status == 1:
            return True
        else:
            return False

    @property
    def single_channel_is_on(self):
        if self._channel_status > 0:
            return True
        else:
            return False

    @property
    def switch_status(self):
        if self._switch_status == 1:
            return True
        else:
            return False

    @property
    def device_identifier(self):
        return f"{self._device_address}-{self._universal_switch_number}-{self._channel_number}-{self._switch_number}"

    def close(self):
        """Detach this device from the bus and cancel pending tasks."""
        if self._closed:
            return
        self._closed = True
        super().close()
        try:
            self.unregister_telegram_received_cb(self._telegram_received_cb)
        except ValueError:
            pass

    def _call_read_current_status_of_sensor(self, run_from_init=False):

        async def read_current_status_of_sensor():
            if not run_from_init:
                await self.read_sensor_status()
                return
            await asyncio.sleep(startup_read_delay(self._device_address, base=5))
            await read_until_answered(self.read_sensor_status, lambda: self._status_received)

        self._spawn(read_current_status_of_sensor())
