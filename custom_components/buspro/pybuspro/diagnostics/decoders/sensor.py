"""Sensor decoder for multi-sensor readings."""

from typing import Any, Dict, List
from .base import DeviceTypeDecoder
from ...helpers.generics import Generics


class SensorDecoder(DeviceTypeDecoder):
    """Decode multi-sensor readings."""

    def can_decode(self, operate_code: Any, payload: List[int]) -> bool:
        codes = {
            (0x16, 0x44), (0x16, 0x45), (0x16, 0x46), (0x16, 0x47),
            (0x16, 0x04), (0x16, 0x05),
            (0xE0, 0x17), (0xE0, 0x18), (0xE0, 0x19), (0xE0, 0x1D),
            (0x15, 0xCE), (0x15, 0xCF),
            (0xE4, 0x41),
        }
        if hasattr(operate_code, 'value'):
            code_bytes = operate_code.value
        else:
            code_bytes = operate_code
        code_tuple = tuple(code_bytes) if isinstance(code_bytes, (bytes, list)) else None
        return code_tuple in codes

    def decode_payload(self, operate_code: Any, payload: List[int]) -> Dict[str, Any]:
        code_name = operate_code.name if hasattr(operate_code, 'name') else str(operate_code)

        if code_name == "ReadSensorStatusResponse":
            if len(payload) < 8:
                return {}
            brightness = Generics.decode_big_endian_u16(payload[2], payload[3])
            return {
                "action": "sensor_status_response",
                "success": bool(payload[0]),
                # Same opcode/offset as Sensor._handle_telegram - see
                # Generics.decode_8in1_temperature for the shared "-20" offset.
                "temperature": Generics.decode_8in1_temperature(payload[1]),
                "brightness_lux": brightness,
                "motion_detected": bool(payload[4]),
                "sonic_level": payload[5],
                "dry_contact_1": bool(payload[6]),
                "dry_contact_2": bool(payload[7]),
            }

        elif code_name == "ReadSensorsInOneStatusResponse":
            if len(payload) < 10:
                return {}
            brightness = Generics.decode_big_endian_u16(payload[2], payload[3])
            humidity = payload[4]
            return {
                "action": "sensors_in_one_response",
                "temperature": Generics.decode_8in1_temperature(payload[1]),
                "brightness_lux": brightness,
                "humidity": None if humidity == 0xFF else humidity,
                "motion_detected": bool(payload[7]),
                "dry_contact_1": bool(payload[8]),
                "dry_contact_2": bool(payload[9]),
            }

        elif code_name in ("BroadcastSensorStatusResponse", "BroadcastSensorStatusAutoResponse"):
            if len(payload) < 7:
                return {}
            brightness = Generics.decode_big_endian_u16(payload[1], payload[2])
            return {
                "action": "broadcast_sensor_status",
                # Same frame family as ReadSensorStatusResponse above, minus
                # its leading success/fail byte - same "-20" offset applies
                # (see Sensor._handle_telegram's own BroadcastSensorStatus*
                # branches for the live-confirmed bug this was fixed from).
                "temperature": Generics.decode_8in1_temperature(payload[0]),
                "brightness_lux": brightness,
                "motion_detected": bool(payload[3]),
                "sonic_level": payload[4],
                "dry_contact_1": bool(payload[5]),
                "dry_contact_2": bool(payload[6]),
            }

        elif code_name in ("ReadStatusOfUniversalSwitchResponse", "UniversalSwitchControlResponse"):
            return {
                "action": "universal_switch_status",
                "switch_number": payload[0] if len(payload) > 0 else None,
                "status": payload[1] if len(payload) > 1 else None,
            }

        elif code_name == "BroadcastStatusOfUniversalSwitch":
            if not payload:
                return {}
            count = payload[0]
            return {
                "action": "broadcast_universal_switch_status",
                "switch_count": count,
                "switch_statuses": payload[1 : count + 1],
            }

        elif code_name == "ReadDryContactStatusResponse":
            return {
                "action": "dry_contact_status",
                "switch_number": payload[1] if len(payload) > 1 else None,
                "status": bool(payload[2]) if len(payload) > 2 else None,
            }

        elif code_name == "BroadcastLuminanceResponse":
            # 0xE441 is "ReadAnalogValueACK" per the Setup Tool's own naming,
            # not anything illuminance-specific - confirmed live, repeatedly,
            # across many devices (see Sensor._handle_telegram's own
            # BroadcastLuminanceResponse branch) that this opcode never
            # carries lux: it duplicates that same device's own
            # BroadcastTemperatureResponse value instead. There is no real
            # illuminance field to report here.
            return {"action": "broadcast_analog_value"}

        return {}
