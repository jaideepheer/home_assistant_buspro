"""Wall-panel UI-element models (lock, backlight, ...) - distinct from
catalog/panel.py's settings-block panels (0x0129/Granite protocols): these
use the AC opcode (0xE3DA/0xE3D8) for their own fields, not for AC
control. See pybuspro/devices/panel_control.py.

Deliberately does NOT set ``panel_settings`` (the eco/proximity switches
catalog/panel.py's other models get): that mechanism's byte layout
(BEHAVIOUR_BLOCK/PRESS_TIMES_BLOCK) was reverse-engineered from a
different panel family (HDL-MDLED0605.432), and this family's firmware
answers both ReadPanelLevels (2 bytes, not 3) and ReadPanelPressTimes (6
bytes, not 7) one field short of that mechanism's expectations - in both
cases, specifically missing the *last* documented field (confirmed for
Levels: the missing field is Lock, which independently is known to live
on the AC opcode instead, not this one - see PanelControlCommand below).

Live-tested (Sons Room, 100.125): writing PressTimes' DOUBLE_CLICK field
is silently accepted (ACKed) but never reflected on a subsequent read -
this firmware's PressTimes read never reports it at all. Not wired up as
an HA control for that reason (a control with no read-back confirmation
fails the same bar Lock/Backlight had to clear - see CHANGELOG), not
because the byte position was unverified.

Lock and backlight are both confirmed live on this family's own AC
opcode instead (see PanelControlCommand in enums.py); the rest of that
opcode's documented fields are not yet implemented.
"""

from ..const import DEVICE_TYPE_PANEL
from .model_spec import DeviceSpec

PANEL_CONTROL_MODELS = {
    "HDL Buspro Panel": DeviceSpec(
        device_type=DEVICE_TYPE_PANEL,
        capabilities=("lock", "backlight_on", "backlight_level", "wake_trigger"),
        button_count=6,
        generic=True,
    ),
}
