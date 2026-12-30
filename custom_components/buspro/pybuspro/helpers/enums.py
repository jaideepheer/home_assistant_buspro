from enum import Enum


class SuccessOrFailure(Enum):
    Success = b'\xF8'
    Failure = b'\xF5'


class DeviceType(Enum):
    NotSet = b'\x00\x00'
    SB_DN_6B0_10v = b'\x00\x11'   # Rele varme
    SB_DN_SEC250K = b'\x0B\xE9'   # Sikkerhetsmodul
    SB_CMS_12in1 = b'\x01\x34'    # 12i1
    SB_DN_Logic960 = b'\x04\x53'  # Logikkmodul
    SB_DLP2 = b'\x00\x86'         # DLP
    SB_DLP = b'\x00\x95'          # DLP
    SB_DLP_v2 = b'\x00\x9C'       # DLPv2
    PyBusPro = b'\xFF\xFC'
    SmartHDLTest = b'\xFF\xFD'
    SetupTool = b'\xFF\xFE'
    SB_WS8M = b'\x01\x2B'         # 8 keys panel
    SB_CMS_8in1 = b'\x01\x35'     # 8i1
    SB_DN_DT0601 = b'\x02\x60'    # 6ch Dimmer
    HDL_MDT0601 = b'\x02\x6D'     # 6ch Dimmer ny type
    SB_DN_R0816 = b'\x01\xAC'     # Rele
    SB_DRY_4Z = b'\x00\x77'       # Dry contact
    HDL_MSP07M = b'\x01\x50'      # Sensors in One

    # SB_DN_DT0601 = b'\x00\x9E'    # Universaldimmer 6ch 1A
    # SB_DN_RS232N				    # RS232


class OnOff(Enum):
    OFF = 0
    ON = 255


class SwitchStatusOnOff(Enum):
    OFF = 0
    ON = 1


class OnOffStatus(Enum):
    OFF = 0
    ON = 1


class TemperatureType(Enum):
    Celsius = 0
    Fahrenheit = 1


class TemperatureMode(Enum):
    Normal = 1
    Day = 2
    Night = 3
    Away = 4
    Timer = 5


class WorkType(Enum):
    Heating = 0
    Cooling = 1
    HeatingPower = 2
    CoolingPower = 3


class PanelACCommand(Enum):
    """AC-appliance sub-command byte at payload[0] of a ReadPanelAC/
    ControlPanelAC (0xE3DA/0xE3D8) telegram, selecting which AC field the
    2-byte frame ``[command, value]`` addresses.

    The AC and its wall panel share this one opcode and bus address, but
    are separate appliances (see ``Climate`` vs ``PanelControl``) - this
    enum carries only the AC's own fields. The panel's own UI-element
    fields on the same opcode (lock, backlight, ...) are
    ``PanelControlCommand``, never this one.

    Values confirmed against HDL's own official "Panel control" (0xE3D8/
    0xE3E8) opcode documentation (operation-codes spec, "6. Panel
    control"). STATUS is "AC power", TEMPERATURE is "Cooling Temp", MODE
    is "AC Mode" (status 0 cooling / 1 heating / 2 fan / 3 auto / 4
    dehumidify - matches PanelACMode exactly). MODE was previously set to
    2 (an unverified guess) - 2 is actually ``PanelControlCommand.LOCK``;
    setting an AC mode sent a lock/unlock command instead, which is what
    locked two real panels in the field.

    FAN_SPEED (0 auto / 1 high / 2 medium / 3 low), HEATING_TEMP/AUTO_TEMP/
    DRY_TEMP (the heat/auto/dry-mode counterparts of TEMPERATURE's cool
    setpoint, each 0-84 on the same 2-byte [command, value] shape) and
    LOCK_AC (0 off / 1 on - an AC-panel-specific lock, distinct from the
    panel's own keypad LOCK at 2) are independently confirmed by HDL
    Buspro Setup Tool's own ``userACPanel.cs`` (its combobox literally
    emits command bytes 3/4/5/6/7/8/19 for status/cool/fan/mode/heat/
    auto/dry) alongside the same official opcode spec as the fields
    above. The remaining members are documented from that spec but not
    yet implemented by anything in this fork - defined so a future
    command doesn't guess into one of these values the way MODE once
    did.
    """
    STATUS = 3
    FAN_SPEED = 5
    TEMPERATURE = 4
    MODE = 6
    HEATING_TEMP = 7
    AUTO_TEMP = 8
    RISE_TEMP = 9  # not yet implemented
    DECREASE_TEMP = 10  # not yet implemented
    LOCK_AC = 12  # AC-side lock, distinct from the panel's own LOCK (2)
    DRY_TEMP = 19
    FLOOR_HEAT = 20  # not yet implemented - unrelated to the FloorHeating device class
    HEATING_MODE = 21  # not yet implemented


class PanelControlCommand(Enum):
    """Panel-UI-element sub-command byte on the same ReadPanelAC/
    ControlPanelAC (0xE3DA/0xE3D8) opcode as ``PanelACCommand`` - the
    panel is the physical box that also carries AC commands, but these
    fields belong to the panel itself (see ``PanelControl``), never to
    the AC appliance (``Climate``/``PanelACCommand``).

    Values confirmed against the same official "Panel control" opcode
    documentation as ``PanelACCommand``. LOCK is "Lock key of panel"
    (status 0 off / 1 on). LCD_BACKLIGHT_STATUS (0 off / 1 on) and
    BACKLIGHT (brightness 0-100) are both confirmed live on this
    installation's panels too: same 2-byte [command, value] echo shape as
    LOCK, including a real write/read-back round trip. The rest are
    documented but not yet implemented.
    """
    IR_FUNCTION = 1  # not yet implemented
    LOCK = 2
    LCD_BACKLIGHT_STATUS = 11
    BACKLIGHT = 13
    STATUS_LIGHT = 14  # not yet implemented
    SHIELD_BUTTON = 15  # not yet implemented
    SHIELD_PAGE = 16  # not yet implemented
    CONTROL_BUTTON_STATUS = 17  # not yet implemented
    CONTROL_BUTTON = 18  # not yet implemented
    SETUP_PAGE_LOCK = 24  # not yet implemented


class PanelACMode(Enum):
    """Panel AC mode byte carried by ``PanelACCommand.MODE``.

    Values confirmed against a reference HDL Buspro integration's working
    Panel AC mode mapping.
    """
    COOL = 0
    HEAT = 1
    FAN_ONLY = 2
    AUTO = 3
    DRY = 4


class ClimateDeviceType(Enum):
    AC = "ac"
    FloorHeating = "floor_heating"


class FloorHeatingDeviceType(Enum):
    DLP = "dlp"
    Module = "module"


class OperateCode(Enum):
    NotSet = b'\x00'

    SingleChannelControl = b'\x00\x31'
    SingleChannelControlResponse = b'\x00\x32'
    ReadStatusOfChannels = b'\x00\x33'
    ReadStatusOfChannelsResponse = b'\x00\x34'
    ReadChannelLoadType = b'\xF0\x12'
    ReadChannelLoadTypeResponse = b'\xF0\x13'
    ModifyChannelLoadType = b'\xF0\x14'
    ModifyChannelLoadTypeResponse = b'\xF0\x15'
    ReadLimitOfEveryChannel = b'\xF0\x16'
    ReadLimitOfEveryChannelResponse = b'\xF0\x17'
    # Dimmer channel limits / curve as used by HDL Buspro Setup Tool, decoded
    # from captures on HDL-MDLED0605.432 (see devices/dimmer/settings.py).
    WriteLimitOfEveryChannel = b'\xF0\x18'
    WriteLimitOfEveryChannelResponse = b'\xF0\x19'
    ReadMaxDimmingOfEveryChannel = b'\xF0\x20'
    ReadMaxDimmingOfEveryChannelResponse = b'\xF0\x21'
    WriteMaxDimmingOfEveryChannel = b'\xF0\x22'
    WriteMaxDimmingOfEveryChannelResponse = b'\xF0\x23'
    ReadDimmingCurve = b'\x18\x02'
    ReadDimmingCurveResponse = b'\x18\x03'
    WriteDimmingCurve = b'\x18\x04'
    WriteDimmingCurveResponse = b'\x18\x05'
    ReadSafeguardTimeOfChannel = b'\xF0\x3F'
    ReadSafeguardTimeOfChannelResponse = b'\xF0\x40'
    ModifySafeguardTimeOfChannel = b'\xF0\x41'
    ModifySafeguardTimeOfChannelResponse = b'\xF0\x42'
    ReadDelayOfTurnOnChannel = b'\xF0\x4D'
    ReadDelayOfTurnOnChannelResponse = b'\xF0\x4E'
    ModifyDelayOfTurnOnChannel = b'\xF0\x4F'
    ModifyDelayOfTurnOnChannelResponse = b'\xF0\x50'
    IsDeviceOnline = b'\xF0\x65'
    IsDeviceOnlineResponse = b'\xF0\x66'
    ReadFirmwareVersion = b'\xEE\xFD'
    ReadFirmwareVersionResponse = b'\xEE\xFE'
    SceneControl = b'\x00\x02'
    SceneControlResponse = b'\x00\x03'
    UniversalSwitchControl = b'\xE0\x1C'
    UniversalSwitchControlResponse = b'\xE0\x1D'

    ReadStatusOfUniversalSwitch = b'\xE0\x18'
    ReadStatusOfUniversalSwitchResponse = b'\xE0\x19'
    BroadcastStatusOfUniversalSwitch = b'\xE0\x17'

    BroadcastSensorStatusResponse = b'\x16\x44'
    ReadSensorStatus = b'\x16\x45'
    ReadSensorStatusResponse = b'\x16\x46'
    BroadcastSensorStatusAutoResponse = b'\x16\x47'

    # Universal-switch "auto turn off after" setting - owned by a sensor
    # logic rule on an HDL multi-function sensor (MS/MSW/MiniSensor/MSPU/
    # Sensor_7in1, ...), keyed by the rule's output id (201-248), not by
    # the Universal Switch device object itself. Decoded from HDL Setup
    # Tool's MSOUT.cs (UploadSensorInfosToDevice/
    # DownloadSensorInfosToDevice) and UniversalSwitchSet.cs.
    ReadUniversalSwitchAutoOff = b'\x16\x0A'
    ReadUniversalSwitchAutoOffResponse = b'\x16\x0B'
    WriteUniversalSwitchAutoOff = b'\x16\x0C'
    WriteUniversalSwitchAutoOffResponse = b'\x16\x0D'

    BroadcastTemperatureResponse = b'\xE3\xE5'
    BroadcastLuminanceResponse = b'\xE4\x41'

    ReadFloorHeatingStatus = b'\x19\x44'
    ReadFloorHeatingStatusResponse = b'\x19\x45'
    ControlFloorHeatingStatus = b'\x19\x46'
    ControlFloorHeatingStatusResponse = b'\x19\x47'
    ControlFloorHeatingModuleStatus = b'\x1C\x5C'
    ControlFloorHeatingModuleStatusResponse = b'\x1C\x5D'
    ReadFloorHeatingModuleStatus = b'\x1C\x5E'
    ReadFloorHeatingModuleStatusResponse = b'\x1C\x5F'
    ReadFloorHeatingTemperatureNew = b'\x19\x48'
    ReadFloorHeatingTemperatureNewResponse = b'\x19\x49'
    ReadFloorHeatingTemperatureLegacy = b'\xE3\xE7'
    ReadFloorHeatingTemperatureLegacyResponse = b'\xE3\xE8'

    ControlPanelAC = b'\xE3\xD8'
    ControlPanelACResponse = b'\xE3\xD9'
    ReadPanelAC = b'\xE3\xDA'
    ReadPanelACResponse = b'\xE3\xDB'
    CurtainSwitchControl = b'\xE3\xE0'
    CurtainSwitchControlResponse = b'\xE3\xE1'
    ReadStatusofCurtainSwitch = b'\xE3\xE2'
    ReadStatusofCurtainSwitchResponse = b'\xE3\xE3'

    # Per-channel curtain motor timing (relay/switch curtain modules, no
    # position feedback), verified against HDL Buspro Setup Tool's
    # BasicCurtain.cs. Each read request is ``[ChannelID]``, answered with
    # ``[ChannelID, hi, lo]`` (seconds, big endian); each write sends the
    # same ``[ChannelID, hi, lo]`` payload.
    ReadCurtainRunTime = b'\xE8\x00'
    ReadCurtainRunTimeResponse = b'\xE8\x01'
    WriteCurtainRunTime = b'\xE8\x02'
    WriteCurtainRunTimeResponse = b'\xE8\x03'
    ReadCurtainOnDelay = b'\xE8\x05'
    ReadCurtainOnDelayResponse = b'\xE8\x06'
    WriteCurtainOnDelay = b'\xE8\x07'
    WriteCurtainOnDelayResponse = b'\xE8\x08'
    # Not sent by the Setup Tool for curtain device type 707.
    ReadCurtainOffDelay = b'\xE8\x09'
    ReadCurtainOffDelayResponse = b'\xE8\x0A'
    WriteCurtainOffDelay = b'\xE8\x0B'
    WriteCurtainOffDelayResponse = b'\xE8\x0C'

    # Generic per-channel 20-byte device-stored name, shared across channel
    # kinds (e.g. relay) - same opcode pair BasicCurtain.cs uses for a
    # curtain channel's remark.
    ReadChannelRemark = b'\xF0\x0E'
    ReadChannelRemarkResponse = b'\xF0\x0F'
    WriteChannelRemark = b'\xF0\x10'
    WriteChannelRemarkResponse = b'\xF0\x11'

    ReadDryContactStatus = b'\x15\xCE'
    ReadDryContactStatusResponse = b'\x15\xCF'

    ReadSensorsInOneStatus = b'\x16\x04'
    ReadSensorsInOneStatusResponse = b'\x16\x05'

    # Sensors-in-one configuration block (compensation, PIR sensitivity),
    # as used by HDL Buspro Setup Tool. Decoded from bus captures on
    # HDL-MSP02.4C and HDL-MSP07M.4C.
    ReadSensorSettings = b'\x16\x00'
    ReadSensorSettingsResponse = b'\x16\x01'
    WriteSensorSettings = b'\x16\x02'
    WriteSensorSettingsResponse = b'\x16\x03'
    ReadSensorEnableSettings = b'\x16\x1C'
    ReadSensorEnableSettingsResponse = b'\x16\x1D'
    WriteSensorEnableSettings = b'\x16\x1E'
    WriteSensorEnableSettingsResponse = b'\x16\x1F'
    ReadSensorBroadcast = b'\x16\xB3'
    ReadSensorBroadcastResponse = b'\x16\xB4'
    WriteSensorBroadcast = b'\x16\xB5'
    WriteSensorBroadcastResponse = b'\x16\xB6'

    # 12in1 sensor family's own temperature compensation block - a
    # *different* opcode than the sensors-in-one PIR_BLOCK above, found in
    # HDL Buspro Setup Tool's Sensor_12in1.cs (opcode 5697 decimal), not in
    # the official opcode PDF. Decompiled source implied a 4-byte response
    # (temp/illuminance/b2/b3); live capture against two real devices
    # (100.240, 100.129) showed only 1 data byte actually comes back -
    # see COMPENSATION_12IN1_BLOCK's own comment in sensor/settings.py.
    # Live write test (Sons Room, 100.240, reversible) confirmed the write
    # genuinely works end-to-end (value round-tripped through a real
    # write + re-read) and confirmed the write IS acknowledged - with a
    # directed single-byte [0xF8] reply on opcode 0x1644, which collides
    # with the real BroadcastSensorStatusResponse (same device, same
    # opcode, different meaning). Deliberately not wired as a formal ack
    # for that reason: a genuine broadcast arriving while a write is
    # pending would be misread as a failed ack (its payload[0] is a raw
    # temperature byte, which realistically never equals 0xF8). See
    # SensorSettings.write()'s no-ack path instead, already proven to
    # work via that same live test.
    ReadSensor12in1Compensation = b'\x16\x41'
    ReadSensor12in1CompensationResponse = b'\x16\x42'
    WriteSensor12in1Compensation = b'\x16\x43'

    # 12in1 sensor family's own "Enable sensors" block - the 12in1
    # counterpart of ENABLE_BLOCK above (sensors-in-one family, different
    # opcode and byte layout). Same values as
    # QUERY_12in1_FROM_SETUP_TOOL_6/XX_QUERY_12in1_FROM_SETUP_TOOL_6 below
    # (Enum alias; that placeholder is this opcode, now resolved). Found in
    # the decompiled HDL Buspro Setup Tool's Sensor_12in1.cs: read opcode
    # 5726 decimal, a 9-byte ``EnableSensors`` array; write opcode 5728
    # decimal, same 9 bytes with no leading header byte
    # (Sensor_12in1.cs:216, ``Array.Copy(EnableSensors,0,numArray4,0,9);
    # AddBufToSndList(numArray4, 5728, ...)``). Byte layout confirmed from
    # frm12in1.cs's UI bindings (lines ~1463-1481): index0 temperature,
    # index1 illuminance, index2 PIR/motion, index3 ultrasonic, index4/5
    # dry contact 1/2, index6/7 UV switch 1/2, index8 logic condition -
    # a different layout than ENABLE_BLOCK's (PIR there is index5, not
    # index2; genuinely different hardware/firmware families). Live
    # capture against two real devices (100.240, 100.129) both showed the
    # real read response is only 7 data bytes, not the 9 above - indices
    # 7 (UV switch 2) and 8 (logic condition) never come back on the wire,
    # same "decompiled source overstates the real length" pattern as
    # ENABLE_BLOCK and the 12in1 compensation block. No write-ack opcode
    # captured/verified yet for this block - see ENABLE_12IN1_BLOCK's own
    # comment in sensor/settings.py for how write() handles that, same
    # approach as COMPENSATION_12IN1_BLOCK.
    ReadSensor12in1Enable = b'\x16\x5E'
    ReadSensor12in1EnableResponse = b'\x16\x5F'
    WriteSensor12in1Enable = b'\x16\x60'

    # 12in1 sensor family's own PIR/ultrasonic sensitivity block. Found in
    # Sensor_12in1.cs right next to the ParamSensors[0:4] read at opcode
    # 5697/0x1641 (the same read batch as ReadSensor12in1Compensation
    # above): read opcode 5742 decimal = 0x166E,
    # ``AddBufToSndList((byte[]) null, 5742, num3, num4, ...);
    # Array.Copy(myReceiveTmp.myRevBuf, 26, ParamSensors, 2, 2);`` - 2 bytes
    # copied into ParamSensors[2] (PIR sensitivity) and ParamSensors[3]
    # (ultrasonic sensitivity). Same values as
    # QUERY_12in1_FROM_SETUP_TOOL_8/XX_QUERY_12in1_FROM_SETUP_TOOL_8 below
    # (Enum alias; that placeholder is this opcode, now resolved, the same
    # way ReadSensor12in1Enable above resolved _6). Write opcode 5744
    # decimal = 0x1670 (not previously present anywhere in this file):
    # same write batch as EnableSensors/ParamSensors[0:2],
    # ``numArray6 = new byte[2]; Array.Copy(ParamSensors, 2, numArray6, 0,
    # 2); AddBufToSndList(numArray6, 5744, ...)`` - a 2-byte write, for
    # once matching the 2-byte read (no WRITE_PAD_LENGTH entry needed,
    # unlike the other two 12in1 blocks). No confirmed write-ack opcode for
    # 5744 either - see SensorSettings.write()'s no-ack path, same
    # approach as ReadSensor12in1Compensation/ReadSensor12in1Enable above.
    # Length is decompiled-source-only and NOT yet live-verified - see
    # SENSITIVITY_12IN1_BLOCK's own comment in sensor/settings.py; this
    # same family has twice before turned out shorter on the wire than the
    # decompiled source implied.
    ReadSensor12in1Sensitivity = b'\x16\x6E'
    ReadSensor12in1SensitivityResponse = b'\x16\x6F'
    WriteSensor12in1Sensitivity = b'\x16\x70'

    # 12in1 sensor family's own built-in 2-channel relay/timer-cycle
    # configuration block (byte layout: mode, open-delay, protect-time,
    # ON-duration, OFF-duration - see RELAY_1_SETUP_12IN1_BLOCK's own
    # comment in sensor/settings.py for the full byte-index citations).
    # Found in Sensor_12in1.cs's DownloadSensorInfosToDevice/
    # UploadSensorInfosToDevice (the same per-device "save/load all
    # settings" batch methods the other 12in1 opcodes above come from):
    # read opcode 5758 decimal = 0x167E
    # (``AddBufToSndList(dataPack, 5758, ...)``, Sensor_12in1.cs:957,
    # ``dataPack[0]`` the 1-based channel number 1 or 2, Sensor_12in1.cs:
    # 944-947); write opcode 5760 decimal = 0x1680
    # (``AddBufToSndList(numArray14, 5760, ...)``, Sensor_12in1.cs:476).
    # ONE opcode pair, not two: the two channels share it and are
    # distinguished purely by the request's leading channel-number byte -
    # confirmed by reading the actual call site, not assumed (there is no
    # second "channel 2" opcode anywhere in this file). No confirmed
    # write-ack opcode (5761/0x1681 is never checked anywhere in the
    # decompiled source) - same no-ack approach as ReadSensor12in1
    # Compensation/Enable/Sensitivity above. NOT live-verified at all
    # (unlike Compensation/Enable, which were live-captured and both
    # turned out shorter than decompiled source implied) - treat with the
    # same suspicion as ReadSensor12in1Sensitivity.
    ReadSensor12in1RelaySetup = b'\x16\x7E'
    ReadSensor12in1RelaySetupResponse = b'\x16\x7F'
    WriteSensor12in1RelaySetup = b'\x16\x80'

    # 12in1 sensor family's relay channel name/remark - a *dedicated*
    # opcode pair, not the generic ReadChannelRemark/WriteChannelRemark
    # (0xF00E/0xF00F/0xF010/0xF011) shared by other device kinds: read
    # opcode 5762 decimal = 0x1682 (``AddBufToSndList(dataPack, 5762,
    # ...)``, Sensor_12in1.cs:950, same per-channel ``dataPack[0]``
    # convention as ReadSensor12in1RelaySetup above); write opcode 5764
    # decimal = 0x1684 (``AddBufToSndList(numArray13, 5764, ...)``,
    # Sensor_12in1.cs:470). Not currently wired to any entity - this
    # task's deliverable is the relay setup block above only - but
    # recorded here since it was explicitly searched for and found, to
    # save a future task from re-deriving it.
    ReadSensor12in1RelayName = b'\x16\x82'
    ReadSensor12in1RelayNameResponse = b'\x16\x83'
    WriteSensor12in1RelayName = b'\x16\x84'

    WriteSensorIndicators = b'\xDB\x3C'
    WriteSensorIndicatorsResponse = b'\xDB\x3D'
    # Same values as QUERY_12in1_FROM_SETUP_TOOL_3 below (Enum alias).
    ReadSensorIndicators = b'\xDB\x3E'
    ReadSensorIndicatorsResponse = b'\xDB\x3F'
    # Same values as QUERY_12in1_FROM_SETUP_TOOL_9 below (Enum alias).
    ReadConstantLighting = b'\x16\xA9'
    ReadConstantLightingResponse = b'\x16\xAA'
    WriteConstantLighting = b'\x16\xAB'
    WriteConstantLightingResponse = b'\x16\xAC'

    # Smart-panel (HDL-MP2B/TILE.48) configuration blocks, as used by HDL
    # Buspro Setup Tool. Decoded from a bus capture, see
    # devices/panel/.
    ReadPanelLevels = b'\xE0\x10'
    ReadPanelLevelsResponse = b'\xE0\x11'
    WritePanelLevels = b'\xE0\x12'
    WritePanelLevelsResponse = b'\xE0\x13'
    ReadPanelPressTimes = b'\xE0\xE0'
    ReadPanelPressTimesResponse = b'\xE0\xE1'
    WritePanelPressTimes = b'\xE0\xE2'
    WritePanelPressTimesResponse = b'\xE0\xE3'
    ReadPanelTemperatureBroadcast = b'\xE0\xF8'
    ReadPanelTemperatureBroadcastResponse = b'\xE0\xF9'
    WritePanelTemperatureBroadcast = b'\xE0\xFA'
    WritePanelTemperatureBroadcastResponse = b'\xE0\xFB'
    ReadPanelBehaviour = b'\xE1\x38'
    ReadPanelBehaviourResponse = b'\xE1\x39'
    WritePanelBehaviour = b'\xE1\x3A'
    WritePanelBehaviourResponse = b'\xE1\x3B'
    WritePanelIndicator = b'\x35\x49'
    WritePanelIndicatorResponse = b'\x35\x4A'
    ReadPanelIndicator = b'\x35\x4B'
    ReadPanelIndicatorResponse = b'\x35\x4C'
    ReadPanelButtonModes = b'\xE0\x08'
    ReadPanelButtonModesResponse = b'\xE0\x09'
    WritePanelButtonModes = b'\xE0\x0A'
    WritePanelButtonModesResponse = b'\xE0\x0B'
    WritePanelButtonTarget = b'\xE0\x02'
    WritePanelButtonTargetResponse = b'\xE0\x03'
    ReadPanelButtonTarget = b'\xE0\x00'
    ReadPanelButtonTargetResponse = b'\xE0\x01'
    ReadPanelButtonName = b'\xE0\x04'
    ReadPanelButtonNameResponse = b'\xE0\x05'
    # HDLButton.cs's ModifyButtonRemark (decimal 57350), the "else" branch
    # (device type 160 is neither EnviroNewPanelDeviceTypeList, an IP
    # module nor a wireless receiver) - request is [button, name x 20].
    WritePanelButtonName = b'\xE0\x06'
    WritePanelButtonNameResponse = b'\xE0\x07'
    PanelBeginWrite = b'\x35\x4D'
    PanelBeginWriteResponse = b'\x35\x4E'
    ReadGraniteSensor = b'\xE4\x40'  # response: BroadcastLuminanceResponse (0xE441)
    ReadGraniteParameterList = b'\x2F\x00'
    ReadGraniteParameterListResponse = b'\x2F\x01'
    ReadGraniteParameter = b'\x2F\x02'
    ReadGraniteParameterResponse = b'\x2F\x03'
    WriteGraniteParameter = b'\x2F\x04'
    WriteGraniteParameterResponse = b'\x2F\x05'

    # HDL-MClog.431 logic controller: equipment/device enable and the 12
    # logic groups' own remarks. Decoded from HDL Setup Tool's Logic.cs
    # (readEquitmentEnable/saveEquitmentEnable, readDesignRemark/
    # saveDesignRemark). The full 12-group x 20-table rule engine itself
    # (pin conditions, targets, per-table/per-UV remarks, ...) is out of
    # scope - see devices/logic_controller.py.
    ReadLogicEquipmentEnable = b'\xF1\x12'
    ReadLogicEquipmentEnableResponse = b'\xF1\x13'
    WriteLogicEquipmentEnable = b'\xF1\x16'
    WriteLogicEquipmentEnableResponse = b'\xF1\x17'
    ReadLogicGroupRemark = b'\xDA\x2C'
    ReadLogicGroupRemarkResponse = b'\xDA\x2D'
    WriteLogicGroupRemark = b'\xDA\x2E'
    WriteLogicGroupRemarkResponse = b'\xDA\x2F'

    """
    # 
    # 
    # 
    # 
    # 
    # 
    # 
    # 
    # 
    """

    # Scene = b'\x00\x02'
    # Response_Scene = b'\x00\x03'

    TIME_IF_FROM_LOGIC_OR_SECURITY = b'\xDA\x44'

    # b'\x1947'
    # INFO_IF_FROM_12in1__1 = b'\x16\x47'
    INFO_IF_FROM_RELE_10V = b'\xEF\xFF'
    # b'\xF036'

    QUERY_DLP_FROM_SETUP_TOOL_1 = b'\xE0\xE4'  # Ingen data sendes svar sendes sender
    RESPONSE_QUERY_DLP_FROM_SETUP_TOOL_1 = b'\xE0\xE5'
    QUERY_DLP_FROM_SETUP_TOOL_2 = b'\x19\x44'  # Ingen data sendes svar sendes sender			FLOOR HEATING WORKING STATUS
    RESPONSE_QUERY_DLP_FROM_SETUP_TOOL_2 = b'\x19\x45'
    QUERY_DLP_FROM_SETUP_TOOL_3 = b'\x19\x40'  # Ingen data sendes svar sendes sender			FLOOR HEATING
    RESPONSE_QUERY_DLP_FROM_SETUP_TOOL_3 = b'\x19\x41'
    QUERY_DLP_FROM_SETUP_TOOL_4 = b'\x19\x46'  # 0 1 1 23 20 20 20										FLOOR HEATING WORKING STATUS CONTROL
    RESPONSE_QUERY_DLP_FROM_SETUP_TOOL_4 = b'\x19\x47'
    # b'\x19\x48' Temperature request?
    # b'\x19\x49' Temperature request?
    # b'\xE3\xE5' GPRS control answer back

    QUERY_12in1_FROM_SETUP_TOOL_1 = b'\x00\x0E'
    RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_1 = b'\x00\x0F'
    QUERY_12in1_FROM_SETUP_TOOL_2 = b'\xF0\x03'
    RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_2 = b'\xF0\x04'
    QUERY_12in1_FROM_SETUP_TOOL_3 = b'\xDB\x3E'
    RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_3 = b'\xDB\x3F'
    QUERY_12in1_FROM_SETUP_TOOL_4 = b'\x16\x66'
    RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_4 = b'\x16\x67'
    QUERY_12in1_FROM_SETUP_TOOL_5 = b'\x16\x45'
    RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_5 = b'\x16\x46'
    QUERY_12in1_FROM_SETUP_TOOL_6 = b'\x16\x5E'
    RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_6 = b'\x16\x5F'
    QUERY_12in1_FROM_SETUP_TOOL_7 = b'\x16\x41'
    RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_7 = b'\x16\x42'
    QUERY_12in1_FROM_SETUP_TOOL_8 = b'\x16\x6E'
    RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_8 = b'\x16\x6F'
    QUERY_12in1_FROM_SETUP_TOOL_9 = b'\x16\xA9'
    RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_9 = b'\x16\xAA'

    # Relay per-channel configuration, decoded from HDL Buspro Setup Tool's
    # Relay.cs / RelayChannel.cs (decompiled) and corroborated by the HDL
    # SmartBus Programming Manual s.23.7 "Relay Settings" (0-25.0s open
    # delay, 0-60min protection delay) - see
    # pybuspro/devices/relay/settings.py. ReadSafeguardTimeOfChannel /
    # ModifySafeguardTimeOfChannel above are the ON-state protection delay;
    # ReadDelayOfTurnOnChannel / ModifyDelayOfTurnOnChannel above are the
    # ON delay - both already existed here, unused, before this. These are
    # their OFF-state counterparts (gated to the Setup Tool's
    # RelayModuleV2OffDelay device-type group).
    ReadDelayOfTurnOffChannel = b'\xF0\x84'
    ReadDelayOfTurnOffChannelResponse = b'\xF0\x85'
    ModifyDelayOfTurnOffChannel = b'\xF0\x86'
    ModifyDelayOfTurnOffChannelResponse = b'\xF0\x87'
    ReadSafeguardTimeOfChannelOff = b'\xF0\x80'
    ReadSafeguardTimeOfChannelOffResponse = b'\xF0\x81'
    ModifySafeguardTimeOfChannelOff = b'\xF0\x82'
    ModifySafeguardTimeOfChannelOffResponse = b'\xF0\x83'

    # Stair-light auto-off (turns a channel back off a configured number of
    # seconds after it was turned on) and the channel exclusion/interlock
    # bitmap (hard-wired pairs 1/2, 3/4, ...); both live on the Setup
    # Tool's "Stair light" tab and are gated to the same
    # RelayModuleV2StairGroup device types. ReadStairLightEnable /
    # ReadStairLightEnableResponse are the same wire values as
    # QUERY_DLP_FROM_SETUP_TOOL_1 / its response above (Enum alias) - an
    # unrelated floor-heating query on a different device family;
    # ReadChannelExclusion / WriteChannelExclusion and their responses are
    # the same values as ReadPanelPressTimes / WritePanelPressTimes above
    # (Enum alias, see devices/panel/) - HDL reuses these opcode numbers
    # per device type, not globally.
    ReadStairLightEnable = b'\xE0\xE4'
    ReadStairLightEnableResponse = b'\xE0\xE5'
    WriteStairLightEnable = b'\xE0\xE6'
    WriteStairLightEnableResponse = b'\xE0\xE7'
    ReadStairLightRunTime = b'\xE0\xE8'
    ReadStairLightRunTimeResponse = b'\xE0\xE9'
    WriteStairLightRunTime = b'\xE0\xEA'
    WriteStairLightRunTimeResponse = b'\xE0\xEB'
    ReadChannelExclusion = b'\xE0\xE0'
    ReadChannelExclusionResponse = b'\xE0\xE1'
    WriteChannelExclusion = b'\xE0\xE2'
    WriteChannelExclusionResponse = b'\xE0\xE3'

    # Scene to recall after a power loss, scoped to the relay's own Area
    # (HDL "Zone"): a has-default-scene flag and the scene number itself
    # (0xFF = none).
    ReadTypeOfZoneWhenPowerOn = b'\xF0\x51'
    ReadTypeOfZoneWhenPowerOnResponse = b'\xF0\x52'
    WriteTypeOfZoneWhenPowerOn = b'\xF0\x53'
    WriteTypeOfZoneWhenPowerOnResponse = b'\xF0\x54'
    ReadSceneNoOfEveryZoneWhenPowerOn = b'\xF0\x55'
    ReadSceneNoOfEveryZoneWhenPowerOnResponse = b'\xF0\x56'
    ModifySceneNoOfEveryZoneWhenPowerOn = b'\xF0\x57'
    ModifySceneNoOfEveryZoneWhenPowerOnResponse = b'\xF0\x58'

    '''
    public enum OperationCode
    {
    NotSet = 0x0,
    
    SingleChannelControl = 0x0031,
    SingleChannelControlResponse = 0x0032,
    ReadStatusOfChannels = 0x0033,
    ReadStatusOfChannelsResponse = 0x0034,
    CurtainControlEnabled = 0xDC23,
    CurtainControlEnabledResponse = 0xDC24,
    DetectAddress = 0xE5F5,
    DetectAddressResponse = 0xE5F6,
    BroadcastStatusOfScene = 0xEFFF,
    IsAddressConflict = 0x0284,
    IsAddressConflictResponse = 0x0285,
    IsDeviceOnline = 0xF065,
    IsDeviceOnlineResponse = 0xF066,
    MakeZones = 0x0006,
    MakeZonesResponse = 0x0007,
    ModifyAddress = 0xE5F7,
    ModifyAddressResponse = 0xE5F8,
    ModifyChannelLoadType = 0xF014,
    ModifyChannelLoadTypeResponse = 0xF015,
    ModifyDelayOfTurnOnChannel = 0xF04F,
    ModifyDelayOfTurnOnChannelResponse = 0xF050,
    ModifyDetailOfASequenceInSpecifiedZone = 0x0016,
    ModifyDetailOfASequenceInSpecifiedZoneResponse = 0x0017,
    ModifyLock = 0x0282,
    ModifyLockResponse = 0x0283,
    ModifyMacAddress = 0xF001,
    ModifyMacAddressResult = 0xF002,
    ModifyRemarkOfSpecifiedSequence = 0xF030,
    ModifyRemarkOfSpecifiedSequenceResponse = 0xF031,
    ModifySafeguardTimeOfChannel = 0xF041,
    ModifySafeguardTimeOfChannelResponse = 0xF042,
    ModifySceneConfiguration = 0x0008,
    ModifySceneConfigurationResponse = 0x0009,
    ModifySceneNoOfEveryZoneWhenPowerOn = 0xF057,
    ModifySceneNoOfEveryZoneWhenPowerOnResponse = 0xF058,
    ModifySettingOfSequenceRunning = 0x0018,
    ModifySettingOfSequenceRunningResponse = 0x0019,
    ModifySubnetIdAndDeviceIdByMacAddress = 0xF005,
    ModifySubnetIdAndDeviceIdByMacAddressResponse = 0xF006, //0xF002 i dokumentasjon, dette er nok feil
    ReadChannelLoadType = 0xF012,
    ReadChannelLoadTypeResponse = 0xF013,
    ReadChannelRemark = 0xF00E,
    ReadChannelRemarkResponse = 0xF00F,
    ReadDelayOfTurnOnChannel = 0xF04D,
    ReadDelayOfTurnOnChannelResponse = 0xF04E,
    ReadDetailOfASequenceInSpecifiedZone = 0x0014,
    ReadDetailOfASequenceInSpecifiedZoneResponse = 0x0015,
    ReadDeviceRemark = 0x000E,
    ReadDeviceRemarkResponse = 0x000F,
    ReadFirmwareVersion = 0xEEFD,
    ReadFirmwareVersionResponse = 0xEEFE,
    ReadLimitOfEveryChannel = 0xF016,
    ReadLimitOfEveryChannelResponse = 0xF017,
    ReadLock = 0x0280,
    ReadLockResponse = 0x0281,
    ReadMacAddress = 0xF003,
    ReadMacAddressResult = 0xF004,
    ReadRemarkOfOneZone = 0xF00A,
    ReadRemarkOfOneZoneResponse = 0xF00B,
    ReadRemarkOfSpecifiedSceneOfSpecifiedZone = 0xF024,
    ReadRemarkOfSpecifiedSceneOfSpecifiedZoneResponse = 0xF025,
    ReadRemarkOfSpecifiedSequence = 0xF028,
    ReadRemarkOfSpecifiedSequenceResponse = 0xF029,
    ReadSafeguardTimeOfChannel = 0xF03F,
    ReadSafeguardTimeOfChannelResponse = 0xF040,
    ReadSceneConfiguration = 0x0000,
    ReadSceneConfigurationResponse = 0x0001,
    ReadSceneNoOfAllZonesRunning = 0xF078,
    ReadSceneNoOfAllZonesRunningResponse = 0xF079,
    ReadSceneNoOfEveryZoneWhenPowerOn = 0xF055,
    ReadSceneNoOfEveryZoneWhenPowerOnResponse = 0xF056,
    ReadSequenceNoOfSpecifiedZoneRunning = 0xE014,
    ReadSequenceNoOfSpecifiedZoneRunningResponse = 0xE015,
    ReadSettingOfSequenceRunning = 0x0012,
    ReadSettingOfSequenceRunningResponse = 0x0013,
    ReadSettingsOfZones = 0x0004,
    ReadSettingsOfZonesResponse = 0x0005,
    ReadTypeOfZoneWhenPowerOn = 0xF051,
    ReadTypeOfZoneWhenPowerOnResponse = 0xF052,
    RequestCurrentSmallPackageFromPcToTargetDevice = 0xDC14,
    RequestCurrentSmallPackageFromPcToTargetDeviceResponse = 0xDC15,
    RequestTotalQtyOfPackagesFromPcToTargetDevice = 0xDC10,
    RequestTotalQtyOfPackagesFromPcToTargetDeviceResponse = 0xDC11,
    ReversingControl = 0xDC1C,
    ReversingControlResponse = 0xDC1D,
    SendSmallPackageFromPcToTargetDevice = 0xDC1A,
    SendSmallPackageFromPcToTargetDeviceResponse = 0xDC1B,
    SendTotalQtyOfPackagesFromPcToTargetDevice = 0xDC16,
    SendTotalQtyOfPackagesFromPcToTargetDeviceResponse = 0xDC17,
    SequenceControl = 0x001A,
    SequenceControlResponse = 0x001B,
    SubnetBroadcastToAllDevices = 0x0288,
    WhichModulesAreProgrammedIntoTheHardwareState = 0x0286,
    WhichModulesAreProgrammedIntoTheHardwareStateResponse = 0x0287,
    WriteChannelRemark = 0xF010,
    WriteChannelRemarkResponse = 0xF011,
    WriteDeviceRemark = 0x0010,
    WriteDeviceRemarkResponse = 0x0011,
    WriteLimitOfEveryChannel = 0xF018,
    WriteLimitOfEveryChannelResponse = 0xF019,
    WriteRemarkOfOneZone = 0xF00C,
    WriteRemarkOfOneZoneResponse = 0xF00D,
    WriteRemarkOfSpecifiedSceneOfSpecifiedZone = 0xF026,
    WriteRemarkOfSpecifiedSceneOfSpecifiedZoneResponse = 0xF027,
    WriteTypeOfZoneWhenPowerOn = 0xF053,
    WriteTypeOfZoneWhenPowerOnResponse = 0xF054,
    
    ReadTemperatureOutside = 0x018C,
    ReadTemperatureOutsideResponse = 0x018D,
    ModifyTemperatureOutside = 0x018E,
    ModifyTemperatureOutsideResponse = 0x018F,
    ReadTemperaturRangeOfSpecifiedLogicBlock = 0xD999,
    ReadTemperaturRangeOfSpecifiedLogicBlockResponse = 0xD99A,
    ModifyTemperaturRangeOfSpecifiedLogicBlock = 0xD997,
    ModifyTemperaturRangeOfSpecifiedLogicBlockResponse = 0xD998,
    ReadCompensationOfBrightness = 0xDA00,
    ReadCompensationOfBrightnessResponse = 0xDA01,
    ModifyCompensationOfBrightness = 0xDA02,
    ModifyCompensationOfBrightnessResponse = 0xDA03,
    ReadSensorsStatus = 0xDB00,
    ReadSensorsStatusResponse = 0xDB01,
    ReadPirSensitivity = 0xD828,
    ReadPirSensitivityResponse = 0xD829,
    ModifydPirSensitivity = 0xD826,
    ModifyPirSensitivityResponse = 0xD827,
    ReadDelayTimeOfPir = 0xD818,
    ReadDelayTimeOfPirResponse = 0xD819,
    ModifyDelayTimeOfPir = 0xD80C,
    ModifyDelayTimeOfPirResponse = 0xD80D,
    ReadCurrentBrightness = 0xD992,
    ReadCurrentBrightnessResponse = 0xD993,
    EnableEditingLogicPage = 0xDB30,
    EnableEditingLogicPageResponse = 0xDB31,
    EnableReadLogicPage = 0xDB32,
    EnableReadLogicPageResponse = 0xDB33,
    WriteRemarkOfLogic = 0xD988,
    WriteRemarkOfLogicResponse = 0xD989,
    ReadRemarkOfLogic = 0xD986,
    ReadRemarkOfLogicResponse = 0xD987,
    UniversalSwitchControl = 0xE01C,
    UniversalSwitchControlResponse = 0xE01D,
    BroadcastSystemDateTime = 0xDA44,
    
    ReadAcCurrentStatus = 0xE0EC,
    ReadAcCurrentStatusResponse = 0xE0ED,
    
    ReadFloorHeatingStatus = 0x1944,
    ReadFloorHeatingStatusResponse = 0x1945,
    
    ReadStatusPir = 0x1645,
    ReadStatusPirResponse = 0x1646,
    
    BroadcastTemperature = 0xE3E5,
    
    ReadTemperature = 0xE3E7,
    ReadTemperatureResponse = 0xE3E8,
    
    BroadcastSensorsStatus = 0x1647,
    
    ReadFloorHeatingSettings = 0x1940,
    ReadFloorHeatingSettingsResponse = 0x1941,
    
    ControlFloorHeatingStatus = 0x1946,
    ControlFloorHeatingStatusResponse = 0x1947,
    
    BroadcastStatusOfSequence = 0xF036,
    
    
    
    
    
    XX_QUERY_DLP_FROM_SETUP_TOOL_1 = 0xE0E4,
    XX_RESPONSE_QUERY_DLP_FROM_SETUP_TOOL_1 = 0xE0E5,
    XX_QUERY_12in1_FROM_SETUP_TOOL_3 = 0xDB3E,
    XX_RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_3 = 0xDB3F,
    XX_QUERY_12in1_FROM_SETUP_TOOL_4 = 0x1666,
    XX_RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_4 = 0x1667,
    XX_QUERY_12in1_FROM_SETUP_TOOL_6 = 0x165E,
    XX_RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_6 = 0x165F,
    XX_QUERY_12in1_FROM_SETUP_TOOL_7 = 0x1641,
    XX_RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_7 = 0x1642,
    XX_QUERY_12in1_FROM_SETUP_TOOL_8 = 0x166E,
    XX_RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_8 = 0x166F,
    XX_QUERY_12in1_FROM_SETUP_TOOL_9 = 0x16A9,
    XX_RESPONSE_QUERY_12in1_FROM_SETUP_TOOL_9 = 0x16AA
    '''

    '''

    
    
    public class Channel
    {
    public enum State
    {
    Off = 0,
    On = 100
    }
    
    public enum Status
    {
    Off = 0,
    On = 1
    }
    }
    
    
    public class Temperature
    {
    public enum Type
    {
    Celsius = 0,
    Fahrenheit = 1
    }
    
    public enum Status
    {
    Off = 0,
    On = 1
    }
    
    public enum Mode
    {
    Normal = 1,
    Day = 2,
    Night = 3,
    Away = 4,
    Timer = 5
    }
    
    public enum Timer
    {
    Day = 0,
    Night = 1
    }
    }
    
    '''

    '''
    public enum DeviceType
    {
    UnknownDevice = 0x0,
    
    RELAY_6B0_10v = 0x0011,			// Rele varme
    SECURITY_SEC250K = 0x0BE9,	// Sikkerhetsmodul
    PIR_12in1 = 0x0134,					// 12i1
    LOGIC_Logic960 = 0x0453,		// Logikkmodul
    DLP_DLP2 = 0x0086,					// DLP
    DLP_DLP = 0x0095,						// DLP
    DLP_DLP_v2 = 0x009C,				// DLPv2
    KEY_WS8M = 0x012B,					// 8 keys panel
    PIR_8in1 = 0x0135,					// 8i1
    DIMMER_DT0601 = 0x0260,			// 6ch Dimmer
    RELAY_R0816 = 0x01AC,				// Rele
    DRY_4Z = 0x0077,						// Input
    
    BusproService = 0xFFFC,
    SmartHDLTest = 0xFFFD,
    SetupTool = 0xFFFE,
    
    //SB_DN_DT0601 = 0x009E,	// Universaldimmer 6ch 1A
    //SB_DN_RS232N						// RS232
    //DIMMER_MDT0601 = 0x0260,
    //RELAY_MR0816 = 0x01AC
    //DIMMER_MD0602 = 0x0,
    //RELAY_MFH06 = 0x0
    }
    '''

    '''
    //	public enum Action
    //	{
    //		NotSet = 0x0,
    
    //		SingleChannelControl = 0x0031
    //	}
    '''
