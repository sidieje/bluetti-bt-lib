import logging
from typing import Any, List

from ..registers import ReadableRegisters, WriteableRegister
from ..fields import (
    DeviceField,
    BoolField,
    BoolFieldNonZero,
    SwitchField,
    PulseSwitchField,
    OneWaySwitchField,
    SelectField,
    NumberField,
    SharedRegisterControlField,
    FieldName,
)

_LOGGER = logging.getLogger(__name__)

# A single field request costs a poll, so nearby fields are read in blocks. The
# block limit is the 10-register chunk bluetti_readall sends; the gap limit is
# how many unread registers are worth carrying. Pack fields are not merged; see
# BluettiDevice.__init__.
MAX_POLL_BLOCK = 10
MAX_POLL_GAP = 4

# How many polls in a row a field must fail to parse before it is warned about.
# A station that is waking up can report control words that are not in its table
# for a cycle or two and then recover, so one failure is not worth a warning.
PERSISTENT_SKIP_POLLS = 3

# Mostly static station fields like firmware version, serial number and Wi-Fi
# SSID are read once per connection and further reports are the cached value
# (see DeviceReader). Every device that declares one of these fields benefits
# from reduced polling.
STARTUP_FIELDS = {
    FieldName.WIFI_NAME.value,
    FieldName.VER_BMS.value,
    FieldName.VER_ARM.value,
    FieldName.VER_DSP.value,
    FieldName.DEVICE_TYPE.value,
    FieldName.DEVICE_SN.value,
}


# Register 96 counts the installed battery packs and reports how many slots the
# pack walk probes. A cycle that is not walking drops it from the block list and
# asks once per connection instead (see DeviceReader.read).
PACK_COUNT_FIELDS = {
    FieldName.PACK_NUM.value,
}


def _polling_blocks(
    fields: List[DeviceField],
    max_block: int = MAX_POLL_BLOCK,
    max_gap: int = MAX_POLL_GAP,
) -> List[ReadableRegisters]:
    """Cover the fields with as few read requests as those two limits allow."""
    blocks: List[ReadableRegisters] = []

    for field in fields:
        end = field.address + field.size - 1

        if blocks:
            start = blocks[-1].starting_address
            covered_end = start + blocks[-1].quantity - 1
            block_end = max(end, covered_end)

            if (
                field.address - covered_end <= max_gap
                and block_end - start + 1 <= max_block
            ):
                blocks[-1] = ReadableRegisters(start, block_end - start + 1)
                continue

        blocks.append(ReadableRegisters(field.address, field.size))

    return blocks


class BluettiDevice:
    # Per-profile overrides. The defaults are request sizes every station is
    # known to answer. Widening them means fewer requests but a bigger failure
    # if the station refuses, so only for hardware that has answered them.
    max_poll_block: int = MAX_POLL_BLOCK
    max_poll_gap: int = MAX_POLL_GAP

    def __init__(
        self,
        fields: List[DeviceField],
        pack_fields: List[DeviceField] = [],
        max_packs: int = 0,
    ):
        self.fields = fields
        self.pack_fields = pack_fields
        self.max_packs = max_packs

        # Per field parse() skipped: the last reason and how many polls in a row.
        self._skipped_fields: dict[str, tuple[str, int]] = {}
        # Registers already reported for the block being parsed.
        self._skipped_block: set[int] = set()

        self.fields.sort(key=lambda f: f.address)
        self.pack_fields.sort(key=lambda f: f.address)

        # Split into per-cycle and once-per-connection fields. parse() walks the
        # whole field list, so a startup block that covers a live register
        # reports that register too.
        self.startup_fields: List[DeviceField] = [
            f for f in self.fields if f.name in STARTUP_FIELDS
        ]
        self.polling_fields: List[DeviceField] = [
            f for f in self.fields if f.name not in STARTUP_FIELDS
        ]

        self.polling_registers: List[ReadableRegisters] = _polling_blocks(
            self.polling_fields, self.max_poll_block, self.max_poll_gap
        )
        # Default limits: asked once per connection, so a wider block saves
        # nothing and would use a request size untested on this station.
        self.startup_registers: List[ReadableRegisters] = _polling_blocks(
            self.startup_fields
        )
        self.pack_polling_registers: List[ReadableRegisters] = []

        # Blocks for a cycle that is not walking the slots; the pack-count
        # register is removed from them below when the profile can walk.
        self.pack_count_fields: List[DeviceField] = []
        self.packless_polling_registers: List[ReadableRegisters] = self.polling_registers

        # A pack walk needs both slots and fields to read there. Pack fields
        # with max_packs 0 are disabled on purpose -- EP600, because no V2 bank
        # selector has been confirmed on hardware.
        if len(self.pack_fields) == 0 or max_packs == 0:
            return

        self.pack_count_fields = [
            f for f in self.polling_fields if f.name in PACK_COUNT_FIELDS
        ]
        if self.pack_count_fields:
            self.packless_polling_registers = _polling_blocks(
                [f for f in self.polling_fields if f.name not in PACK_COUNT_FIELDS],
                self.max_poll_block,
                self.max_poll_gap,
            )

        # Pack fields are not merged: their bank is switched by a selector write
        # plus a settle wait, and an AC300 ignored a merged 98+2 read that it
        # answers fine as two reads. Saving one request per slot is not worth it.
        for f in self.pack_fields:
            self.pack_polling_registers.append(ReadableRegisters(f.address, f.size))

    def get_polling_registers(self) -> List[ReadableRegisters]:
        return self.polling_registers

    def get_packless_polling_registers(self) -> List[ReadableRegisters]:
        """Polling blocks for a cycle that is not walking packs."""
        return self.packless_polling_registers

    def get_startup_registers(self) -> List[ReadableRegisters]:
        return self.startup_registers

    def coalesce_fields(self, fields: List[DeviceField]) -> List[ReadableRegisters]:
        """Cover the given fields with as few read requests as the limits allow.

        Used to re-ask only the startup fields still unanswered. Default limits.
        """
        return _polling_blocks(fields)

    def get_pack_polling_registers(self) -> List[ReadableRegisters]:
        return self.pack_polling_registers

    def get_full_registers_range(self) -> List[ReadableRegisters]:
        """Returns all registers which are tested with the readall command"""
        raise NotImplementedError

    def get_iot_version(self) -> int:
        """Get the IoT protocol version of the device"""
        raise NotImplementedError

    def get_pack_selector(self, pack: int) -> WriteableRegister:
        """Returns the register to request a specific battery pack.

        Only BaseDeviceV1 implements this; V2 profiles keep max_packs at 0, so
        the reader never reaches it (see devices/ep600.py).
        """
        raise NotImplementedError

    def get_pack_selector_register(self) -> int | None:
        """Address of the register that picks which pack bank is readable.

        None when the profile has no bank selector. The reader restores it after
        probing slots: writing slot numbers changes the reported pack count.
        """
        return None

    def parse(
        self, starting_address: int, data: bytes, pack_num: int | None = None
    ) -> dict:
        """Turn a block answer into the field values it carries."""

        # Addresses and sizes are counted in 2-byte registers.
        data_size = int(len(data) / 2)

        r = range(starting_address, starting_address + data_size)
        fields = [
            f
            for f in (self.fields + self.pack_fields)
            if f.address in r and f.address + f.size - 1 in r
        ]

        parsed = {}
        # Two fields can share a register, so one bad word there is one fault:
        # only the first field to trip over an address in this block reports it.
        self._skipped_block.clear()
        for f in fields:
            data_start = 2 * (f.address - starting_address)
            field_data = data[data_start : data_start + 2 * f.size]
            if pack_num is not None and f in self.pack_fields:
                key = f"pack_{str(pack_num)}_{f.name}"
            else:
                key = f.name
            try:
                value = f.parse(field_data)
            except ValueError as err:
                # One field with a value it does not know must not cost the
                # whole cycle. struct.error is not caught: the reader only
                # accepts a frame matching the request, so one here means the
                # field's parse() disagrees with its own size -- a bug that
                # should fail loudly rather than be skipped.
                self._report_skipped_field(key, err, f)
                continue
            self._clear_skipped_field(key)
            if not f.in_range(value):
                continue
            parsed[key] = value

        return parsed

    def _report_skipped_field(
        self, key: str, err: ValueError, field: FieldName
    ) -> None:
        """Log a field that was left out, once per register and value.

        The first skips go to debug; only a streak PERSISTENT_SKIP_POLLS long
        warns. A field that parses again resets the count.
        """
        if field.address in self._skipped_block:
            return
        self._skipped_block.add(field.address)

        reason = str(err)
        last, streak = self._skipped_fields.get(key, ("", 0))
        count = streak + 1 if reason == last else 1
        self._skipped_fields[key] = (reason, count)

        if count < PERSISTENT_SKIP_POLLS:
            level = logging.DEBUG
            note = "it usually clears by itself"
        elif count == PERSISTENT_SKIP_POLLS:
            level = logging.WARNING
            note = "the value stays unavailable until the station reports another"
        else:
            level = logging.DEBUG
            note = "already reported once"

        _LOGGER.log(
            level,
            "Skipping %s: %s (%d poll(s) in a row; %s)",
            key,
            reason,
            count,
            note,
        )

    def _clear_skipped_field(self, key: str) -> None:
        """Note that a field that was being skipped parses again."""
        last = self._skipped_fields.pop(key, None)
        if last is not None:
            _LOGGER.debug(
                "%s parses again after %d skipped read(s)", key, last[1]
            )

    def requires_read_modify_write(self, name: str) -> bool:
        """True when writing this field means rewriting a whole register.

        A SharedRegisterControlField is half of a state word, so the word to
        send depends on what the register already holds and the writer needs a
        reader to ask. Callers that only have a field name ask here.
        """
        return any(
            f.name == name and isinstance(f, SharedRegisterControlField)
            for f in self.fields
        )

    def build_write_command(self, name: str, value: Any) -> WriteableRegister | None:
        """Turn a field name and value into the register write to send."""

        matches = [f for f in self.fields if f.name == name]
        fields = [f for f in matches if f.is_writeable()]

        if len(fields) == 0:
            return None

        field = next(iter(fields))

        # Each field type decides what it accepts and how the value becomes a
        # register word.
        if isinstance(field, PulseSwitchField):
            if not field.allowed_write_type(value):
                return None
            # The station takes one fixed pulse whichever way it is asked to
            # move; which way it goes depends on the state it is already in.
            value = field.pulse_value
        elif isinstance(field, OneWaySwitchField):
            if not field.allowed_write_type(value):
                return None
            if not value:
                # A one-way switch is already in the state "off" asks for, and no
                # word means "stay on", so there is nothing to send. DeviceWriter
                # answers the request without a command, not a rejected write.
                return None
            value = field.action_value
        elif isinstance(field, SelectField):
            option = field.to_option(value)
            if option is None:
                return None
            value = option.value
        elif isinstance(field, SwitchField):
            if not field.allowed_write_type(value):
                # Truthiness would otherwise decide for the caller: 2, -1 and
                # "true" all land as ON while None and "" land as OFF.
                return None
            value = 1 if value else 0
        elif isinstance(field, NumberField):
            if not field.allowed_write_type(value) or not field.in_range(value):
                return None
            value = int(value)

        return WriteableRegister(field.write_address, value)

    def get_bool_fields(self):
        return [
            f
            for f in self.fields
            if (isinstance(f, BoolField) or isinstance(f, BoolFieldNonZero))
            and not isinstance(f, SwitchField)
        ]

    def get_switch_fields(self):
        return [f for f in self.fields if isinstance(f, SwitchField)]

    def get_select_fields(self):
        return [f for f in self.fields if isinstance(f, SelectField)]

    def get_sensor_fields(self):
        return [
            f
            for f in self.fields
            if not isinstance(f, BoolField)
            and not isinstance(f, BoolFieldNonZero)
            and not isinstance(f, SwitchField)
            and not isinstance(f, SelectField)
        ]
