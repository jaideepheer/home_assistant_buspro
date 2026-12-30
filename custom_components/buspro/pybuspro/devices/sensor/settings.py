"""Configuration of HDL sensors-in-one multisensors.

Decoded from HDL Buspro Setup Tool captures (HDL-MSP02.4C, HDL-MSP07M.4C).
Every block is read with an empty request whose reply is ``[0xF8, *block]``
and written with ``block`` as payload, acknowledged with ``[0xF8]``.

``pir`` (0x1600/0x1602, 14 bytes)
    ``b0`` temperature compensation, ``b1`` illuminance compensation (both
    sign-magnitude: ``0x84`` == -4), ``b12`` PIR sensitivity in percent.
    Bytes 6..11 and 13 are not round-tripped: the device reads back e.g.
    ``02 03 00 00 00 00 .. 00`` but the Setup Tool always writes
    ``02 05 02 02 02 00 .. <flag>`` (flag is model specific), and a read after
    such a write still returns the old values. Writes copy the Setup Tool.

``enable`` (0x161C/0x161E, 11 bytes read, 12 bytes written)
    One 0/1 byte per "Enable setting" checkbox, see ``FIELDS``. The READ
    length is 11 (live-capture confirmed, see ``ENABLE_BLOCK`` below); the
    WRITE length is still 12, the same "decompiled write sends more than
    the read ever gives back" pattern as ``enable_12in1`` and
    ``compensation_12in1`` below - see ``WRITE_PAD_LENGTH``.

``broadcast`` (0x16B3/0x16B5, 1 byte)
    "Sensor broadcast enable".

``indicator`` (0xDB3E/0xDB3C, 3 bytes)
    ``02, PIR LED, working status LED``. Shared verbatim with the 12in1
    family too (frm12in1.cs's own LED checklist reads this same opcode) -
    live capture against a 12in1 device (100.240) confirmed the identical
    3-byte shape, so no separate 12in1 block was needed here.

``constant_lighting`` (0x16A9/0x16AB, 9 bytes)
    ``b0`` enable, ``b1..b2`` target lux (big endian), ``b4`` KP %,
    ``b6`` KI %, ``b7`` control cycle in 0.1 s, ``b8`` minimum dimming %.
    ``b3``/``b5`` were always 0 and are kept as read.

``compensation_12in1`` (0x1641/0x1643, 4 bytes)
    The 12in1 sensor family's own temperature/illuminance compensation -
    a different opcode than ``pir``'s (used by a different hardware
    family), same sign-magnitude encoding. See enums.py for why this
    block has no confirmed write-ack opcode and what ``write()`` does
    about that.

``enable_12in1`` (0x165E/0x1660, 7 bytes read, 9 bytes written)
    The 12in1 sensor family's own "Enable sensors" block - the 12in1
    counterpart of ``enable`` above, different opcode and byte layout
    (PIR is index 2 here, not index 5). See ``FIELDS`` and enums.py. The
    READ length is 7, not the 9 the decompiled Sensor_12in1.cs's
    ``EnableSensors`` array implied: live capture against two real
    devices (100.240, 100.129) both answered with exactly
    ``[success, d0..d6]`` - indices 7 (UV switch 2) and 8 (logic
    condition) never come back on the wire, same "decompiled source
    overstates the real length" pattern as ``enable`` and
    ``compensation_12in1`` above. The WRITE length is still 9, though:
    Sensor_12in1.cs's own write path sends the full array regardless -
    see ``WRITE_PAD_LENGTH`` below for how ``build_write_payload`` zero-
    pads the two bytes a write can't otherwise supply a real value for.

``sensitivity_12in1`` (0x166E/0x1670, 2 bytes)
    The 12in1 sensor family's PIR/ultrasonic sensitivity, ``b0``/``b1``.
    UNLIKE the other two 12in1 blocks above, this length has NOT been
    live-verified against a real device - it is decompiled-source-only
    (Sensor_12in1.cs's ``Array.Copy(myReceiveTmp.myRevBuf, 26,
    ParamSensors, 2, 2)``). ``compensation_12in1`` and ``enable_12in1``
    both turned out shorter on the wire than the decompiled source
    implied, so treat 2 bytes here with the same suspicion until a live
    capture confirms or corrects it. See ``SENSITIVITY_12IN1_BLOCK`` and
    enums.py for the full opcode sourcing.

``relay_1_setup_12in1`` / ``relay_2_setup_12in1`` (0x167E/0x167F, write
0x1680, 8 bytes)
    The 12in1 sensor module's own 2 built-in relay/timer-cycle channels
    (``Sensor_12in1.cs``'s ``MyRelays[2]``/``RelaySetup.Setup``, a 20-byte
    array in the decompiled source, but only the first 8 bytes are ever
    actually read from or written to the wire - see below). ONE opcode
    pair for BOTH channels, not two: the request's payload is ``[channel]``
    (1 or 2, ``Sensor_12in1.cs:944-947,950``), the response is
    ``[0xF8, channel_echo, mode, open_delay, protect_time, on_hi, on_lo,
    off_hi, off_lo]`` (``Array.Copy(myReceiveTmp.myRevBuf, 26,
    Setup, 0, 8)``, ``Sensor_12in1.cs:959``). Byte layout, from
    ``frm12in1.cs``'s ``showRelayInfo()`` (lines 827-836) and
    ``rbRelay1_CheckedChanged``/``numOpen1_ValueChanged``/
    ``numProtect1``'s setters:

    - byte 0: a channel-number echo, assumed from ``Sensor_12in1.cs``'s own
      write path discarding whatever this byte read back and always
      substituting the literal channel number instead
      (``numArray14[0] = num11;``, ``Sensor_12in1.cs:474``, vs. the read's
      ``Array.Copy`` above starting at this same byte) - not independently
      confirmed, no FIELDS entry.
    - byte 1: mode, ``FLAG`` - 0 = "Normal mode" (``rbRelay1``), 1 =
      "Cycle mode" (``rbRelay2`` - the decompiled source actually spells
      it "Clycle mode", a typo, not copied into this module's naming).
      Modeled with ``True`` meaning cycle mode, a direct ``raw != 0``
      mapping (no inversion).
    - byte 2: open delay in tenths of a second, ``TENTHS`` (``Setup[2]/10``
      and ``Setup[2]%10`` are display-only tens/ones digits of the same
      raw byte, ``frm12in1.cs:831-832``) - the same encoding
      ``CONSTANT_LIGHTING_CYCLE`` already uses, range 0..25.5 (``numOpen1``
      capped at 25 in the UI, ``frm12in1.cs:1301``).
    - byte 3: protect time in whole seconds, a plain raw byte - NOT
      ``PERCENT`` (it is not a percentage), see the new ``RAW`` kind below.
      Only meaningful under 60 (``if (Setup[3] < 60) ...``,
      ``frm12in1.cs:833``); the entity enforces 0..59.
    - bytes 4-5 / 6-7: ON-duration / OFF-duration in whole seconds,
      big-endian 16-bit, ``UINT16`` (``frm12in1.cs:835-836``), clamped to
      3600 (1 hour) in the UI.

    Live on/off status: ``frm12in1.cs:845,868`` display ``Setup[8]`` (one
    byte past this 8-byte read), but nothing in ``Sensor_12in1.cs`` ever
    writes ``Setup[8]`` from the wire - only ``Setup[9]`` is set, from a
    completely different, *standard* read
    (``AddBufToSndList(dataPack, 51, ...)``, opcode 51 decimal = 0x0033 =
    the existing ``OperateCode.ReadStatusOfChannels``,
    ``Sensor_12in1.cs:966-969``, response indices 0/1 = relay 1/2 status).
    ``Setup[8]`` therefore looks like dead/stale decompiled-tool UI code,
    and the *real* live on/off status (and, symmetrically, on/off control)
    for these 2 relays round-trips through the same generic
    ``ReadStatusOfChannels``/``SingleChannelControl`` (0x0031-0x0034)
    mechanism every other channel-controlled device in this codebase
    already uses (``pybuspro/devices/switch.py``'s ``Switch`` class) -
    decompiled-source evidence only, not live-verified, but if true it
    means on/off control needs no new opcode at all and is a HA YAML
    ``switch`` configuration matter (``channel_number`` 1/2 at this
    device's address), not a change to this file. Deliberately NOT
    implemented here either way - see this module's own task history.

    Channel disambiguation on READ is inferred, not confirmed: both
    channels share the exact same read_response opcode, so
    ``_telegram_received_cb`` below picks between them by matching the
    reply's byte-0 echo against each block's own request channel number -
    the same echo-based correlation ``dimmer/settings.py``'s
    ``_BLOCK_BY_TYPE`` already relies on for its own shared-opcode blocks.
    If a live capture ever shows byte 0 is not actually a channel echo,
    this would misattribute one channel's data to the other's entities.

    NONE of this (opcodes, the 8-byte length, or the byte-0-is-a-channel-
    echo inference) has been live-verified against real hardware - every
    other 12in1 block in this file needed a live-capture correction after
    looking exactly this plausible from the decompiled source alone, so
    treat this block with at least that much suspicion.

The other blocks round-trip unchanged, so a write
echoes the block that was read with only the edited byte changed.

Audit notes (code-audit cross-check against the decompiled HDL Buspro Setup
Tool 2 source; left unfixed - UNRESOLVED, do not guess):

- ``enable``: the Setup Tool's own ``MiniSensor.cs`` has TWO different byte
  layouts for this block depending on device-type category. The layout
  above (byte0 temp, byte1 illum, byte5 PIR, byte6/7 dry contacts, byte8/9
  UV switches, byte10 logic) matches its non-humidity ("PIR"/"Ultrasonic")
  category exactly (``Sensor_7in1.cs``/``frm7in1.cs``, 1:1 byte=index). Its
  humidity-capable category inserts an extra "humidity sensor enable" byte
  at offset 2, shifting every byte from 5 onward by one (byte6 PIR, byte7/8
  dry contacts, byte9/10 UV switches, byte11 always 0 - no logic_condition
  support there). Both HDL-MSP02.4C and HDL-MSP07M.4C are deployed on this
  bus (see module docstring above); which Setup Tool category either one
  maps to could not be confirmed from the decompiled source (no literal
  "MSP02"/"MSP07" string exists in it) or the official PDF (this opcode
  isn't documented there at all). A live read of the enable block from an
  actual MSP07M.4C-class device, correlated with toggling a known switch
  (e.g. "dry contact 1 enable") in the HA UI and watching which physical
  capability changes, would settle this. The same category ambiguity
  applies to the WRITE length: MiniSensor.cs's non-humidity/non-MASLA/
  non-microwave categories (``dataPack2 = new byte[12]``) and
  Sensor_7in1.cs (also 12) agree on 12, but its "else" category
  (``dataPack2 = new byte[13]``, used when none of the other categories'
  device-type lists match) sends 13 - ``WRITE_PAD_LENGTH``'s 12 is only the
  floor confirmed across every branch, not a confirmed exact match for
  whichever category these two models actually are.
- ``pir``: byte2 is a real, unmodeled "humidity compensation" field on the
  humidity-capable category above (same sign-magnitude encoding as byte0/1).
  Byte13 ("flag is model specific" above) is actually forced to the same
  value as byte12 (not independently chosen) on that category's writes,
  while the non-humidity category round-trips byte13 from the last read
  instead of using a fixed flag at all - neither matches this module's
  single ``_write_flag``/``FLAG_INDEX`` model exactly. Same
  category-identification gap as ``enable`` above.
- ``constant_lighting``: KP/KI are a 2-byte big-endian register
  (byte3-4/byte5-6) in the decompiled source, not a 1-byte percent with
  unused neighbors - but the Setup Tool's own UI only ever sends values
  1-100, so the high byte is always 0 in every real case, making this
  module's 1-byte model produce byte-identical wire output for the whole
  practical range. No behavioral bug; noted for documentation accuracy only.
"""

import asyncio
import logging
from collections import namedtuple

from ..device import startup_read_delay
from ..settings_base import SettingsDevice
from ...helpers.enums import OperateCode, SuccessOrFailure

_LOGGER = logging.getLogger(__name__)

# ``read_payload`` defaults to empty: every block before the relay setup
# ones below is read with no payload at all. The relay setup blocks are
# the first to need a non-empty, per-block-fixed read request (the
# channel number) - see RELAY_1_SETUP_12IN1_BLOCK's comment.
_Block = namedtuple(
    "_Block", "read read_response write write_response length read_payload",
    defaults=[()],
)

PIR_BLOCK = "pir"
ENABLE_BLOCK = "enable"
BROADCAST_BLOCK = "broadcast"
INDICATOR_BLOCK = "indicator"
CONSTANT_LIGHTING_BLOCK = "constant_lighting"
COMPENSATION_12IN1_BLOCK = "compensation_12in1"
ENABLE_12IN1_BLOCK = "enable_12in1"
SENSITIVITY_12IN1_BLOCK = "sensitivity_12in1"
RELAY_1_SETUP_12IN1_BLOCK = "relay_1_setup_12in1"
RELAY_2_SETUP_12IN1_BLOCK = "relay_2_setup_12in1"

BLOCKS = {
    PIR_BLOCK: _Block(
        OperateCode.ReadSensorSettings,
        OperateCode.ReadSensorSettingsResponse,
        OperateCode.WriteSensorSettings,
        OperateCode.WriteSensorSettingsResponse,
        14,
    ),
    # 11, not 12: live-captured responses from two real devices (Kitchen
    # 100.115, Entrance 100.225) both arrived exactly one byte shorter
    # than the previously-assumed length - the real wire block only ever
    # carries bytes 0..10 (no field in FIELDS below maps to index 11
    # either). At 12, every real response was silently rejected by the
    # length check and the five "Enable * sensor" switches never loaded.
    # length=11 here is the READ length only - see WRITE_PAD_LENGTH below
    # for why a write still has to go out at 12 bytes.
    ENABLE_BLOCK: _Block(
        OperateCode.ReadSensorEnableSettings,
        OperateCode.ReadSensorEnableSettingsResponse,
        OperateCode.WriteSensorEnableSettings,
        OperateCode.WriteSensorEnableSettingsResponse,
        11,
    ),
    BROADCAST_BLOCK: _Block(
        OperateCode.ReadSensorBroadcast,
        OperateCode.ReadSensorBroadcastResponse,
        OperateCode.WriteSensorBroadcast,
        OperateCode.WriteSensorBroadcastResponse,
        1,
    ),
    INDICATOR_BLOCK: _Block(
        OperateCode.ReadSensorIndicators,
        OperateCode.ReadSensorIndicatorsResponse,
        OperateCode.WriteSensorIndicators,
        OperateCode.WriteSensorIndicatorsResponse,
        3,
    ),
    CONSTANT_LIGHTING_BLOCK: _Block(
        OperateCode.ReadConstantLighting,
        OperateCode.ReadConstantLightingResponse,
        OperateCode.WriteConstantLighting,
        OperateCode.WriteConstantLightingResponse,
        9,
    ),
    # write_response=None: a live write test (Sons Room, 100.240, see
    # enums.py) confirmed the real ack opcode genuinely collides with
    # BroadcastSensorStatusResponse (0x1644, same device, different
    # meaning) - deliberately left unwired to avoid a stray broadcast
    # being misread as a failed ack. write() below treats a None
    # write_response as "assume success, let the next scheduled read
    # confirm it" instead - the same live test confirmed this path
    # already works end-to-end (write took effect, re-read matched it).
    # length=1, not the 4 the decompiled Sensor_12in1.cs implied: live
    # capture against two real devices (100.240, 100.129) both answered
    # with exactly [success, 0] - one data byte, not four. Either this
    # firmware only ever reports the first field, or 0x1641 isn't quite
    # what Sensor_12in1.cs's ParamSensors read implied for this hardware
    # revision - unresolved, but the 1-byte reality is what to decode
    # against. illuminance_compensation_12in1 (which would have been
    # byte index 1) has no evidence of actually existing in this
    # response and is intentionally not in FIELDS below.
    COMPENSATION_12IN1_BLOCK: _Block(
        OperateCode.ReadSensor12in1Compensation,
        OperateCode.ReadSensor12in1CompensationResponse,
        OperateCode.WriteSensor12in1Compensation,
        None,
        1,
    ),
    # write_response=None: same reasoning as COMPENSATION_12IN1_BLOCK above
    # - no write-ack opcode has been captured/verified yet for this block
    # either, so write() takes the same "assume success, confirm on the
    # next scheduled read" path rather than guessing an ack opcode.
    # length=7, not the 9 the decompiled Sensor_12in1.cs implied - see the
    # module docstring's ``enable_12in1`` entry for the live-capture
    # evidence (indices 7/8 never come back).
    ENABLE_12IN1_BLOCK: _Block(
        OperateCode.ReadSensor12in1Enable,
        OperateCode.ReadSensor12in1EnableResponse,
        OperateCode.WriteSensor12in1Enable,
        None,
        7,
    ),
    # write_response=None: same reasoning as COMPENSATION_12IN1_BLOCK and
    # ENABLE_12IN1_BLOCK above - no write-ack opcode has been
    # captured/verified for 0x1670 either.
    # length=2: decompiled-source-only (Sensor_12in1.cs's
    # ``Array.Copy(myReceiveTmp.myRevBuf, 26, ParamSensors, 2, 2)``), NOT
    # yet live-verified against a real device - unlike COMPENSATION_12IN1_
    # BLOCK and ENABLE_12IN1_BLOCK, which both turned out shorter on the
    # wire than this same decompiled source implied before a live capture
    # corrected them. Treat this length with the same suspicion until a
    # live capture either confirms or corrects it.
    SENSITIVITY_12IN1_BLOCK: _Block(
        OperateCode.ReadSensor12in1Sensitivity,
        OperateCode.ReadSensor12in1SensitivityResponse,
        OperateCode.WriteSensor12in1Sensitivity,
        None,
        2,
    ),
    # write_response=None: same reasoning as the other 12in1 blocks above -
    # opcode 0x1681 is never checked anywhere in the decompiled source.
    # length=8 and the byte layout are decompiled-source-only, NOT live-
    # verified - see the module docstring's relay setup entry for the
    # full citation and the byte-0-channel-echo caveat in particular.
    # read_payload=(1,)/(2,): both channels share this exact opcode pair,
    # distinguished only by this leading channel-number request byte
    # (Sensor_12in1.cs:944-947,950) - see _telegram_received_cb below for
    # how the reply is routed back to the right one of these two blocks.
    RELAY_1_SETUP_12IN1_BLOCK: _Block(
        OperateCode.ReadSensor12in1RelaySetup,
        OperateCode.ReadSensor12in1RelaySetupResponse,
        OperateCode.WriteSensor12in1RelaySetup,
        None,
        8,
        (1,),
    ),
    RELAY_2_SETUP_12IN1_BLOCK: _Block(
        OperateCode.ReadSensor12in1RelaySetup,
        OperateCode.ReadSensor12in1RelaySetupResponse,
        OperateCode.WriteSensor12in1RelaySetup,
        None,
        8,
        (2,),
    ),
}

# Bytes 6..11 and 13 of the PIR block exactly as the Setup Tool writes them.
SETUP_TOOL_WRITE_BYTES = {6: 0x02, 7: 0x05, 8: 0x02, 9: 0x02, 10: 0x02, 11: 0x00}
FLAG_INDEX = 13

# Blocks whose WRITE payload the Setup Tool sends longer than what its own
# READ ever gives back - the mirror image of PIR_BLOCK's
# SETUP_TOOL_WRITE_BYTES above.
#
# ENABLE_BLOCK is the sensors-in-one family's own instance of this pattern:
# Sensor_7in1.cs's write path (`numArray2 = new byte[12];
# Array.Copy(EnableSensors, 0, numArray2, 0, 12);
# AddBufToSndList(numArray2, 5662, ...)`, the WriteSensorEnableSettings
# opcode 0x161E) always sends 12 bytes, even though the read response is
# only ever 11 (see ENABLE_BLOCK's own comment). Byte 11 has no checkbox
# that ever sets it in that file (frm7in1.cs only wires up indices 0-10),
# so it is zero-padded, same reasoning as the two 12in1 entries below.
# MiniSensor.cs's own write path for the same opcode (a different Setup
# Tool device-type category, used for HDL-MSP02.4C/HDL-MSP07M.4C class
# devices - see the module docstring's unresolved category-identification
# note) sends 12 or 13 bytes depending on device-type category, never
# fewer than 12; 12 is the floor confirmed across every branch of both
# files, so it is the safest citeable pad length without guessing which
# category applies. If a live capture ever shows writes need 13, this
# constant must grow to 13 to match.
#
# Sensor_12in1.cs's write path sends the
# full 9-byte EnableSensors array (`numArray4 = new byte[9]`,
# `AddBufToSndList(numArray4, 5728, ...)`) even though the read response
# is only ever 7 bytes (see ENABLE_12IN1_BLOCK's own comment) - so a write
# built from the 7 bytes we actually track must still be padded out to 9
# to match, rather than silently sending a short packet the real device
# write handler has never been confirmed to tolerate. Zero-padded (not a
# guessed real value) since neither of the two padding bytes (UV switch 2,
# logic condition) has a live-confirmed value or an exposed entity to
# write one from.
#
# COMPENSATION_12IN1_BLOCK is the same shape: Sensor_12in1.cs's write path
# (same source file, the ParamSensors[0:2] write right before the
# EnableSensors one above) allocates ``numArray5 = new byte[4]`` and only
# copies 2 real bytes into it, sending the array - i.e. a 4-byte write to
# 0x1643, trailing 2 bytes zero, even though the read response is only
# ever 1 byte (see COMPENSATION_12IN1_BLOCK's own comment). The illuminance
# byte (index 1) is zero-padded too, same reasoning as the enable block's
# padding: no live-confirmed value and no exposed entity for it.
WRITE_PAD_LENGTH = {
    ENABLE_BLOCK: 12,
    ENABLE_12IN1_BLOCK: 9,
    COMPENSATION_12IN1_BLOCK: 4,
}

# RELAY_1_SETUP_12IN1_BLOCK/RELAY_2_SETUP_12IN1_BLOCK's byte 0: forced to
# the block's own channel number on every write, the same "ignore
# whatever the read gave back" treatment PIR_BLOCK's SETUP_TOOL_WRITE_
# BYTES above gets - Sensor_12in1.cs's write path does the same
# (`numArray14[0] = num11;`, Sensor_12in1.cs:474, the literal channel
# number, not whatever Setup[0] held after the read). Reusing each
# block's own read_payload (the same channel number) rather than a
# separate table, since the two are the same value by construction.

TEMPERATURE_COMPENSATION = "temperature_compensation"
ILLUMINANCE_COMPENSATION = "illuminance_compensation"
# Same capability, but for a 12in1-family device (a different block/opcode -
# see COMPENSATION_12IN1_BLOCK); kept as a distinct field name since FIELDS
# is one flat, module-wide table and a field name can only point at one
# block. No illuminance_compensation_12in1: live capture showed this
# block is only 1 byte, with no evidence of a second (illuminance) field -
# see COMPENSATION_12IN1_BLOCK's own comment.
TEMPERATURE_COMPENSATION_12IN1 = "temperature_compensation_12in1"
PIR_SENSITIVITY = "pir_sensitivity"
# ENABLE_12IN1_BLOCK fields - the 12in1 family's own "Enable sensors"
# checkboxes (see ENABLE_12IN1_BLOCK's comment above for the byte layout,
# which differs from ENABLE_BLOCK's). Distinct field names from the
# sensors-in-one ones above since FIELDS is one flat, module-wide table
# and a field name can only point at one block. No uv_switch_2_12in1 or
# logic_condition_12in1 (what would have been indices 7/8): live capture
# showed this block is only 7 bytes, with no evidence either field
# actually comes back - see ENABLE_12IN1_BLOCK's own comment.
TEMPERATURE_SENSOR_12IN1 = "temperature_sensor_12in1"
ILLUMINANCE_SENSOR_12IN1 = "illuminance_sensor_12in1"
PIR_SENSOR_12IN1 = "pir_sensor_12in1"
ULTRASONIC_SENSOR_12IN1 = "ultrasonic_sensor_12in1"
DRY_CONTACT_1_12IN1 = "dry_contact_1_12in1"
DRY_CONTACT_2_12IN1 = "dry_contact_2_12in1"
UV_SWITCH_1_12IN1 = "uv_switch_1_12in1"
# SENSITIVITY_12IN1_BLOCK fields - the 12in1 family's own PIR/ultrasonic
# sensitivity (see SENSITIVITY_12IN1_BLOCK's comment above for the
# unverified-length caveat). Only PIR_SENSITIVITY_12IN1 is wired into any
# entity (number.py) - ULTRASONIC_SENSITIVITY_12IN1 is intentionally left
# unexposed, see catalog/sensor.py's "HDL-MS08M.4C" entry for why.
PIR_SENSITIVITY_12IN1 = "pir_sensitivity_12in1"
ULTRASONIC_SENSITIVITY_12IN1 = "ultrasonic_sensitivity_12in1"
# RELAY_1_SETUP_12IN1_BLOCK / RELAY_2_SETUP_12IN1_BLOCK fields - the 12in1
# family's own 2 built-in relay/timer-cycle channels (see the module
# docstring's relay setup entry for the full byte-index citations and the
# not-live-verified caveat). One constant per capability per channel,
# same convention as the enable-sensor fields above - FIELDS is one flat
# table and a field name can only point at one block. No field for byte 0
# (the channel-number echo) - not independently configurable, see the
# docstring.
RELAY_1_MODE = "relay_1_mode_12in1"
RELAY_1_OPEN_DELAY = "relay_1_open_delay_12in1"
RELAY_1_PROTECT_TIME = "relay_1_protect_time_12in1"
RELAY_1_ON_DURATION = "relay_1_on_duration_12in1"
RELAY_1_OFF_DURATION = "relay_1_off_duration_12in1"
RELAY_2_MODE = "relay_2_mode_12in1"
RELAY_2_OPEN_DELAY = "relay_2_open_delay_12in1"
RELAY_2_PROTECT_TIME = "relay_2_protect_time_12in1"
RELAY_2_ON_DURATION = "relay_2_on_duration_12in1"
RELAY_2_OFF_DURATION = "relay_2_off_duration_12in1"
SENSOR_BROADCAST = "sensor_broadcast"
TEMPERATURE_SENSOR = "temperature_sensor"
ILLUMINANCE_SENSOR = "illuminance_sensor"
PIR_SENSOR = "pir_sensor"
DRY_CONTACT_1 = "dry_contact_1"
DRY_CONTACT_2 = "dry_contact_2"
UV_SWITCH_1 = "uv_switch_1"
UV_SWITCH_2 = "uv_switch_2"
LOGIC_CONDITION = "logic_condition"
PIR_LED = "pir_led"
STATUS_LED = "status_led"
CONSTANT_LIGHTING = "constant_lighting"
CONSTANT_LIGHTING_LUX = "constant_lighting_lux"
CONSTANT_LIGHTING_CYCLE = "constant_lighting_cycle"
CONSTANT_LIGHTING_MIN_BRIGHTNESS = "constant_lighting_min_brightness"
CONSTANT_LIGHTING_KP = "constant_lighting_kp"
CONSTANT_LIGHTING_KI = "constant_lighting_ki"

# RAW: a plain, undecoded byte, same value()/build_write_payload() code
# path as PERCENT (the "else" branch below) but under an honest name for
# fields that are not actually a percentage - e.g. RELAY_*_PROTECT_TIME,
# which is whole seconds. The generic 0..100 clamp still applies; the
# entity narrows it further (to 0..59), same pattern as
# PIR_SENSITIVITY_12IN1's own entity-level narrowing of the shared
# PERCENT kind's 0..100.
SIGNED, PERCENT, FLAG, UINT16, TENTHS, RAW = (
    "signed", "percent", "flag", "uint16", "tenths", "raw",
)

# field -> (block, byte index, kind)
FIELDS = {
    TEMPERATURE_COMPENSATION: (PIR_BLOCK, 0, SIGNED),
    ILLUMINANCE_COMPENSATION: (PIR_BLOCK, 1, SIGNED),
    PIR_SENSITIVITY: (PIR_BLOCK, 12, PERCENT),
    TEMPERATURE_SENSOR: (ENABLE_BLOCK, 0, FLAG),
    ILLUMINANCE_SENSOR: (ENABLE_BLOCK, 1, FLAG),
    PIR_SENSOR: (ENABLE_BLOCK, 5, FLAG),
    DRY_CONTACT_1: (ENABLE_BLOCK, 6, FLAG),
    DRY_CONTACT_2: (ENABLE_BLOCK, 7, FLAG),
    UV_SWITCH_1: (ENABLE_BLOCK, 8, FLAG),
    UV_SWITCH_2: (ENABLE_BLOCK, 9, FLAG),
    LOGIC_CONDITION: (ENABLE_BLOCK, 10, FLAG),
    SENSOR_BROADCAST: (BROADCAST_BLOCK, 0, FLAG),
    PIR_LED: (INDICATOR_BLOCK, 1, FLAG),
    STATUS_LED: (INDICATOR_BLOCK, 2, FLAG),
    CONSTANT_LIGHTING: (CONSTANT_LIGHTING_BLOCK, 0, FLAG),
    CONSTANT_LIGHTING_LUX: (CONSTANT_LIGHTING_BLOCK, 1, UINT16),
    CONSTANT_LIGHTING_KP: (CONSTANT_LIGHTING_BLOCK, 4, PERCENT),
    CONSTANT_LIGHTING_KI: (CONSTANT_LIGHTING_BLOCK, 6, PERCENT),
    CONSTANT_LIGHTING_CYCLE: (CONSTANT_LIGHTING_BLOCK, 7, TENTHS),
    CONSTANT_LIGHTING_MIN_BRIGHTNESS: (CONSTANT_LIGHTING_BLOCK, 8, PERCENT),
    TEMPERATURE_COMPENSATION_12IN1: (COMPENSATION_12IN1_BLOCK, 0, SIGNED),
    TEMPERATURE_SENSOR_12IN1: (ENABLE_12IN1_BLOCK, 0, FLAG),
    ILLUMINANCE_SENSOR_12IN1: (ENABLE_12IN1_BLOCK, 1, FLAG),
    PIR_SENSOR_12IN1: (ENABLE_12IN1_BLOCK, 2, FLAG),
    ULTRASONIC_SENSOR_12IN1: (ENABLE_12IN1_BLOCK, 3, FLAG),
    DRY_CONTACT_1_12IN1: (ENABLE_12IN1_BLOCK, 4, FLAG),
    DRY_CONTACT_2_12IN1: (ENABLE_12IN1_BLOCK, 5, FLAG),
    UV_SWITCH_1_12IN1: (ENABLE_12IN1_BLOCK, 6, FLAG),
    # frm12in1.cs's sbSensitivity1/sbSensitivity2 HScrollBar controls both
    # set .Minimum=1 explicitly and never set .Maximum, i.e. they keep
    # WinForms' documented HScrollBar default Maximum of 100 - so the real
    # range is 1..100, not 0..100. Deliberately NOT special-cased in the
    # shared PERCENT kind below (which stays 0..100, as used by every
    # other PERCENT field): the 1..100 bound is enforced at the entity
    # level instead, the same way CONSTANT_LIGHTING_KP/KI's (1, 100)
    # number-entity range already does for a shared-PERCENT field above.
    PIR_SENSITIVITY_12IN1: (SENSITIVITY_12IN1_BLOCK, 0, PERCENT),
    ULTRASONIC_SENSITIVITY_12IN1: (SENSITIVITY_12IN1_BLOCK, 1, PERCENT),
    # Byte layout: see the module docstring's relay setup entry. Byte 0
    # (the channel-number echo) has no field - see there for why.
    RELAY_1_MODE: (RELAY_1_SETUP_12IN1_BLOCK, 1, FLAG),
    RELAY_1_OPEN_DELAY: (RELAY_1_SETUP_12IN1_BLOCK, 2, TENTHS),
    RELAY_1_PROTECT_TIME: (RELAY_1_SETUP_12IN1_BLOCK, 3, RAW),
    RELAY_1_ON_DURATION: (RELAY_1_SETUP_12IN1_BLOCK, 4, UINT16),
    RELAY_1_OFF_DURATION: (RELAY_1_SETUP_12IN1_BLOCK, 6, UINT16),
    RELAY_2_MODE: (RELAY_2_SETUP_12IN1_BLOCK, 1, FLAG),
    RELAY_2_OPEN_DELAY: (RELAY_2_SETUP_12IN1_BLOCK, 2, TENTHS),
    RELAY_2_PROTECT_TIME: (RELAY_2_SETUP_12IN1_BLOCK, 3, RAW),
    RELAY_2_ON_DURATION: (RELAY_2_SETUP_12IN1_BLOCK, 4, UINT16),
    RELAY_2_OFF_DURATION: (RELAY_2_SETUP_12IN1_BLOCK, 6, UINT16),
}

_SUCCESS = SuccessOrFailure.Success.value[0]
_READ_SPACING_SECONDS = 1
_RETRY_SECONDS = 60
_REFRESH_SECONDS = 30 * 60
_WRITE_TIMEOUT_SECONDS = 5
# Grace period before re-reading a block with no confirmed ack opcode
# (COMPENSATION_12IN1_BLOCK - see enums.py), long enough for the device to
# have processed the write; same order of magnitude as _READ_SPACING_SECONDS.
_NO_ACK_REREAD_DELAY_SECONDS = 1


def decode_sign_magnitude(value):
    """Bit 7 is the sign, bits 0..6 the magnitude."""
    magnitude = value & 0x7F
    return -magnitude if value & 0x80 else magnitude


def encode_sign_magnitude(value):
    value = int(value)
    if not -0x7F <= value <= 0x7F:
        raise ValueError(f"{value} is out of sign-magnitude range")
    return (0x80 | -value) if value < 0 else value


class SensorSettings(SettingsDevice):
    """Reads and writes the configuration blocks of one multisensor."""

    def __init__(self, buspro, device_address, write_flag=0):
        super().__init__(buspro, device_address)
        self._write_flag = write_flag
        self._blocks = {}
        self._write_lock = asyncio.Lock()
        self._write_ack = {}
        self._closed = False
        # A list per opcode, not a single name: RELAY_1_SETUP_12IN1_BLOCK
        # and RELAY_2_SETUP_12IN1_BLOCK share one read_response opcode
        # (see their own BLOCKS comment) - every other opcode still maps
        # to exactly one name, so this list is always a singleton for them.
        self._by_read_response = {}
        for name, block in BLOCKS.items():
            self._by_read_response.setdefault(block.read_response, []).append(name)
        # None (COMPENSATION_12IN1_BLOCK - no confirmed ack opcode, see
        # enums.py) is excluded rather than registered as a lookup key.
        self._by_write_response = {
            b.write_response: name
            for name, b in BLOCKS.items()
            if b.write_response is not None
        }
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._refresh_task = asyncio.ensure_future(self._refresh_loop())

    def _telegram_received_cb(self, telegram):
        if tuple(telegram.source_address or ()) != tuple(self._device_address):
            return
        payload = list(telegram.payload or ())
        names = self._by_read_response.get(telegram.operate_code)
        if names is not None:
            name = names[0] if len(names) == 1 else self._disambiguate(names, payload)
            if name is not None:
                length = BLOCKS[name].length
                if len(payload) < length + 1 or payload[0] != _SUCCESS:
                    return
                self._blocks[name] = payload[1 : length + 1]
                self._on_confirmed_update()
            return
        name = self._by_write_response.get(telegram.operate_code)
        if name is not None:
            success = bool(payload) and payload[0] == _SUCCESS
            self._resolve_ack(self._write_ack, name, success)

    @staticmethod
    def _disambiguate(names, payload):
        """Pick which of ``names`` (several blocks sharing one
        read_response opcode, e.g. RELAY_1_SETUP_12IN1_BLOCK/
        RELAY_2_SETUP_12IN1_BLOCK) a reply belongs to, by matching the
        instance-number byte each one's own ``read_payload`` sent against
        the reply's first data byte (``payload[1]``, right after the
        success byte) - the same echo-based correlation
        ``dimmer/settings.py``'s ``_BLOCK_BY_TYPE`` already relies on for
        its own shared-opcode blocks. NOT live-confirmed for this opcode -
        see RELAY_1_SETUP_12IN1_BLOCK's module-docstring entry for the
        inference this rests on and what happens if it is wrong."""
        if len(payload) < 2 or payload[0] != _SUCCESS:
            return None
        echo = payload[1]
        return next(
            (n for n in names if BLOCKS[n].read_payload and BLOCKS[n].read_payload[0] == echo),
            None,
        )

    async def read(self, block=None):
        """Read one block, or every block missing so far / all when refreshing."""
        names = [block] if block is not None else list(BLOCKS)
        await self._read_spaced(
            names,
            lambda name: (BLOCKS[name].read, list(BLOCKS[name].read_payload)),
            _READ_SPACING_SECONDS,
        )

    async def _refresh_loop(self):
        try:
            await asyncio.sleep(startup_read_delay(self._device_address, base=20))
            while not self._closed:
                await self.read()
                await asyncio.sleep(
                    _REFRESH_SECONDS
                    if len(self._blocks) == len(BLOCKS)
                    else _RETRY_SECONDS
                )
        except asyncio.CancelledError:
            pass

    def loaded(self, field):
        return FIELDS[field][0] in self._blocks

    def value(self, field):
        block, index, kind = FIELDS[field]
        data = self._blocks.get(block)
        if data is None:
            return None
        raw = data[index]
        if kind == SIGNED:
            return decode_sign_magnitude(raw)
        if kind == FLAG:
            return raw != 0
        if kind == UINT16:
            return (raw << 8) | data[index + 1]
        if kind == TENTHS:
            return raw / 10
        return raw

    def build_write_payload(self, field, value):
        """Return the write payload for ``field``'s block with it set to ``value``."""
        block, index, kind = FIELDS[field]
        if block not in self._blocks:
            raise RuntimeError("Sensor settings have not been read yet")
        data = list(self._blocks[block])
        if block == PIR_BLOCK:
            for byte_index, byte in SETUP_TOOL_WRITE_BYTES.items():
                data[byte_index] = byte
            data[FLAG_INDEX] = self._write_flag
        elif BLOCKS[block].read_payload:
            # RELAY_1_SETUP_12IN1_BLOCK/RELAY_2_SETUP_12IN1_BLOCK: force
            # byte 0 to this block's channel number on every write,
            # regardless of what the read gave back - see
            # WRITE_PAD_LENGTH's neighbouring comment for the citation.
            data[0] = BLOCKS[block].read_payload[0]
        if kind == SIGNED:
            data[index] = encode_sign_magnitude(value)
        elif kind == FLAG:
            data[index] = 1 if value else 0
        elif kind == UINT16:
            value = int(round(value))
            if not 0 <= value <= 0xFFFF:
                raise ValueError(f"{value} is out of range 0..65535")
            data[index], data[index + 1] = value >> 8, value & 0xFF
        elif kind == TENTHS:
            raw = int(round(value * 10))
            if not 0 <= raw <= 0xFF:
                raise ValueError(f"{value} is out of range 0..25.5")
            data[index] = raw
        else:
            value = int(round(value))
            if not 0 <= value <= 100:
                raise ValueError(f"{value} is out of range 0..100")
            data[index] = value
        pad_length = WRITE_PAD_LENGTH.get(block)
        if pad_length is not None and len(data) < pad_length:
            data.extend([0] * (pad_length - len(data)))
        return data

    async def write(self, field, value):
        """Write one setting; returns True once the device acknowledged it
        (or, for a block with no confirmed ack opcode, once the write was
        sent and a confirming re-read was scheduled - see enums.py)."""
        block, index, _kind = FIELDS[field]
        async with self._write_lock:
            payload = self.build_write_payload(field, value)
            if BLOCKS[block].write_response is None:
                await self._send(BLOCKS[block].write, payload)
                await asyncio.sleep(_NO_ACK_REREAD_DELAY_SECONDS)
                # width=2 for UINT16: RELAY_*_ON_DURATION/OFF_DURATION are
                # the first no-ack fields wide enough to need it - a
                # single-byte copy here would leave the low byte stale
                # until the re-read below lands.
                width = 2 if _kind == UINT16 else 1
                self._blocks[block][index : index + width] = payload[index : index + width]
                self._on_optimistic_update()
                self._spawn(self.read(block))
                return True
            try:
                success = await self._write_with_ack(
                    self._write_ack,
                    block,
                    lambda: self._send(BLOCKS[block].write, payload),
                    _WRITE_TIMEOUT_SECONDS,
                )
            except asyncio.TimeoutError:
                _LOGGER.warning(
                    "No reply from %s to %s settings write",
                    self._device_address,
                    block,
                )
                return False
            if success:
                # Reflect the change right away; the re-read triggered by
                # the acknowledgement confirms it.
                width = 2 if FIELDS[field][2] == UINT16 else 1
                self._blocks[block][index : index + width] = payload[index : index + width]
                self._on_optimistic_update()
            return success

    def close(self):
        self._close_settings(self._refresh_task)
