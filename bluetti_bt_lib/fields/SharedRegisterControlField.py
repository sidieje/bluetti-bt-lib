import struct
from typing import Any, Mapping

from . import FieldName, SwitchField


class SharedRegisterControlField(SwitchField):
    """One boolean control packed into a register shared with other controls.

    A Charger 2 keeps system on/off and silent charging in one register, 15600,
    and not as two bits: the station answers whole state words, of which only a
    handful are valid, so a bare 0 or 1 is a word it has never reported.
    Writing one control means reading the register and writing back a word that
    also says what the other control is doing.

    A field cannot do that alone -- it needs a fresh read -- so DeviceWriter
    performs the read-modify-write. ``state_table`` maps each word the station
    reports to the control values it stands for, and ``state_index`` is which
    of them this field is. Controls that share a register as plain 0/1 flags
    need none of this and stay SwitchFields.
    """

    def __init__(
        self,
        name: FieldName,
        address: int,
        state_table: Mapping[int, tuple[Any, ...]],
        state_index: int,
        verification_delay: float | None = None,
    ):
        super().__init__(name, address, verification_delay)
        self.state_table = state_table
        self.state_index = state_index

    def parse(self, data: bytes) -> bool:
        value = struct.unpack("!H", data)[0]

        try:
            state = self.state_table[value]
        except KeyError:
            raise ValueError(
                f"Register {self.address} reads 0x{value:04X}, which is not a"
                " control word this integration knows"
            ) from None

        return state[self.state_index]
