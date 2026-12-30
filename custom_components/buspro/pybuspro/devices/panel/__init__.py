"""Configuration of HDL smart panels (EnviroPanel/DLP family, device type 160
installed here - see ``EnviroPanel.cs``/``frmEnviro.cs`` in HDL's own
decompiled Setup Tool source).

``fields`` describes the blocks below, ``targets`` the button name and
target formats, ``settings`` the ``PanelSettings`` device that reads and
writes them.

``levels``/``behaviour``/``press_times`` were originally reverse-engineered
from a bus capture of a different, unrelated panel model (HDL-MP2B/TILE.48);
the byte layout below is instead confirmed against this installation's own
panel family's Setup Tool source and differs from that capture in several
places (see git history for the fix). A block is read with an empty request
(``indicator``: ``[button]``) and written with the same bytes it returns,
acknowledged with ``[0xF8]`` (``indicator``: ``[button, 0xF8]``). Before every
write the Setup Tool sends ``0x354D [0, 0]``, which the panel acknowledges
with ``[0xF8]``; this class does the same.

``levels`` (0xE010/0xE012)
    The reply is 1 byte: ``b0`` backlight brightness (percent, Setup Tool's
    "Backlight Brightness:"). The write is always 3 bytes, the last two
    hardcoded zero (``EnviroPanel.cs``'s own write always sends them that
    way). Unconfirmed whether this is the same physical value as the live
    ``PanelControl`` ``backlight_level`` field (``PanelControlCommand.
    BACKLIGHT``, a different opcode) or a separate persisted default - kept
    as a separate field until that is confirmed.

``behaviour`` (0xE138/0xE13A, 11 bytes)
    ``b1`` standby level (percent, Setup Tool's "Standby Level:" - not
    backlight brightness, despite occupying the position this fork
    previously used for that), ``b3`` standby-return delay in seconds
    (20..150), ``b4`` key press beep ("Sound enable"), ``b5`` wake up and
    trigger, ``b8`` proximity sensing, ``b9`` proximity sensitivity
    (percent). ``b0`` is eco mode and its delay in one: 10..99 is the delay
    in seconds with eco enabled, 100 (0x64) means eco disabled. ``b2`` is
    the standby-return target page, a device-type-dependent encoded value
    (not implemented - see ``frmEnviro.cs``'s ``cbPage``/``rbPage1``/
    ``rbPage2`` handling). ``b6`` is *not* an independent "eco indicator
    brightness" setting (a previous reverse-engineering guess, now
    removed): ``EnviroPanel.cs``'s own write (line 577) always sends the
    current backlight level there (the same value as ``levels``'s ``b0``),
    and its read (``DownloadColorDLPInfoToDevice``) never stores ``b6``/
    ``b7`` into any named field at all - both are kept as read, unmapped.
    ``b10`` is also kept as read.

``press_times`` (0xE0E0/0xE0E2)
    The reply is ``[0xF8, *6 bytes]``, the write is those 6 bytes plus two
    zero bytes. ``b2`` minimum dimming brightness (percent), ``b4`` long
    press in 0.1 s. ``b3`` and ``b5`` are each a plain boolean display
    toggle on this hardware (``frmEnviro.cs``'s ``chbDisplay`` checklist,
    items 0 and 1) - not exposed, since their exact meaning (the checklist's
    item labels are unresolved localized strings) is not confirmed.

``temperature`` (0xE0F8/0xE0FA)
    The reply is 5 bytes, the write the first 4: ``b0`` broadcast on/off,
    ``b1``/``b2`` target subnet / device, ``b3`` temperature compensation
    with an offset of 10 (0x02 == -8, 0x0A == 0, 0x12 == +8). The 5th reply
    byte is the measured temperature and is not written back.

``indicator_<n>`` (0x354B/0x3549, 8 bytes, one per button)
    ``[button, RGB mode, on R, G, B, off R, G, B]``. RGB mode 0 == no action,
    1 == flash once, 2 == last status.

``button_modes`` (0xE008/0xE00A)
    ``[mode of button 1, 2, 3, 4]``, see ``BUTTON_MODES``. The reply carries
    four more bytes that change between reads and are ignored; the write is
    the four mode bytes only.

Button names and targets, from the ``Button setting`` tab:

``0xE004 [button]`` -> ``0xE005 [button, name x 20]``
    Name in the Windows ANSI code page (cp1251 on the capture), zero padded.
``0xE006 [button, name x 20]`` -> ``0xE007``
    Write counterpart (``HDLButton.cs``'s ``ModifyButtonRemark``, the branch
    used for device types that are not ``EnviroNewPanelDeviceTypeList``, an
    IP module or a wireless receiver - device type 160 is none of those).
    No ``0x354D`` prelude. The response's exact shape (presumably echoing
    ``button``, like every other per-item write below) is not confirmed
    against a live capture.
``0xE000 [button, n]`` -> ``0xE001 [button, n, type, subnet, device, channel,
param, t1, t2]``
    Target ``n`` (1-based). Type 0x59 is "single channel control": param is
    the level (0x64 == ON) and ``t1:t2`` the time shown as "Param 3" - one
    16-bit big-endian value in seconds (``t1 << 8 | t2``, confirmed via
    HDL's own decompiled Setup Tool - ``HDLSysPF.cs``'s ``SetParams``, the
    "single channel control" branch), not two independent digits; bit 15
    of that value is a flag of unconfirmed meaning on this panel family and
    is masked off (see ``targets.py``'s ``decode_target``). A target
    with type 0x00 / 0xFF or subnet 0xFF is unused and ends the list. In the
    two-action modes (``MODE_ACTIONS``) the second action's list starts at
    slot 50. Written with ``0xE002`` (same layout, acknowledged with
    ``[button, n]``) after the ``0x354D`` prelude, one prelude per batch.
    Deleting writes an unused entry; the Setup Tool also moves the later
    entries up so that a list never has a gap.
"""

from .fields import (  # noqa: F401
    BACKLIGHT_BRIGHTNESS,
    BROADCAST_COMPENSATION,
    BROADCAST_DEVICE,
    BROADCAST_SUBNET,
    BROADCAST_TEMPERATURE,
    BUTTON_MODES,
    COLORS,
    COMPENSATION_RANGE,
    ECO_DELAY,
    ECO_DELAY_RANGE,
    ECO_MODE,
    FIRST_ACTION,
    LONG_PRESS,
    MAX_MODE_BUTTONS,
    MIN_DIMMING_BRIGHTNESS,
    MODE_ACTIONS,
    PROXIMITY_SENSING,
    PROXIMITY_SENSITIVITY,
    SECOND_ACTION,
    SOUND_ENABLE,
    STANDBY_LEVEL,
    STANDBY_RETURN_DELAY,
    STANDBY_RETURN_DELAY_RANGE,
    WAKE_UP,
    button_mode_field,
    indicator_mode_field,
    indicator_off_color_field,
    indicator_on_color_field,
)
from .settings import PanelSettings  # noqa: F401
from .targets import (  # noqa: F401
    NAME_LENGTH,
    decode_button_name,
    decode_target,
    format_target,
    parse_targets,
)
