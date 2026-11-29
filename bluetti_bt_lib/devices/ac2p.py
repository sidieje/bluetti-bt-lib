from ..base_devices import BaseDeviceV2
from ..fields import FieldName, UIntField, DecimalField, BoolFieldNonZero, SwitchField3IsOff


class AC2P(BaseDeviceV2):
    """AC output state and controls are at 2011 here, not 1509 as on AC2A.

    The unit answers 3 for off there but accepts plain 0/1 writes, hence
    BoolFieldNonZero for the sensors and SwitchField3IsOff for the switches.
    """

    def __init__(self):
        super().__init__(
            [
                UIntField(FieldName.DC_OUTPUT_POWER, 140),
                UIntField(FieldName.AC_OUTPUT_POWER, 142),
                UIntField(FieldName.DC_INPUT_POWER, 144),
                UIntField(FieldName.AC_INPUT_POWER, 146),
                DecimalField(FieldName.POWER_GENERATION, 154),
                BoolFieldNonZero(FieldName.AC_OUTPUT_ON, 2011),
                BoolFieldNonZero(FieldName.DC_OUTPUT_ON, 2012),
                BoolFieldNonZero(FieldName.POWER_LIFTING_ON, 2021),
                SwitchField3IsOff(FieldName.CTRL_AC, 2011),
                SwitchField3IsOff(FieldName.CTRL_DC, 2012),
                SwitchField3IsOff(FieldName.CTRL_POWER_LIFTING, 2021),
            ],
        )
