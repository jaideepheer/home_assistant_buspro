"""Per-channel configuration of HDL relay modules.

Decoded from HDL Buspro Setup Tool's Relay.cs / RelayChannel.cs (decompiled)
and corroborated by the HDL SmartBus Programming Manual s.23.7 "Relay
Settings". Every block below is a plain array of one item per channel (or
per hard-wired channel pair, or a single module-wide item); none of them
carry a leading type byte the way the dimmer's limit block does.

``on_delay`` / ``protect_delay`` (``0xF04D``/``0xF04F``, ``0xF03F``/``0xF041``)
    ON delay (0-25.0s, tenths of a second on the wire) and protection delay
    (0-60 minutes, whole minutes on the wire) of every channel. Sent
    unconditionally by the Setup Tool for every plain relay module.

``off_delay`` / ``off_protect_delay`` (``0xF084``/``0xF086``, ``0xF080``/``0xF082``)
    The OFF-state counterparts of the two above, same units and ranges.
    Only sent by the Setup Tool for its RelayModuleV2OffDelay device-type
    group - opt into the ``"off_delay"`` block via a catalog model's
    ``relay_settings``.

``stair_enable`` / ``stair_runtime`` / ``exclusion``
(``0xE0E4``/``0xE0E6``, ``0xE0E8``/``0xE0EA``, ``0xE0E0``/``0xE0E2``)
    Stair-light auto turn-off: an enable flag and a run time (seconds, 2
    bytes big-endian, 0-3600) per channel, turning the channel back off
    that many seconds after it was switched on. ``exclusion`` is the
    channel exclusion/interlock bitmap, one byte per hard-wired channel
    pair (1/2, 3/4, ...), not an arbitrary matrix. All three share the
    Setup Tool's "Stair light" tab and its RelayModuleV2StairGroup
    device-type gating - opt into them together via the ``"stair"`` block.

``power_on_scene_enabled`` / ``power_on_scene_id``
(``0xF051``/``0xF053``, ``0xF055``/``0xF057``)
    The scene to recall after a power loss: a has-default-scene flag and
    the scene number (0-254; the device also understands 0xFF as "none").
    Both are scoped to the relay's own Area, not to a channel; this fork
    does not model the Setup Tool's multi-Area zoning, so only the first
    Area (every channel's default area) is read or written. Opt in via the
    ``"power_on_scene"`` block.
"""

import asyncio
import logging
from collections import namedtuple

from ..device import startup_read_delay
from ..settings_base import SettingsDevice
from ...helpers.enums import OperateCode

_LOGGER = logging.getLogger(__name__)

ON_DELAY_BLOCK = "on_delay"
PROTECT_DELAY_BLOCK = "protect_delay"
OFF_DELAY_BLOCK = "off_delay"
OFF_PROTECT_DELAY_BLOCK = "off_protect_delay"
STAIR_ENABLE_BLOCK = "stair_enable"
STAIR_RUNTIME_BLOCK = "stair_runtime"
EXCLUSION_BLOCK = "exclusion"
POWER_ON_SCENE_ENABLED_BLOCK = "power_on_scene_enabled"
POWER_ON_SCENE_ID_BLOCK = "power_on_scene_id"

_Block = namedtuple("_Block", "read read_response write write_response scale")

BLOCKS = {
    ON_DELAY_BLOCK: _Block(
        OperateCode.ReadDelayOfTurnOnChannel,
        OperateCode.ReadDelayOfTurnOnChannelResponse,
        OperateCode.ModifyDelayOfTurnOnChannel,
        OperateCode.ModifyDelayOfTurnOnChannelResponse,
        10,
    ),
    PROTECT_DELAY_BLOCK: _Block(
        OperateCode.ReadSafeguardTimeOfChannel,
        OperateCode.ReadSafeguardTimeOfChannelResponse,
        OperateCode.ModifySafeguardTimeOfChannel,
        OperateCode.ModifySafeguardTimeOfChannelResponse,
        1,
    ),
    OFF_DELAY_BLOCK: _Block(
        OperateCode.ReadDelayOfTurnOffChannel,
        OperateCode.ReadDelayOfTurnOffChannelResponse,
        OperateCode.ModifyDelayOfTurnOffChannel,
        OperateCode.ModifyDelayOfTurnOffChannelResponse,
        10,
    ),
    OFF_PROTECT_DELAY_BLOCK: _Block(
        OperateCode.ReadSafeguardTimeOfChannelOff,
        OperateCode.ReadSafeguardTimeOfChannelOffResponse,
        OperateCode.ModifySafeguardTimeOfChannelOff,
        OperateCode.ModifySafeguardTimeOfChannelOffResponse,
        1,
    ),
    STAIR_ENABLE_BLOCK: _Block(
        OperateCode.ReadStairLightEnable,
        OperateCode.ReadStairLightEnableResponse,
        OperateCode.WriteStairLightEnable,
        OperateCode.WriteStairLightEnableResponse,
        1,
    ),
    STAIR_RUNTIME_BLOCK: _Block(
        OperateCode.ReadStairLightRunTime,
        OperateCode.ReadStairLightRunTimeResponse,
        OperateCode.WriteStairLightRunTime,
        OperateCode.WriteStairLightRunTimeResponse,
        1,
    ),
    EXCLUSION_BLOCK: _Block(
        OperateCode.ReadChannelExclusion,
        OperateCode.ReadChannelExclusionResponse,
        OperateCode.WriteChannelExclusion,
        OperateCode.WriteChannelExclusionResponse,
        1,
    ),
    POWER_ON_SCENE_ENABLED_BLOCK: _Block(
        OperateCode.ReadTypeOfZoneWhenPowerOn,
        OperateCode.ReadTypeOfZoneWhenPowerOnResponse,
        OperateCode.WriteTypeOfZoneWhenPowerOn,
        OperateCode.WriteTypeOfZoneWhenPowerOnResponse,
        1,
    ),
    POWER_ON_SCENE_ID_BLOCK: _Block(
        OperateCode.ReadSceneNoOfEveryZoneWhenPowerOn,
        OperateCode.ReadSceneNoOfEveryZoneWhenPowerOnResponse,
        OperateCode.ModifySceneNoOfEveryZoneWhenPowerOn,
        OperateCode.ModifySceneNoOfEveryZoneWhenPowerOnResponse,
        1,
    ),
}

# What a catalog model's ``relay_settings`` tuple lists; each name expands to
# one or more of the wire-level blocks above that are always read/written
# together.
GROUPS = {
    "on_delay": (ON_DELAY_BLOCK,),
    "protect_delay": (PROTECT_DELAY_BLOCK,),
    "off_delay": (OFF_DELAY_BLOCK, OFF_PROTECT_DELAY_BLOCK),
    "stair": (STAIR_ENABLE_BLOCK, STAIR_RUNTIME_BLOCK, EXCLUSION_BLOCK),
    "power_on_scene": (POWER_ON_SCENE_ENABLED_BLOCK, POWER_ON_SCENE_ID_BLOCK),
}

# Blocks addressed per hard-wired channel pair, not per channel.
_PAIR_BLOCKS = {EXCLUSION_BLOCK}
# Blocks scoped to the module (its first Area), not per channel.
_MODULE_BLOCKS = {POWER_ON_SCENE_ENABLED_BLOCK, POWER_ON_SCENE_ID_BLOCK}
# Blocks encoded as 2 big-endian bytes per item instead of 1.
_WIDE_BLOCKS = {STAIR_RUNTIME_BLOCK}
# Blocks whose value() is a bool, not a number.
_BOOL_BLOCKS = {STAIR_ENABLE_BLOCK, EXCLUSION_BLOCK, POWER_ON_SCENE_ENABLED_BLOCK}

_READ_RESPONSE_TO_BLOCK = {block.read_response: name for name, block in BLOCKS.items()}
_WRITE_RESPONSE_TO_BLOCK = {block.write_response: name for name, block in BLOCKS.items()}

_READ_SPACING_SECONDS = 1
_RETRY_SECONDS = 60
_REFRESH_SECONDS = 30 * 60
_WRITE_TIMEOUT_SECONDS = 10

# Setup Tool-documented ranges for the raw wire values of each writable
# block (see the module docstring above).
_ON_OFF_DELAY_MAX_RAW = 250  # 0..25.0s, in tenths of a second (BLOCKS[...].scale == 10)
_PROTECT_DELAY_MAX_MINUTES = 60  # 0..60 whole minutes
_STAIR_RUNTIME_MAX_SECONDS = 3600  # 0..3600 seconds
# 0..254 scene numbers, plus the device's 0xFF "no default scene" sentinel.
_POWER_ON_SCENE_ID_MAX_RAW = 0xFF


def on_delay_field(channel):
    return f"on_delay_{channel}"


def protect_delay_field(channel):
    return f"protect_delay_{channel}"


def off_delay_field(channel):
    return f"off_delay_{channel}"


def off_protect_delay_field(channel):
    return f"off_protect_delay_{channel}"


def stair_enable_field(channel):
    return f"stair_enable_{channel}"


def stair_runtime_field(channel):
    return f"stair_runtime_{channel}"


def exclusion_field(pair):
    return f"exclusion_{pair}"


# Module-wide (Area-scoped), so these are plain constants, not builders.
POWER_ON_SCENE_ENABLED_FIELD = "power_on_scene_enabled"
POWER_ON_SCENE_ID_FIELD = "power_on_scene_id"

_PREFIXES = {
    "on_delay_": ON_DELAY_BLOCK,
    "protect_delay_": PROTECT_DELAY_BLOCK,
    "off_delay_": OFF_DELAY_BLOCK,
    "off_protect_delay_": OFF_PROTECT_DELAY_BLOCK,
    "stair_enable_": STAIR_ENABLE_BLOCK,
    "stair_runtime_": STAIR_RUNTIME_BLOCK,
    "exclusion_": EXCLUSION_BLOCK,
}

_MODULE_FIELDS = {
    POWER_ON_SCENE_ENABLED_FIELD: POWER_ON_SCENE_ENABLED_BLOCK,
    POWER_ON_SCENE_ID_FIELD: POWER_ON_SCENE_ID_BLOCK,
}


def _split_field(field):
    """Return ``(block, index)``; ``index`` is a channel number, a channel
    pair number, or 1 for a module (Area)-scoped field."""
    block = _MODULE_FIELDS.get(field)
    if block is not None:
        return block, 1
    for prefix, block in _PREFIXES.items():
        if field.startswith(prefix):
            return block, int(field[len(prefix):])
    raise KeyError(field)


class RelaySettings(SettingsDevice):
    """Reads and writes the per-channel configuration of one relay module."""

    def __init__(self, buspro, device_address, channel_count, blocks=None):
        super().__init__(buspro, device_address)
        self._channel_count = channel_count
        groups = tuple(blocks) if blocks else tuple(GROUPS)
        self._enabled_blocks = set()
        for group in groups:
            self._enabled_blocks.update(GROUPS[group])
        self._blocks = {}
        self._write_lock = asyncio.Lock()
        self._write_ack = {}
        self._closed = False
        self.register_telegram_received_cb(self._telegram_received_cb)
        self._refresh_task = asyncio.ensure_future(self._refresh_loop())

    def _block_length(self, block):
        if block in _PAIR_BLOCKS:
            return self._channel_count // 2
        if block in _MODULE_BLOCKS:
            return 1
        return self._channel_count

    def _payload_length(self, block):
        length = self._block_length(block)
        return length * 2 if block in _WIDE_BLOCKS else length

    @staticmethod
    def _decode_items(block, payload):
        if block in _WIDE_BLOCKS:
            return [payload[i] * 256 + payload[i + 1] for i in range(0, len(payload), 2)]
        return list(payload)

    @staticmethod
    def _encode_items(block, items):
        if block in _WIDE_BLOCKS:
            encoded = []
            for item in items:
                encoded.append((item >> 8) & 0xFF)
                encoded.append(item & 0xFF)
            return encoded
        return list(items)

    def _telegram_received_cb(self, telegram):
        if tuple(telegram.source_address or ()) != tuple(self._device_address):
            return
        code = telegram.operate_code
        payload = list(telegram.payload or ())
        block = _READ_RESPONSE_TO_BLOCK.get(code)
        if block is not None and block in self._enabled_blocks:
            expected = self._payload_length(block)
            if len(payload) < expected:
                return
            self._blocks[block] = self._decode_items(block, payload[:expected])
            self._on_confirmed_update()
            return
        block = _WRITE_RESPONSE_TO_BLOCK.get(code)
        if block is not None and block in self._enabled_blocks:
            # Every block has its own write-response opcode (unlike the
            # dimmer's shared one), so there is nothing to demux: resolve
            # whatever write is pending and re-read, whether this is our
            # own acknowledgement or someone else (e.g. HDL Buspro Setup
            # Tool) having written it.
            self._resolve_ack(self._write_ack, block, True)

    async def read(self, block=None):
        """Read one wire-level block, or all enabled ones."""
        names = [block] if block is not None else [
            name for name in BLOCKS if name in self._enabled_blocks
        ]
        await self._read_spaced(
            names,
            lambda name: (BLOCKS[name].read, []),
            _READ_SPACING_SECONDS,
        )

    async def _refresh_loop(self):
        try:
            await asyncio.sleep(startup_read_delay(self._device_address, base=25))
            while not self._closed:
                await self.read()
                await asyncio.sleep(
                    _REFRESH_SECONDS
                    if len(self._blocks) == len(self._enabled_blocks)
                    else _RETRY_SECONDS
                )
        except asyncio.CancelledError:
            pass

    def loaded(self, field):
        try:
            block, index = _split_field(field)
        except KeyError:
            return False
        return (
            block in self._enabled_blocks
            and block in self._blocks
            and 1 <= index <= self._block_length(block)
        )

    def value(self, field):
        block, index = _split_field(field)
        data = self._blocks.get(block)
        if data is None:
            return None
        raw = data[index - 1]
        if block in _BOOL_BLOCKS:
            return bool(raw)
        scale = BLOCKS[block].scale
        return raw / scale if scale != 1 else raw

    def build_write_payload(self, field, value):
        """Return the write payload for ``field``'s block with it set to ``value``."""
        block, index = _split_field(field)
        if block not in self._enabled_blocks or block not in self._blocks:
            raise RuntimeError("Relay settings have not been read yet")
        length = self._block_length(block)
        if not 1 <= index <= length:
            raise ValueError(f"Channel {index} does not exist")
        items = list(self._blocks[block])
        if block in _BOOL_BLOCKS:
            items[index - 1] = 1 if value else 0
        elif block in (ON_DELAY_BLOCK, OFF_DELAY_BLOCK):
            raw = int(round(float(value) * BLOCKS[block].scale))
            if not 0 <= raw <= _ON_OFF_DELAY_MAX_RAW:
                raise ValueError(f"{value} is out of range 0..25.0 seconds")
            items[index - 1] = raw
        elif block in (PROTECT_DELAY_BLOCK, OFF_PROTECT_DELAY_BLOCK):
            raw = int(round(value))
            if not 0 <= raw <= _PROTECT_DELAY_MAX_MINUTES:
                raise ValueError(f"{value} is out of range 0..60 minutes")
            items[index - 1] = raw
        elif block == STAIR_RUNTIME_BLOCK:
            raw = int(round(value))
            if not 0 <= raw <= _STAIR_RUNTIME_MAX_SECONDS:
                raise ValueError(f"{value} is out of range 0..3600 seconds")
            items[index - 1] = raw
        elif block == POWER_ON_SCENE_ID_BLOCK:
            raw = int(round(value))
            if not 0 <= raw <= _POWER_ON_SCENE_ID_MAX_RAW:
                raise ValueError(f"{value} is out of range 0..255")
            items[index - 1] = raw
        else:  # pragma: no cover - exhaustive given BLOCKS above
            raise KeyError(block)
        return self._encode_items(block, items)

    async def write(self, field, value):
        """Write one setting; returns True once the device acknowledged it."""
        block, _index = _split_field(field)
        async with self._write_lock:
            payload = self.build_write_payload(field, value)
            try:
                success = await self._write_with_ack(
                    self._write_ack,
                    block,
                    lambda: self._send(BLOCKS[block].write, payload),
                    _WRITE_TIMEOUT_SECONDS,
                )
            except asyncio.TimeoutError:
                _LOGGER.warning(
                    "No reply from %s to %s relay settings write",
                    self._device_address,
                    block,
                )
                return False
            if success:
                # Reflect the change right away; the re-read triggered by
                # the acknowledgement confirms it.
                self._blocks[block] = self._decode_items(block, payload)
                self._on_optimistic_update()
            return success

    def close(self):
        self._close_settings(self._refresh_task)
