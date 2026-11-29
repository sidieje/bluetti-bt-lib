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


# Charger 2 registers not exposed as fields.
#
# 15514 follows the system switch; its function is unknown.
#
# 15596 mirrors 15600; 15599 mirrors 15603. Poll 15600-15603: block reads
# starting at 15599 fail, although individual reads of 15599 succeed.
#
# Tentative interpretations: 15598/15602 = 50; 15604 = 240 (24.0 V system
# threshold); 15605 = 126 (starter battery turn-on); 15606 = 300 and
# 15608 = 900 (power limits); 15610 = 125 and 15611 = 112 (starter battery
# low-voltage cutoff and recovery).
#
# 15613 = 0x1AAA; appears to use 2-bit pairs like 15600, meanings unknown.
# 15634 = 2 (Elite 300 preset) or 3 (custom voltage); other values unknown.
# 15651 is the unit's maximum rated output and the app's charging power limit.
# It is a static hardware rating, so is not polled.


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


# 15626: reverse charging switch in bits 0-1, mode in the high byte.
# Preserve bits 2-7 of the low byte (0x68) when writing.
# The mode defaults to top-up even when reverse charging is off.
REVERSE_CHARGING_ON = 0b01
REVERSE_CHARGING_OFF = 0b10


def _reverse_charging_state(value: int) -> int | None:
    """The on/off bits of 15626, or None if the word is not a known layout.

    The high byte must hold a known mode: a late answer meant for 15600 ends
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
    """Read-only reverse charging switch in register 15626.

    Writes require a read-modify-write and can send current to a vehicle
    battery.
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
    """Read-only reverse charging mode from the high byte of register 15626."""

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
    # A gap of 6 combines 15620 and 15626 in one poll block. 15631 remains
    # separate because the default maximum block size is 10.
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
                # 15584 mirrors the SOC of the connected station; 0-100 excludes
                # the unavailable value (0xFFFF) and misaddressed block
                # responses.
                UIntField(FieldName.BATTERY_SOC, 15584, min=0, max=100),

                DecimalField(FieldName.B_ALT_VOLTAGE, 15539, 1),
                # Alternator readings have the opposite raw polarity to the other
                # signed registers. Flip them so a given sign means the same
                # direction of flow on both sides of the device, as with
                # B_IO_POWER.
                SignedDecimalField(
                    FieldName.B_ALT_CURRENT, 15540, 2, multiplier=-1
                ),
                SignedDecimalField(
                    FieldName.B_ALT_IO_POWER, 15542, 0, multiplier=-1
                ),

                # The app's charging settings. The app writes both and nothing
                # here does, because they decide what the Charger 2 pushes into
                # the station.
                DecimalField(FieldName.CHARGING_VOLTAGE, 15603, 1),
                # Charging Power in W, unscaled. With a station model preset
                # selected this may hold the preset's own maximum rather than a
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
                # The ctrl_ names are kept so consumers don't break when the
                # write side has been tested.
                Charger2ReverseChargingField(
                    FieldName.CTRL_REVERSE_CHARGING,
                    15626,
                ),
                Charger2ReverseChargingModeField(
                    FieldName.CTRL_REVERSE_CHARGING_MODE,
                    15626,
                ),
                # Top-up power in W (1 W steps, app range 100-800 W). Read-only
                # pending write testing; the app warns above 300 W.
                UIntField(FieldName.REVERSE_CHARGING_TOP_UP_POWER, 15631),

                SwapStringField(FieldName.DEVICE_TYPE, 15500, 6),
                SerialNumberField(FieldName.DEVICE_SN, 15506),
            ],
            # V2's common fields put type, SN and SOC at 110, 116 and 102; this
            # station answers at 15500, 15506 and 15584 instead.
            include_common_fields=False,
        )

    def build_write_command(self, name: str, value):
        # These controls share register 15600 and require a read-modify-write.
        if name in (
            FieldName.CTRL_SYSTEM_ON_OFF.value,
            FieldName.CTRL_SILENT_CHARGING.value,
        ):
            raise ValueError(
                "Charger 2 controls require a read-modify-write operation"
            )

        return super().build_write_command(name, value)
