"""Per-channel configuration of HDL curtain/cover motor channels (the
relay/switch curtain family - no real position feedback, see
pybuspro/devices/cover.py).

Decoded from HDL Buspro Setup Tool's ``BasicCurtain.cs``.

``run_time`` (``0xE800`` read, ``0xE802`` write)
    Device-side full open/close motor run time in seconds. Request
    ``[ChannelID]`` is answered with ``0xE801 [ChannelID, hi, lo]``
    (seconds, big endian); write sends ``0xE802 [ChannelID, hi, lo]``,
    acknowledged by ``0xE803``.

``on_delay`` (``0xE805`` read, ``0xE807`` write)
    Delay before the motor starts, same layout as ``run_time``.

``off_delay`` (``0xE809`` read, ``0xE80B`` write)
    Delay before the motor stops, same layout as ``run_time``. The Setup
    Tool does not send this for curtain device type 707; left as an opt-in
    block like the others rather than a hardcoded model check.

``remark`` (``0xF00E`` read, ``0xF010`` write)
    20-byte device-stored channel name (the same opcode pair used for other
    channel kinds, e.g. relay). ``0xF00E [ChannelID]`` is answered with
    ``0xF00F [ChannelID, name...]``; write sends ``0xF010 [ChannelID,
    name...]``.
"""

import asyncio
from collections import namedtuple

from .device import startup_read_delay
from .settings_base import SettingsDevice
from ..helpers.enums import OperateCode

RUN_TIME_BLOCK = "run_time"
ON_DELAY_BLOCK = "on_delay"
OFF_DELAY_BLOCK = "off_delay"
REMARK_BLOCK = "remark"

# Fixed length of the device-stored channel name, and the codepage the
# Setup Tool's own button/channel names use (see panel/targets.py).
NAME_LENGTH = 20
NAME_ENCODING = "cp1251"

_Block = namedtuple("_Block", "read read_response write write_response")

BLOCKS = {
    RUN_TIME_BLOCK: _Block(
        OperateCode.ReadCurtainRunTime,
        OperateCode.ReadCurtainRunTimeResponse,
        OperateCode.WriteCurtainRunTime,
        OperateCode.WriteCurtainRunTimeResponse,
    ),
    ON_DELAY_BLOCK: _Block(
        OperateCode.ReadCurtainOnDelay,
        OperateCode.ReadCurtainOnDelayResponse,
        OperateCode.WriteCurtainOnDelay,
        OperateCode.WriteCurtainOnDelayResponse,
    ),
    OFF_DELAY_BLOCK: _Block(
        OperateCode.ReadCurtainOffDelay,
        OperateCode.ReadCurtainOffDelayResponse,
        OperateCode.WriteCurtainOffDelay,
        OperateCode.WriteCurtainOffDelayResponse,
    ),
    REMARK_BLOCK: _Block(
        OperateCode.ReadChannelRemark,
        OperateCode.ReadChannelRemarkResponse,
        OperateCode.WriteChannelRemark,
        OperateCode.WriteChannelRemarkResponse,
    ),
}

_READ_SPACING_SECONDS = 1
_REFRESH_SECONDS = 30 * 60
_RETRY_SECONDS = 60
_WRITE_TIMEOUT_SECONDS = 10


def run_time_field(channel):
    return f"run_time_{channel}"


def on_delay_field(channel):
    return f"on_delay_{channel}"


def off_delay_field(channel):
    return f"off_delay_{channel}"


def remark_field(channel):
    return f"remark_{channel}"


_PREFIXES = {
    "run_time_": RUN_TIME_BLOCK,
    "on_delay_": ON_DELAY_BLOCK,
    "off_delay_": OFF_DELAY_BLOCK,
    "remark_": REMARK_BLOCK,
}


def _split_field(field):
    """Return ``(block, channel)`` for a field name such as ``run_time_3``."""
    for prefix, block in _PREFIXES.items():
        if field.startswith(prefix):
            return block, int(field[len(prefix):])
    raise KeyError(field)


def _decode_remark(data):
    return bytes(data[:NAME_LENGTH]).split(b"\x00")[0].decode(
        NAME_ENCODING, errors="replace"
    )


def _encode_remark(value):
    encoded = value.encode(NAME_ENCODING, errors="replace")[:NAME_LENGTH]
    return list(encoded) + [0] * (NAME_LENGTH - len(encoded))


class CurtainSettings(SettingsDevice):
    """Reads and writes the per-channel motor timing and name of one
    curtain/cover module."""

    def __init__(self, buspro, device_address, channel_count, blocks=None):
        super().__init__(buspro, device_address)
        self._channel_count = channel_count
        self._enabled = tuple(blocks) if blocks else tuple(BLOCKS)
        self._values = {}
        self._write_lock = asyncio.Lock()
        self._write_ack = {}
        self._closed = False
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._refresh_task = asyncio.ensure_future(self._refresh_loop())

    def _telegram_received_cb(self, telegram):
        if tuple(telegram.source_address or ()) != tuple(self._device_address):
            return
        code = telegram.operate_code
        payload = list(telegram.payload or ())
        for block in self._enabled:
            spec = BLOCKS[block]
            if code == spec.read_response:
                self._store_read(block, payload)
            elif code == spec.write_response:
                self._store_write_ack(block)

    def _store_read(self, block, payload):
        if not payload:
            return
        channel = payload[0]
        if not 1 <= channel <= self._channel_count:
            return
        if block == REMARK_BLOCK:
            if len(payload) < NAME_LENGTH + 1:
                return
            value = _decode_remark(payload[1 : NAME_LENGTH + 1])
        else:
            if len(payload) < 3:
                return
            value = payload[1] * 256 + payload[2]
        self._values[(block, channel)] = value
        self._on_confirmed_update()

    def _store_write_ack(self, block):
        # A single write_lock serializes every write on this object, so at
        # most one (block, channel) key of this block is ever pending.
        for key in [key for key in self._write_ack if key[0] == block]:
            self._resolve_ack(self._write_ack, key, True)

    async def _refresh_loop(self):
        try:
            await asyncio.sleep(startup_read_delay(self._device_address, base=25))
            while not self._closed:
                await self.read()
                total = self._channel_count * len(self._enabled)
                await asyncio.sleep(
                    _REFRESH_SECONDS if len(self._values) >= total else _RETRY_SECONDS
                )
        except asyncio.CancelledError:
            pass

    async def read(self, name=None):
        """Read one ``(block, channel)``, or every enabled block for every
        channel if ``name`` is omitted."""
        names = (
            [name]
            if name is not None
            else [
                (block, channel)
                for block in self._enabled
                for channel in range(1, self._channel_count + 1)
            ]
        )
        await self._read_spaced(
            names,
            lambda n: (BLOCKS[n[0]].read, [n[1]]),
            _READ_SPACING_SECONDS,
        )

    def loaded(self, field):
        block, channel = _split_field(field)
        return (
            block in self._enabled
            and (block, channel) in self._values
            and 1 <= channel <= self._channel_count
        )

    def value(self, field):
        block, channel = _split_field(field)
        return self._values.get((block, channel))

    def build_write_payload(self, field, value):
        """Return the write payload for ``field`` set to ``value``."""
        block, channel = _split_field(field)
        if block not in self._enabled:
            raise RuntimeError("Curtain settings have not been read yet")
        if not 1 <= channel <= self._channel_count:
            raise ValueError(f"Channel {channel} does not exist")
        if block == REMARK_BLOCK:
            text = str(value)
            if len(text.encode(NAME_ENCODING, errors="replace")) > NAME_LENGTH:
                raise ValueError(f"Name must be {NAME_LENGTH} bytes or fewer")
            return [channel] + _encode_remark(text)
        seconds = int(round(value))
        if not 0 <= seconds <= 0xFFFF:
            raise ValueError("Seconds must be between 0 and 65535")
        return [channel, seconds // 256, seconds % 256]

    async def write(self, field, value):
        """Write one setting; returns True once the device acknowledged it."""
        block, channel = _split_field(field)
        async with self._write_lock:
            payload = self.build_write_payload(field, value)
            try:
                success = await self._write_with_ack(
                    self._write_ack,
                    (block, channel),
                    lambda: self._send(BLOCKS[block].write, payload),
                    _WRITE_TIMEOUT_SECONDS,
                )
            except asyncio.TimeoutError:
                return False
            if success:
                stored = value if block == REMARK_BLOCK else int(round(value))
                self._values[(block, channel)] = stored
                self._on_optimistic_update()
            return success

    def close(self):
        self._close_settings(self._refresh_task)
