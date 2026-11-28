import struct

from ..base_devices import BaseDeviceV2
from ..enums import ReverseChargingMode
from ..fields import (
    BoolField,
    EnumField,
    SharedRegisterControlField,
    FieldName,
    UIntField,
    DecimalField,
    SwapStringField,
    SerialNumberField,
    SignedDecimalField,
)


# What is known about the Charger 2 registers that are not fields. Dumps are
# from a Charger 2 on 28 Nov 2026 unless another date is given; haaarps's
# readings are from PR #104 and Apfuntimes's from issue #115.
#
#   15514 follows the system switch: haaarps saw 0 with charging off and 100
#     with it on, while Apfuntimes's dump holds 288. What it counts has not
#     been worked out.
#   15596-15599 mirror 15600-15603, so the control word, the 0 and the 50
#     between it and the charging voltage, and the charging voltage itself
#     (15599 and 15603, both in 0.1 V) are each answered twice. Only the
#     15600-15603 side is asked for: a read starting at 15599 was answered
#     with nothing on a real unit, even though 15599 answers on its own in a
#     single-register sweep.
#   15598/15602 = 50, 15604 = 240, 15605 = 126, 15606 = 300, 15608 = 900.
#     Apfuntimes read these as a 24.0 V system threshold, a 12.6 V starter
#     battery turn-on, and 300 W / 900 W power limits. Nobody has moved one of
#     them from the app and watched, so none of it is confirmed and none of it
#     is reported.
#   15610 = 125 and 15611 = 112 are thought to be the starter battery
#     low-voltage cutoff and recovery thresholds in 0.1 V, so 12.5 V and
#     11.2 V. Plausible, but unconfirmed: the app offers no setting that an
#     owner has watched these follow.
#   15613 = 0x1AAA, which looks like another word of 2-bit pairs like 15600.
#     Which pair means what has not been worked out.
#   15634 = 2 or 3, which haaarps matched to the app's station model preset:
#     2 for the Elite 300 preset, 3 for a custom voltage. The 28 Nov 2026 unit
#     reads 3 alongside hand-set 45.0 V and 400 W, which fits, but the rest of
#     the value set is unknown, so there is no enum to name yet and nothing to
#     report it as.
#   15651 is the unit's maximum rated total output in W: 1080 on the 28 Nov
#     2026 unit, which is the top of the "Charging power" range the app shows
#     for it, and 1200 on haaarps's. A rating of the hardware rather than
#     anything that changes, so it is not polled.


# Register 15600 contains both the system state and silent charging state.
# Each entry is: (system_on, silent_charging).
CHARGER2_CONTROL_STATES = {
    0x5529: (True, False),
    0xAA2A: (False, False),
    0xAA26: (False, True),
    0x5525: (True, True),
}


class Charger2ControlField(SharedRegisterControlField):
    """One boolean half of Charger 2 register 15600."""

    def __init__(self, name: FieldName, address: int, state_index: int):
        super().__init__(
            name, address, CHARGER2_CONTROL_STATES, state_index=state_index
        )


class Charger2SystemSwitchField(Charger2ControlField):
    """Charger 2 system on/off control."""

    def __init__(self, name: FieldName, address: int):
        super().__init__(name, address, state_index=0)


class Charger2SilentChargingField(Charger2ControlField):
    """Charger 2 silent charging control."""

    def __init__(self, name: FieldName, address: int):
        super().__init__(name, address, state_index=1)


# Register 15626 holds the reverse charging (starter battery) settings. The low
# two bits are the switch, the same 01 = on / 10 = off pairs as register 15600.
# The high byte is the selected mode, which the station keeps while reverse
# charging is off. Bits 2-7 read 0x68 in every dump taken so far and are left
# alone.
#
# Dumps from a Charger 2 on 26 Oct 2026: 0x0169 trickle on, 0x0269 pulse on,
# 0x0469 top-up on, 0x016A trickle selected but off, 0x046A top-up selected but
# off. Pulse with the switch off has never been dumped, so this rule predicts
# 0x026A for it. Two mode bits have never been seen set together.
#
# A live read through this library on 31 Oct 2026 answered 15626 cleanly on a
# station that was idle, and the Bluetti app on that unit showed Reverse
# charging = Disable, Mode = Top-up, Power = 200 W. 200 W was that unit's
# untouched default, so a Charger 2 that has never been configured reads as
# top-up selected with the switch off: the mode byte survives the switch being
# off, and it has a default rather than an empty value.
REVERSE_CHARGING_ON = 0b01
REVERSE_CHARGING_OFF = 0b10


def _reverse_charging_state(value: int) -> int | None:
    """The on/off bits of 15626, or None if the word is not a known layout.

    The high byte has to hold a known mode as well: a late answer meant for
    another register (0x5529 from 15600 showed up at 15626 in a test read) ends
    in 0b01, so the low bits alone would read as "on".
    """
    state = value & 0b11
    mode = value >> 8

    if mode not in {m.value for m in ReverseChargingMode}:
        return None
    if state not in (REVERSE_CHARGING_ON, REVERSE_CHARGING_OFF):
        return None

    return state


class Charger2ReverseChargingField(BoolField):
    """Reverse charging on/off, the low two bits of register 15626.

    Read only for now: the register is shared with the mode, so a write has to
    be a read-modify-write, and it starts pushing current into a car's starter
    battery, which a test bench may not be able to absorb. The Bluetti app
    already sets it. BoolField rather than SwitchField so Home Assistant shows
    a read-only state instead of a switch that would always be refused.

    compose() is the write side's bit handling, kept here so that making this a
    control later is a base class change rather than a rewrite. Nothing calls it
    until the field is writeable, and the ctrl_ name is already the one it will
    keep; see the note where these two fields are registered.
    """

    def parse(self, data: bytes) -> bool:
        value = struct.unpack("!H", data)[0]
        state = _reverse_charging_state(value)

        if state == REVERSE_CHARGING_ON:
            return True
        if state == REVERSE_CHARGING_OFF:
            return False

        raise ValueError(
            f"Charger 2 reads 0x{value:04X} at register {self.address},"
            " which is not a reverse charging layout this integration knows"
        )

    def compose(self, current: int, value: bool) -> int | None:
        """Register word that sets this switch and keeps the rest of it."""
        if not isinstance(value, bool):
            return None
        if _reverse_charging_state(current) is None:
            return None

        state = REVERSE_CHARGING_ON if value else REVERSE_CHARGING_OFF
        return (current & ~0b11 & 0xFFFF) | state


class Charger2ReverseChargingModeField(EnumField):
    """Which reverse charging mode is selected, the high byte of register 15626.

    Read only, for the same reason as the switch, and an EnumField rather than a
    SelectField so it is reported as state rather than offered as a select.
    parse() checks the high byte only: a word whose switch bits are unknown is
    still a mode the station has selected, and the switch field reports that
    half of it.
    """

    def __init__(self, name: FieldName, address: int):
        super().__init__(name, address, ReverseChargingMode)

    def parse(self, data: bytes) -> ReverseChargingMode:
        value = struct.unpack("!H", data)[0]

        try:
            return ReverseChargingMode(value >> 8)
        except ValueError:
            raise ValueError(
                f"Charger 2 reads 0x{value:04X} at register {self.address},"
                " whose high byte is not a reverse charging mode"
            ) from None

    def compose(self, current: int, value) -> int | None:
        """Register word that selects this mode and keeps the switch bits."""
        option = self.to_option(value)
        if option is None or _reverse_charging_state(current) is None:
            return None

        return (option.value << 8) | (current & 0x00FF)


class CHARGER2(BaseDeviceV2):
    # The settings block is sparse: 15620 is 6 registers from 15626, and 15626
    # is 5 from 15631, so with the default gap of 4 each of the three would
    # cost its own round trip. Every register from 15599 to 15631 answered a
    # single-register sweep of 15560-15660 on 28 Nov 2026, and this station
    # already answers a 10-register read at 15531 on every cycle, so what is
    # widened here is the merge rather than the request size: max_poll_block
    # stays at the default. The cycle keeps the six requests it had before the
    # two charging settings were added, one of which is 7 registers wide
    # instead of 1. Answering a single register is not the same as answering a
    # read that starts at it, though: 15599 is skipped for that reason, see the
    # note on the field.
    max_poll_gap = 6

    def __init__(self):
        super().__init__(
            [
                DecimalField(FieldName.DC_INPUT_VOLTAGE, 15531, 1),
                DecimalField(FieldName.DC_INPUT_CURRENT, 15532, 2),
                UIntField(FieldName.DC_INPUT_POWER, 15534),

                DecimalField(FieldName.DC_2_OUTPUT_VOLTAGE, 15535, 1),
                SignedDecimalField(
                    FieldName.DC_2_OUTPUT_CURRENT, 15536, 2, multiplier=-1
                ),
                SignedDecimalField(
                    FieldName.DC_2_OUTPUT_POWER_TOTAL, 15538, 0, multiplier=-1
                ),

                DecimalField(FieldName.B_VOLTAGE, 15543, 1),
                SignedDecimalField(
                    FieldName.B_IO_POWER, 15546, 0, multiplier=-1
                ),
                # The Charger 2 has no battery of its own: register 15584
                # mirrors the SOC of the power station it is charging, so it is
                # the same integer percent as the common v2 field and takes the
                # same 0-100 range. Unbounded it published whatever the register
                # held -- a 0xFFFF "not reported" word, or a block answer filed
                # under the wrong register, which this station has been seen to
                # do -- as a percentage, where every other profile drops it.
                UIntField(FieldName.BATTERY_SOC, 15584, min=0, max=100),

                DecimalField(FieldName.B_ALT_VOLTAGE, 15539, 1),
                # Starter battery side. The raw registers read positive while the
                # vehicle (alternator) charges through the Charger 2 (seen:
                # 0x1760 = 59.84 A, 0x030A = 778 W) and negative while reverse
                # charging feeds the starter battery (seen: 0xFCE0 = -8.00 A,
                # 0xFF9C = -100 W) -- the opposite raw polarity to the other
                # signed Charger 2 registers. Flipped with multiplier=-1 so a
                # given sign means the same direction of flow on both sides of
                # the device, which is what the Home Assistant power flow cards
                # the B_IO_POWER flip (15546) was chosen for rely on.
                SignedDecimalField(
                    FieldName.B_ALT_CURRENT, 15540, 2, multiplier=-1
                ),
                SignedDecimalField(
                    FieldName.B_ALT_IO_POWER, 15542, 0, multiplier=-1
                ),

                # The app's charging settings, reported so they are visible
                # outside the app. The app writes both; nothing here does,
                # because they decide what the Charger 2 pushes into the
                # station.
                #
                # Charging Voltage, in 0.1 V: the app set to 45.0 V and to
                # 40.0 V read back 0x01C2 (450) and 0x0190 (400). Register
                # 15603 is a mirror of it, both holding the same 0.1 V figure
                # (haaarps read 560 = 56.0 V at 15603, and the 28 Nov 2026 dump
                # has the two words agreeing). The mirror is the copy that gets
                # polled: asking for 15599, alone or together with 15600, was
                # answered with nothing on a real unit, and the dead read took
                # the control word at 15600 down with it. Asking here instead
                # shares the read of that control word at no extra cost.
                DecimalField(FieldName.CHARGING_VOLTAGE, 15603, 1),
                # Charging Power, in W: the app set to 400 W and then to 300 W
                # moved 15620 from 0x0190 to 0x012C, so the word is the watt
                # count itself, big-endian, with no scaling, and the high byte
                # is in use above 255 W. haaarps saw 1200 there with a station
                # model preset selected and 600 in custom mode, and 1200 was
                # also that unit's rating at 15651, so with a preset the
                # register may hold the preset's own maximum rather than a
                # figure the owner chose.
                UIntField(FieldName.CHARGING_POWER, 15620),

                Charger2SystemSwitchField(
                    FieldName.CTRL_SYSTEM_ON_OFF,
                    15600,
                ),
                Charger2SilentChargingField(
                    FieldName.CTRL_SILENT_CHARGING,
                    15600,
                ),
                # Reverse charging (starter battery) state. Reported, not
                # written: these two share register 15626, so a write has to be
                # a read-modify-write, and it moves current towards a car's
                # starter battery. The Bluetti app already sets both.
                #
                # They keep the ctrl_ prefix anyway. Reading 15626 is safe and
                # the layout is proven; what is unproven is writing it, so only
                # the writeability is on hold. The prefix is the name these
                # fields will carry once the write side is tested against real
                # hardware, and a consumer that has wired up the entity today
                # would break on a rename then, so the naming convention is
                # settled now rather than revisited later.
                Charger2ReverseChargingField(
                    FieldName.CTRL_REVERSE_CHARGING,
                    15626,
                ),
                Charger2ReverseChargingModeField(
                    FieldName.CTRL_REVERSE_CHARGING_MODE,
                    15626,
                ),
                # A setting, not a measurement: the power of the top-up mode
                # in W (app: Top-up -> Power). Changing it in the app from
                # 100 to 150 W changed 15631 from 0x0064 to 0x0096, so the word
                # is the watt count itself, big-endian, with no scaling. The app
                # allows 100-800 W (0x0064 to 0x0320), which is why the whole
                # 16 bit word is read: 300 W reads back as 0x012C, so above
                # 255 W the high byte is in use. Settings seen on real units so
                # far: 100, 150, 200 (the default on a unit whose setting has
                # never been changed) and 300 W. The app accepts 300 W quietly
                # but entering 301 W brings up "High power may damage the
                # battery, Continue?", so 300 W is the ceiling Bluetti offers
                # without a confirmation, well under the 800 W slider maximum.
                # The step is 1 W: 299 W is accepted alongside 300 W. Still
                # read only, because no write has been tried on a device and it
                # is not known whether the firmware refuses anything the app
                # only warns about; a write range should start from that 300 W
                # ceiling rather than the slider's 800 W.
                UIntField(FieldName.REVERSE_CHARGING_TOP_UP_POWER, 15631),

                SwapStringField(FieldName.DEVICE_TYPE, 15500, 6),
                SerialNumberField(FieldName.DEVICE_SN, 15506),
            ],
            include_common_fields=False,
        )

    def build_write_command(self, name: str, value):
        # These controls share register 15600. Their writes must be
        # constructed by DeviceWriter using a fresh read-modify-write.
        # Do not construct a standalone command for either field here.
        #
        # The reverse charging fields on 15626 share a register the same way,
        # but they are not writeable, so build_write_command already returns
        # None for them. If they ever become writeable they have to join this
        # tuple (or go through their compose()): a standalone word there would
        # zero the mode byte, or the switch, along with it.
        if name in (
            FieldName.CTRL_SYSTEM_ON_OFF.value,
            FieldName.CTRL_SILENT_CHARGING.value,
        ):
            raise ValueError(
                "Charger 2 controls require a read-modify-write operation"
            )

        return super().build_write_command(name, value)
