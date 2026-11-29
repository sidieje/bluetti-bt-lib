from typing import List

from . import BluettiDevice
from ..fields import DeviceField
from ..fields import FieldName, SwapStringField, UIntField, SerialNumberField
from ..registers import ReadableRegisters


class BaseDeviceV2(BluettiDevice):
    def __init__(
        self,
        additional_fields: List[DeviceField] = [],
        pack_fields: List[DeviceField] = [],
        max_packs: int = 0,
        include_common_fields: bool = True,
    ):
        common_fields = (
            [
                SwapStringField(FieldName.DEVICE_TYPE, 110, 6),
                SerialNumberField(FieldName.DEVICE_SN, 116),
                UIntField(FieldName.BATTERY_SOC, 102, min=0, max=100),
            ]
            if include_common_fields
            else []
        )

        super().__init__(
            common_fields + additional_fields,
            pack_fields,
            max_packs,
        )

    def get_full_registers_range(self) -> List[ReadableRegisters]:
        return [ReadableRegisters(i, 10) for i in range(0, 20000, 10)]

    def get_iot_version(self) -> int:
        return 2

    # V2 pack polling is off, so both pack methods below are commented out
    # rather than deleted; that is why EP600, the only V2 profile with pack
    # fields, keeps max_packs at 0. Both have to come back together --
    # uncommenting one is not enough to enable the walk -- along with
    # WriteableRegister in the ..registers import above.
    #
    # Neither is tested. The selector address was guessed twice and confirmed
    # neither time. get_pack_selector_register() is inherited from
    # BluettiDevice, which reports None for "no bank selector", so the reader
    # would not save and restore the bank either. devices/ep600.py has the
    # checklist for resuming.
    # def get_pack_selector(self, pack: int) -> WriteableRegister:
    #     return WriteableRegister(7000, pack)
    #
    # def get_pack_selector_register(self) -> int:
    #     return 7000
