"""Button names and targets of HDL smart panels: decoding and the text format."""

import re

NAME_LENGTH = 20
NAME_ENCODING = "cp1251"
TARGET_TYPE_SINGLE_CHANNEL = 0x59

# A target's two time bytes are one 16-bit big-endian value, not two
# independent minutes/seconds digits - confirmed via HDL's own decompiled
# Setup Tool, HDLSysPF.cs's SetParams() (TargetType "00005", the label
# ``target.Type == 89`` resolves to - see frmEnviro.cs:2627), which computes
# ``Convert.ToInt32(str3) * 256 + Convert.ToInt32(str4)`` before formatting
# it as minutes:seconds. Bit 15 of that value is a flag of unconfirmed
# meaning on DLP/Normal panels (this installation's family) - masked off
# here since only the magnitude is confirmed, not what the flag means.
_TARGET_TIME_SECONDS_MASK = 0x7FFF


def decode_button_name(data):
    return bytes(data[:NAME_LENGTH]).split(b"\x00")[0].decode(
        NAME_ENCODING, errors="replace"
    )


def format_target(target):
    """Compact text of a decoded target: ``2.5:4`` or ``2.5:4=50`` (level).

    A target that cannot be written that way (other type, non-zero time) is
    shown as ``#`` plus its 7 raw bytes in hex, which parses back unchanged.
    """
    # Checked against the raw time bytes, not the formatted "time" string:
    # parse_targets always writes them as zero, so this is the exact
    # condition under which the two round-trip.
    if target["type"] == TARGET_TYPE_SINGLE_CHANNEL and target["raw"][-4:] == "0000":
        text = f"{target['subnet']}.{target['device']}:{target['channel']}"
        return text if target["level"] == 100 else f"{text}={target['level']}"
    return "#" + target["raw"]


_TARGET_TEXT = re.compile(r"^(\d+)\.(\d+):(\d+)(?:=(\d+))?$")
_RAW_TARGET_TEXT = re.compile(r"^#([0-9a-fA-F]{14})$")


def parse_targets(text):
    """Parse ``2.5:4, 2.5:5=50`` into 7-byte target entries (see format_target)."""
    entries = []
    for token in re.split(r"[,;\n]", text or ""):
        token = token.strip()
        if not token:
            continue
        raw = _RAW_TARGET_TEXT.match(token)
        if raw:
            entries.append(bytes.fromhex(raw.group(1)))
            continue
        match = _TARGET_TEXT.match(token)
        if not match:
            raise ValueError(
                f"{token!r} is not a target; use subnet.device:channel[=level], "
                "for example 2.5:4 or 2.5:4=50"
            )
        subnet, device, channel = (int(match.group(i)) for i in (1, 2, 3))
        level = 100 if match.group(4) is None else int(match.group(4))
        if not (0 <= subnet <= 254 and 0 <= device <= 254):
            raise ValueError(f"{subnet}.{device} is not a valid device address")
        if not 1 <= channel <= 255:
            raise ValueError(f"{channel} is not a valid channel")
        if not 0 <= level <= 100:
            raise ValueError(f"{level} is out of range 0..100")
        entries.append(
            bytes([TARGET_TYPE_SINGLE_CHANNEL, subnet, device, channel, level, 0, 0])
        )
    return entries


def decode_target(payload):
    """Decode a 0xE001 reply, or return None for an unused target."""
    if len(payload) < 9 or payload[2] in (0x00, 0xFF) or payload[3] == 0xFF:
        return None
    time_seconds = ((payload[7] << 8) | payload[8]) & _TARGET_TIME_SECONDS_MASK
    target = {
        "index": payload[1],
        "type": payload[2],
        "subnet": payload[3],
        "device": payload[4],
        "channel": payload[5],
        "level": payload[6],
        "time": f"{time_seconds // 60}:{time_seconds % 60:02d}",
        "raw": bytes(payload[2:9]).hex(),
    }
    if payload[2] == TARGET_TYPE_SINGLE_CHANNEL:
        target["type_name"] = "single_channel"
    return target
