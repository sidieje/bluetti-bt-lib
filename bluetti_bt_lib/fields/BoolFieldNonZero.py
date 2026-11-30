import struct

from . import DeviceField, FieldName


class BoolFieldNonZero(DeviceField):
    """Bool field where only value 1 means True.

    The AC2P's ac_output_on (2011) answers 3 for OFF, not 0, so any value other
    than 1 has to read as False rather than unknown.
    """

    def __init__(self, name: FieldName, address: int):
        super().__init__(name, address, 1)

    def parse(self, data: bytes) -> bool:
        num = struct.unpack("!H", data)[0]
        return num == 1
