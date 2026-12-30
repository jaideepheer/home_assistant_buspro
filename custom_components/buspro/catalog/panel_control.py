"""Wall-panel UI-element models (lock, ...) - distinct from catalog/panel.py's
settings-block panels (0x0129/Granite protocols): these use the AC opcode
(0xE3DA/0xE3D8) for their own fields, not for AC control. See
pybuspro/devices/panel_control.py.

Deliberately does NOT set ``panel_settings`` (the backlight/eco/proximity
switches catalog/panel.py's other models get): that mechanism's byte
layout (BEHAVIOUR_BLOCK/PRESS_TIMES_BLOCK) was reverse-engineered from a
different panel family (HDL-MDLED0605.432), and this family's own
ReadPanelLevels answered with a shorter payload than that mechanism
expects (2 bytes, not 3 - confirmed live) - exactly the kind of
unverified-field-position assumption that caused a real panel to get
locked once already (see CHANGELOG). The official docs place backlight
and several other UI settings on PanelControlCommand's own Type values on
this same opcode instead, not yet implemented here - see enums.py.
"""

from ..const import DEVICE_TYPE_PANEL
from .model_spec import DeviceSpec

PANEL_CONTROL_MODELS = {
    "HDL Buspro Panel": DeviceSpec(
        device_type=DEVICE_TYPE_PANEL,
        capabilities=("lock",),
        button_count=6,
        generic=True,
    ),
}
