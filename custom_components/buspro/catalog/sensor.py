"""Sensor and dry-contact input models."""

from ..const import DEVICE_TYPE_DRY_CONTACT, DEVICE_TYPE_MULTISENSOR
from .model_spec import DeviceSpec


SENSOR_MODELS = {
    "HDL-MS04.432": DeviceSpec(device_type=DEVICE_TYPE_DRY_CONTACT, channels=4),
    "HDL-MS24.232": DeviceSpec(device_type=DEVICE_TYPE_DRY_CONTACT, channels=24),
    "HDL-MSP02.4C": DeviceSpec(
        device_type=DEVICE_TYPE_MULTISENSOR,
        profile="sensors_in_one",
        capabilities=("temperature", "illuminance", "motion"),
        # Motion is also broadcast as UV switch #201 (0xC9) via 0xE01D;
        # subscribing to it gives real-time updates between polls.
        motion_uv_switch=201,
        # Configuration block (0x1600/0x1602), decoded from Setup Tool
        # captures. Ranges are the ones HDL Buspro Setup Tool allows.
        sensor_settings={
            "temperature_compensation": (-5, 5),
            "illuminance_compensation": (-100, 100),
            "write_flag": 0x01,
            # No dry contacts or working-status LED on this model.
            "switches": (
                "sensor_broadcast",
                "temperature_sensor",
                "illuminance_sensor",
                "pir_sensor",
                "uv_switch_1",
                "uv_switch_2",
                "logic_condition",
                "pir_led",
                "constant_lighting",
            ),
            "constant_lighting": True,
        },
    ),
    "HDL-MSP07M.4C": DeviceSpec(
        device_type=DEVICE_TYPE_MULTISENSOR,
        profile="sensors_in_one",
        capabilities=(
            "temperature",
            "illuminance",
            "humidity",
            "motion",
            "dry_contact_1",
            "dry_contact_2",
        ),
        sensor_settings={
            "temperature_compensation": (-10, 10),
            "illuminance_compensation": None,
            "write_flag": 0x00,
            "switches": (
                "sensor_broadcast",
                "temperature_sensor",
                "illuminance_sensor",
                "pir_sensor",
                "dry_contact_1",
                "dry_contact_2",
                "uv_switch_1",
                "uv_switch_2",
                "logic_condition",
                "status_led",
                "pir_led",
                "constant_lighting",
            ),
            "constant_lighting": True,
        },
    ),
    "HDL-MS08M.4C": DeviceSpec(
        device_type=DEVICE_TYPE_MULTISENSOR,
        profile="12in1",
        capabilities=("temperature", "illuminance", "motion"),
        # Real-time motion push, same mechanism as HDL-MSP02.4C's own
        # motion_uv_switch above (an immediate broadcast between polls,
        # instead of waiting on this family's ~60s BroadcastSensorStatus-
        # AutoResponse/0x1647 heartbeat - confirmed via live capture this
        # family's own status broadcast only ever fires on that fixed
        # cadence, never on a PIR edge). frm12in1.cs's own
        # ``checklistSensor`` items list each "Enable sensor" checkbox's
        # universal-switch number directly in its label: "PIR(UV No.253)"
        # (and, not yet used here, "Temperature(UV No.255)",
        # "Brightness(UV No.254)", "ULtrasonic(UV No.252)", "Dry Contact
        # 1(UV No.251)", "Dry Contact 2(UV No.250)" - same per-field
        # broadcast pattern, just not wired to another entity yet since
        # only motion was reported as too slow).
        motion_uv_switch=253,
        # Compensation block (0x1641/0x1643) - a different opcode than the
        # "sensors_in_one" family's 0x1600 (see sensor/settings.py's
        # COMPENSATION_12IN1_BLOCK). Range matches the Setup Tool's own
        # Sensor_12in1 UI scroll-bar Minimum/Maximum (sbSensitivity4 in
        # frm12in1.cs): temperature -10..10. No illuminance_compensation_
        # 12in1 here: live capture showed the real response is only 1 byte
        # (see COMPENSATION_12IN1_BLOCK's own comment) - there is no second
        # field to expose.
        #
        # Enable-sensors block (0x165E/0x1660, ENABLE_12IN1_BLOCK) - only
        # the three switches matching this model's own confirmed
        # ``capabilities`` tuple above are exposed; ultrasonic/dry contact/
        # UV switch/logic condition have no live confirmation they exist
        # on this unit and stay unexposed, same conservative rule as the
        # generic "HDL Buspro Multisensor" entry below.
        #
        # pir_led/status_led: this model's own Setup Tool UI
        # (frm12in1.cs's checklistLED) reads LED state via opcode 56126
        # decimal = 0xDB3E - the *same* opcode as INDICATOR_BLOCK below,
        # already implemented for the sensors_in_one family. Live capture
        # against this exact device (100.240) confirmed it answers with
        # the identical 3-byte shape ([0x02, pir_led, status_led]) - so
        # this is the same block/opcode shared across both families, not
        # a new one; only the catalog wiring was missing.
        #
# sensor_broadcast: also the *same* opcode as the sensors_in_one
        # family's own "Sensor broadcast" (BROADCAST_BLOCK, 0x16B3/0x16B5)
        # - frm12in1.cs's own ``chbBroadcast``/``btnBroadcast1_Click``/
        # ``btnBroadcast2_Click`` read/write this exact opcode pair. Live
        # capture against this exact device (100.240) and 100.129 both
        # showed it currently reads **disabled (0)**, unlike every
        # sensors_in_one device captured (all enabled) - exposed here so
        # it can be tested live. Tested live: enabling it did *not*
        # activate the universal-switch-253 motion broadcast documented
        # in motion_uv_switch's comment above either - that mechanism
        # remains unconfirmed working on real hardware regardless of this
        # flag's state; left enabled since it caused no observed harm and
        # now matches the sensors_in_one family's own default.
        #
        # Sensitivity block (0x166E/0x1670, SENSITIVITY_12IN1_BLOCK) - only
        # PIR sensitivity is exposed here. Range 1..100 matches frm12in1.cs's
        # sbSensitivity1 HScrollBar (``.Minimum=1``, no ``.Maximum=`` line
        # so it keeps WinForms' default of 100). Ultrasonic sensitivity
        # (ULTRASONIC_SENSITIVITY_12IN1) is intentionally left unexposed,
        # no entity reads it here: this model's own ``capabilities`` tuple
        # above only confirms temperature/illuminance/motion, no
        # ultrasonic - same conservative "don't expose a capability with
        # no live evidence it's physically present" rule already applied
        # elsewhere in this file. The block's 2-byte length itself is also
        # decompiled-source-only, not yet live-verified - see
        # SENSITIVITY_12IN1_BLOCK's own comment in sensor/settings.py.
        #
        # relay_1_setup_12in1/relay_2_setup_12in1 (0x167E/0x1680,
        # RELAY_1_SETUP_12IN1_BLOCK/RELAY_2_SETUP_12IN1_BLOCK): the
        # module's own 2 built-in relay/timer-cycle channels - mode,
        # open delay, protect time, ON/OFF duration. Decompiled-source-
        # only, not yet live-verified at all (unlike every other block
        # above, which has at least some live-capture evidence) - see
        # that block's own comment in sensor/settings.py for the full
        # caveat, including the channel-disambiguation inference this
        # rests on. Live on/off control of the relays themselves is left
        # unimplemented - see the same comment for why (it round-trips
        # through the existing generic ReadStatusOfChannels/
        # SingleChannelControl mechanism instead, a HA switch-channel
        # config matter, not a sensor_settings one).
        sensor_settings={
            "temperature_compensation_12in1": (-10, 10),
            "pir_sensitivity_12in1": (1, 100),
            "relay_1_setup_12in1": True,
            "relay_2_setup_12in1": True,
            "switches": (
                "temperature_sensor_12in1",
                "illuminance_sensor_12in1",
                "pir_sensor_12in1",
                "pir_led",
                "status_led",
                "sensor_broadcast",
                "relay_1_mode_12in1",
                "relay_2_mode_12in1",
            ),
        },
    ),
    "HDL-MS12M.4C": DeviceSpec(
        device_type=DEVICE_TYPE_MULTISENSOR,
        profile="sensors_in_one",
        capabilities=(
            "temperature",
            "illuminance",
            "humidity",
            "motion",
            "dry_contact_1",
            "dry_contact_2",
        ),
    ),
    # Generic sensors_in_one profile for a live-discovered unit whose exact
    # vendor SKU is unknown: confirmed via a live ReadSensorsInOneStatus
    # read that its humidity/air/gas fields hold the documented "not
    # fitted" sentinel (0xFF) while temperature/illuminance/motion/both dry
    # contacts hold real values - so claim exactly those capabilities
    # instead of guessing a named model that may not match.
    "HDL Buspro Multisensor": DeviceSpec(
        device_type=DEVICE_TYPE_MULTISENSOR,
        profile="sensors_in_one",
        capabilities=(
            "temperature",
            "illuminance",
            "motion",
            "dry_contact_1",
            "dry_contact_2",
        ),
        generic=True,
        # PIR_BLOCK (0x1600/0x1602) round-trips cleanly on this exact live
        # unit - confirmed a full, untruncated 14-byte response (unlike the
        # wall panel's blocks, which came back short) - so this is lower
        # risk than most "generic" entries. temperature/illuminance
        # compensation both read back 0 (neutral) live; write_flag=0x00
        # matches that same already-0 byte, so a write is a no-op on the
        # one byte we don't independently know the meaning of. The
        # illuminance range (-100..100 lux) is confirmed against the
        # Setup Tool's own UI for this opcode (FrmMiniSensor.cs); the
        # temperature range is borrowed from the closest known model
        # (HDL-MSP07M.4C) and not independently verified for this exact
        # hardware - a real, disclosed gap, not a guess dressed up as fact.
        sensor_settings={
            "temperature_compensation": (-10, 10),
            "illuminance_compensation": (-100, 100),
            "write_flag": 0x00,
            # Sensor broadcast enable and both LED indicator checkboxes are
            # shown unconditionally for every device type in this family's
            # own Setup Tool UI (frm7in1.cs's groupBox12/groupBox3 have no
            # Visible-gating by device type), so these are safe to expose
            # here without confirming a named model.
            #
            # temperature_sensor/illuminance_sensor/pir_sensor/dry_contact_1/
            # dry_contact_2 (ENABLE_BLOCK bytes 0/1/5/6/7) are added here too:
            # unlike the LED/broadcast checkboxes above, this family's own
            # Setup Tool UI *does* vary which "Enable setting" checkboxes it
            # shows per device type (FrmMiniSensor.cs builds a different
            # checklistSensor item set for each of several device-type
            # branches) - but exactly these five are independently confirmed
            # present on this live unit already, by the capabilities tuple
            # above (temperature/illuminance/motion/both dry contacts read
            # real values, not the 0xFF "not fitted" sentinel), so exposing
            # their enable bits is not a guess. uv_switch_1/uv_switch_2/
            # logic_condition have no such live confirmation (no universal-
            # switch or sensor-logic-rule usage known for this unit) and
            # stay unexposed. Byte offsets are confirmed consistent for all
            # eight fields across both decompiled UIs sharing this opcode
            # pair (0x161C/0x161E): frm7in1.cs's and FrmMiniSensor.cs's
            # checklistSensor both map item 0/1 to EnableSensors[0]/[1] and
            # later items to EnableSensors[5..10] in the same
            # temperature/illuminance/pir/dry1/dry2/uv1/uv2/logic order.
            "switches": (
                "sensor_broadcast",
                "pir_led",
                "status_led",
                "temperature_sensor",
                "illuminance_sensor",
                "pir_sensor",
                "dry_contact_1",
                "dry_contact_2",
            ),
        },
    ),
}
