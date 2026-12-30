"""Logic controller decoder for device diagnostics."""

from typing import Any, Dict, List
from .base import DeviceTypeDecoder

# ReadLogicGroupRemarkResponse/WriteLogicGroupRemarkResponse payload layout
# is [0, group, remark(20 bytes ASCII)] - see
# pybuspro/devices/logic_controller.py's decode_logic_group_remark.
_GROUP_REMARK_START = 2
_GROUP_REMARK_LENGTH = 20


class LogicControllerDecoder(DeviceTypeDecoder):
    """Decode logic controller diagnostics."""

    def can_decode(self, operate_code: Any, payload: List[int]) -> bool:
        codes = {
            (0xF0, 0x65), (0xF0, 0x66),
            (0xEE, 0xFD), (0xEE, 0xFE),
            (0xF1, 0x12), (0xF1, 0x13), (0xF1, 0x16), (0xF1, 0x17),
            (0xDA, 0x2C), (0xDA, 0x2D), (0xDA, 0x2E), (0xDA, 0x2F),
        }
        if hasattr(operate_code, 'value'):
            code_bytes = operate_code.value
        else:
            code_bytes = operate_code
        code_tuple = tuple(code_bytes) if isinstance(code_bytes, (bytes, list)) else None
        return code_tuple in codes

    def decode_payload(self, operate_code: Any, payload: List[int]) -> Dict[str, Any]:
        code_name = operate_code.name if hasattr(operate_code, 'name') else str(operate_code)

        if code_name == "IsDeviceOnlineResponse":
            return {"action": "online_check", "online": True}

        elif code_name == "ReadFirmwareVersionResponse":
            firmware_str = ""
            try:
                firmware_str = bytes(payload).rstrip(b"\x00").decode("ascii", errors="ignore")
            except Exception:
                firmware_str = ".".join(str(b) for b in payload)

            return {
                "action": "firmware_version",
                "firmware_version": firmware_str,
                "firmware_payload": payload,
            }

        elif code_name == "ReadLogicEquipmentEnableResponse":
            return {
                "action": "equipment_enable",
                "enabled": bool(payload[0]) if payload else None,
            }

        elif code_name == "WriteLogicEquipmentEnableResponse":
            return {"action": "equipment_enable_write_ack"}

        elif code_name in ("ReadLogicGroupRemarkResponse", "WriteLogicGroupRemarkResponse"):
            group = payload[1] if len(payload) > 1 else None
            remark = ""
            if len(payload) > 2:
                try:
                    remark = bytes(
                        payload[_GROUP_REMARK_START:_GROUP_REMARK_START + _GROUP_REMARK_LENGTH]
                    ).rstrip(b"\x00").decode("ascii", errors="ignore")
                except Exception:
                    remark = ""
            return {"action": "logic_group_remark", "group": group, "remark": remark}

        return {}
