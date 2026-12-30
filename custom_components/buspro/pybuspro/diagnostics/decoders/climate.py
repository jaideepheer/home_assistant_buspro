"""Climate decoder for floor heating and AC control."""

from typing import Any, Dict, List
from .base import DeviceTypeDecoder
from ...helpers.enums import PanelACCommand, WorkType
from ...helpers.generics import Generics

# PanelACCommand by its wire value, for a human-readable diagnostics label -
# reuses the one enum already reconciled against the opcode PDF and HDL
# Buspro Setup Tool's userACPanel.cs (see helpers/enums.py) instead of
# keeping a second, partial copy of the same command-byte mapping here.
_PANEL_AC_COMMAND_NAMES = {member.value: member.name.lower() for member in PanelACCommand}

# WorkType by its wire value (the floor heating module work byte's upper
# nibble), for a human-readable diagnostics label.
_WORK_TYPE_NAMES = {member.value: member.name for member in WorkType}


class ClimateDecoder(DeviceTypeDecoder):
    """Decode floor heating and AC climate control."""

    def can_decode(self, operate_code: Any, payload: List[int]) -> bool:
        codes = {
            (0x19, 0x44), (0x19, 0x45),
            (0x19, 0x46), (0x19, 0x47),
            (0x19, 0x48), (0x19, 0x49),
            (0x1C, 0x5C), (0x1C, 0x5D),
            (0x1C, 0x5E), (0x1C, 0x5F),
            (0xE3, 0xD8), (0xE3, 0xD9),
            (0xE3, 0xDA), (0xE3, 0xDB),
            (0xE3, 0xE5),
            (0xE3, 0xE7), (0xE3, 0xE8),
        }
        if hasattr(operate_code, 'value'):
            code_bytes = operate_code.value
        else:
            code_bytes = operate_code
        code_tuple = tuple(code_bytes) if isinstance(code_bytes, (bytes, list)) else None
        return code_tuple in codes

    def decode_payload(self, operate_code: Any, payload: List[int]) -> Dict[str, Any]:
        code_name = operate_code.name if hasattr(operate_code, 'name') else str(operate_code)

        if code_name == "ReadFloorHeatingStatusResponse":
            # Layout per the official opcode PDF ("6. Floor heating", 0x1945
            # "Read status feedback") and FloorHeating's own device-side
            # decode (devices/climate.py): [temp_type, current_temperature
            # (sign-magnitude byte), status, mode, normal, day, night,
            # away]. This used to assume a different (wrong) layout with no
            # current_temperature field at all.
            if len(payload) < 8:
                return {}
            mode_names = {0: "", 1: "Normal", 2: "Day", 3: "Night", 4: "Away", 5: "Timer"}
            return {
                "action": "floor_heating_status_response",
                "temperature_type": "celsius" if payload[0] == 0 else "fahrenheit",
                "current_temperature": Generics.decode_sign_magnitude_byte(payload[1]),
                "status": bool(payload[2]),
                "mode": payload[3],
                "mode_name": mode_names.get(payload[3], "Unknown"),
                "normal_temperature": payload[4],
                "day_temperature": payload[5],
                "night_temperature": payload[6],
                "away_temperature": payload[7],
            }

        elif code_name in (
            "ReadFloorHeatingModuleStatusResponse",
            "ControlFloorHeatingModuleStatusResponse",
        ):
            # Same layout for both (one is the plain read, the other the
            # status broadcast after a write) - see FloorHeating's own
            # device-side decode (devices/climate.py) for the HDL Buspro
            # Setup Tool (FH.cs/frmFH.cs) citation. This used to not decode
            # the Read variant at all, and to mistake the work byte for a
            # success flag on the Control variant.
            if len(payload) < 10:
                return {}
            work = payload[1]
            work_type = (work >> 4) & 0x0F
            mode_names = {0: "", 1: "Normal", 2: "Day", 3: "Night", 4: "Away", 5: "Timer"}
            return {
                "action": "floor_heating_module_status_response",
                "channel": payload[0],
                "status": bool(work & 0x0F),
                "work_type_name": _WORK_TYPE_NAMES.get(work_type, "Unknown"),
                "temperature_type": "celsius" if payload[2] == 0 else "fahrenheit",
                "mode": payload[3],
                "mode_name": mode_names.get(payload[3], "Unknown"),
                "normal_temperature": payload[4],
                "day_temperature": payload[5],
                "night_temperature": payload[6],
                "away_temperature": payload[7],
                "current_temperature": Generics.decode_sign_magnitude_byte(payload[9]),
                "valve": payload[10] if len(payload) > 10 else None,
            }

        elif code_name in ("ReadPanelACResponse", "ControlPanelACResponse"):
            # Command-byte names from PanelACCommand - e.g. command 4 is
            # "temperature" (its enum member name), the AC's cool-mode
            # setpoint, never the live ambient reading (see Climate's own
            # decode in devices/climate.py for the full citation). Both
            # opcodes share this layout, per Climate's own device-side
            # decode.
            command = payload[0] if len(payload) > 0 else None
            value = payload[1] if len(payload) > 1 else None
            return {
                "action": "panel_ac_response",
                "command": _PANEL_AC_COMMAND_NAMES.get(command, f"unknown_{command}"),
                "value": value,
            }

        elif code_name == "BroadcastTemperatureResponse":
            return {
                "action": "broadcast_temperature",
                "temperature": Generics.decode_broadcast_temperature(payload) if len(payload) > 1 else None,
            }

        return {}
