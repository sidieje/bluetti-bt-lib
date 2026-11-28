from decimal import Decimal

from ..enums import EcoMode, DisplayMode, ChargingMode, WorkingModeV2
from ..fields import (
    FieldName,
    UIntField,
    NumberField,
    SelectField,
    SwitchField,
    OneWaySwitchField,
    DecimalField,
    VersionField,
    SwapStringField,
)
from ..base_devices import BaseDeviceV2


class EL100V2(BaseDeviceV2):
    # Bench-tested alongside the AP300. As the layout maths predicted, this one
    # saves no request: seven blocks either way, because 2005+10 and 2015+9
    # only merge as far as a 16-register block is allowed to, and the cycle
    # median held at 1.01s. Kept anyway - the station answered the 16-register
    # read 8/8 at 0.13s, 40/40 cycles came back in full with no retries, and
    # sharing the limits with the rest of the family costs nothing.
    max_poll_block = 16
    max_poll_gap = 8

    def __init__(self):
        super().__init__(
            [
                DecimalField(FieldName.TIME_REMAINING, 104, 0, 1 / Decimal(60)),
                UIntField(FieldName.DC_OUTPUT_POWER, 140),
                UIntField(FieldName.AC_OUTPUT_POWER, 142),
                UIntField(FieldName.DC_INPUT_POWER, 144),
                UIntField(FieldName.AC_INPUT_POWER, 146),
                DecimalField(FieldName.AC_INPUT_VOLTAGE, 1314, 1),
                DecimalField(FieldName.AC_INPUT_CURRENT, 1315, 1),
                # 1511 mirrors the grid input on this family, the real AC
                # output is 1431.
                DecimalField(FieldName.AC_OUTPUT_VOLTAGE, 1431, 1),
                # UPS working mode: V2 portables keep it at 2005 and use
                # different values than the V1 UpsMode register (3001).
                SelectField(FieldName.CTRL_UPS_MODE, 2005, WorkingModeV2),
                # UPS grid-charge enable; the AC300 exposes the same function
                # as ctrl_grid_charge_on (register 3011 there).
                SwitchField(FieldName.CTRL_GRID_CHARGE_ON, 2008),
                SwitchField(FieldName.CTRL_AC, 2011),
                SwitchField(FieldName.CTRL_DC, 2012),
                # Power off. 2013 is the register the Elite V2 portables' sleep
                # control pulses, and the Elite 100 V2 shares it - but this
                # model has no standby, so the only thing the word does here is
                # shut the station down.
                #
                # That is why it is a one-way switch rather than the
                # PulseSwitchField the Apex 300 and Elite 200 V2 profiles carry.
                # A pulse assumes the same word moves the state either way and
                # that the state afterwards can be read back to confirm the
                # move. Neither holds when the state afterwards is a station
                # that has stopped answering and the only way back on is
                # someone pressing the front panel: the read-backs would report
                # a power off that had worked as a write that had not landed.
                #
                # So the switch reports off, which is the only state a station
                # this is still talking to can be in, and turning it off sends
                # nothing. Turning it on sends the word and is confirmed by the
                # station having taken it.
                #
                # 2013 sits inside the 2005-2020 block the profile already
                # reads, so the switch costs no request of its own.
                #
                # The word is 1, confirmed on an Elite 100 V2: an owner sent it
                # and the station shut down. The 2 the Apex 300 answers with is
                # taken at 2013 on this model - no refusal, no response timeout
                # - and does nothing, which is what a standby command looks
                # like on a model with no standby to enter.
                OneWaySwitchField(FieldName.CTRL_POWER_OFF, 2013, action_value=1),
                SwitchField(FieldName.CTRL_ECO_DC, 2014),
                SelectField(FieldName.CTRL_ECO_TIME_MODE_DC, 2015, EcoMode),
                # The app lets the owner set the DC eco auto-off threshold.
                NumberField(FieldName.CTRL_ECO_MIN_POWER_DC, 2016, 1, 5, 20, 1),
                SwitchField(FieldName.CTRL_ECO_AC, 2017),
                SelectField(FieldName.CTRL_ECO_TIME_MODE_AC, 2018, EcoMode),
                # ... and the AC one, which the app ranges at 10-40 W.
                NumberField(FieldName.CTRL_ECO_MIN_POWER_AC, 2019, 1, 10, 40, 1),
                SelectField(FieldName.CTRL_CHARGING_MODE, 2020, ChargingMode),
                SwitchField(FieldName.CTRL_POWER_LIFTING, 2021),
                NumberField(
                    FieldName.BATTERY_SOC_RANGE_START,
                    2022,
                    1,
                    5,
                    100,
                    1,
                ),
                NumberField(
                    FieldName.BATTERY_SOC_RANGE_END,
                    2023,
                    1,
                    5,
                    100,
                    1,
                ),
                SelectField(FieldName.CTRL_DISPLAY_TIMEOUT, 2067, DisplayMode),
                VersionField(FieldName.VER_BMS, 6175),
                SwapStringField(FieldName.WIFI_NAME, 12002, 16),
            ],
        )
