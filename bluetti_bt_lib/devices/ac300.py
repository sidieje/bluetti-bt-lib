from ..base_devices import BaseDeviceV1
from ..fields import (
    FieldName,
    EnumField,
    DecimalField,
    UIntField,
    NumberField,
    SelectField,
    BoolField,
    SwitchField,
    VersionField,
)
from ..enums import OutputMode, UpsMode, SplitPhaseMode


class AC300(BaseDeviceV1):
    # Wider polling blocks reduce seven requests per cycle to four. This
    # matters on the AC300, where communication errors have been observed. The
    # wider layout also leaves only one eight-register block, the size
    # associated with both observed framing errors. That correlation is not
    # proof of a cause or a fix.
    #
    # The blocks span eleven registers the default layout did not request:
    # 78-79, 89-95 and 3009-3010. They are gaps between registers this station
    # answers, and no field reads them, so their contents are unconfirmed. A
    # station that rejects an unmapped register fails the whole block, so keep
    # this layout only while the hardware answers all four blocks.
    #
    # The wider layout was bench-tested: median cycle time 0.80s against 1.40s
    # for the seven-request layout, with an unchanged retry rate.
    #
    # Keep the stray-answer wait: blocks 70+11 and 86+11 are the same size and
    # are polled consecutively, and a function 03 answer names no register, so
    # a late answer to the first could be taken for the second. Hardware has
    # shown silent timeouts rather than late answers, which does not remove the
    # risk.
    max_poll_block = 16
    max_poll_gap = 8

    def __init__(self):
        super().__init__(
            [
                VersionField(FieldName.VER_ARM, 23),
                VersionField(FieldName.VER_DSP, 25),
                DecimalField(FieldName.POWER_GENERATION, 41, 1),
                EnumField(FieldName.AC_OUTPUT_MODE, 70, OutputMode),
                DecimalField(FieldName.INTERNAL_AC_VOLTAGE, 71, 1),
                DecimalField(FieldName.INTERNAL_AC_FREQUENCY, 74, 2),
                DecimalField(FieldName.AC_INPUT_VOLTAGE, 77, 1),
                DecimalField(FieldName.AC_INPUT_FREQUENCY, 80, 2),
                DecimalField(FieldName.PV_S1_VOLTAGE, 86, 1),
                DecimalField(FieldName.PV_S1_POWER, 87, 1, 10),
                DecimalField(FieldName.PV_S1_CURRENT, 88, 2, 10),
                # Installed pack count; it only guides the pack walk and does
                # not say which slots are occupied. See PACK_COUNT_FIELDS.
                UIntField(FieldName.PACK_NUM, 96),
                SelectField(FieldName.CTRL_UPS_MODE, 3001, UpsMode),
                BoolField(FieldName.CTRL_SPLIT_PHASE, 3004),
                EnumField(FieldName.CTRL_SPLIT_PHASE_MODE, 3005, SplitPhaseMode),
                SwitchField(FieldName.CTRL_AC, 3007),
                SwitchField(FieldName.CTRL_DC, 3008),
                SwitchField(FieldName.CTRL_GRID_CHARGE_ON, 3011),
                SwitchField(FieldName.CTRL_TIME_CONTROL_ON, 3013),
                NumberField(
                    FieldName.BATTERY_SOC_RANGE_START,
                    3015,
                    1,
                    5,
                    100,
                    1,
                ),
                NumberField(
                    FieldName.BATTERY_SOC_RANGE_END,
                    3016,
                    1,
                    5,
                    100,
                    1,
                ),
                # SelectField(FieldName.CTRL_DISPLAY_TIMEOUT, 3061, DisplayMode),
            ],
            [
                # Per-pack readings, selected by the write to register 3006.
                # PACK_SELECTED and the per-pack cell voltages stay off the
                # profile: they add entities without useful data here.
                DecimalField(FieldName.PACK_VOLTAGE, 98, 2),
                UIntField(FieldName.PACK_BATTERY_SOC, 99),
            ],
            # Walk all four slots: register 96 gives the count, not their
            # positions. Slots that answer with nothing are treated as empty.
            max_packs=4,
        )
