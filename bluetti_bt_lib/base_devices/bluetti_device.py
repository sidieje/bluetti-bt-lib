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

# Asking for one field at a time costs a radio round trip each, and a station
# with 28 of them spends most of a poll cycle waiting for answers. Fields that
# sit near each other are read as one block instead: the answer carries the
# whole range and parse() picks the fields out by offset.
#
# The block limit is the 10 register chunk that the full range scan
# (bluetti_readall) already sends, which is a request size stations are known
# to answer. The gap limit says how many unread registers it is worth carrying
# along to save a round trip. Battery pack fields are not merged; see
# BluettiDevice.__init__.
MAX_POLL_BLOCK = 10
MAX_POLL_GAP = 4

# How many polls in a row a field has to be unparseable before it is worth a
# warning. A station that is waking up reports a control word that is not in the
# table for a cycle or two (a Charger 2 reads 0x0089 at 15600 as it comes up
# with solar input, and 0x001E for a minute after a hard disconnect), and the
# field is back on the next poll. A value that keeps failing is a different
# matter, so the streak is what speaks up.
PERSISTENT_SKIP_POLLS = 3

# Other fields describe the station rather than what it is doing: its identity,
# its firmware, and the Wi-Fi name it was last told to use. Those only change
# when someone intervenes, so asking for them every cycle is traffic that
# answers a question nobody asked. The reader asks for each one once per
# connection and reports the cached value afterwards; see DeviceReader.
#
# Keyed by field name, like the field categories below, so every device that
# declares one of these gets the saving for free. DeviceField.name holds the
# string, not the enum member.
#
# Write verification is not affected: the writer reads back the field it wrote
# through an explicit register list, so a field that is not polled is still
# checked after a write. Battery pack firmware (PACK_VER_*) is deliberately
# absent: those registers sit in the pack bank, which is walked separately, and
# a pack can be swapped while the station stays connected.
STARTUP_FIELDS = {
    FieldName.WIFI_NAME.value,
    FieldName.VER_BMS.value,
    FieldName.VER_ARM.value,
    FieldName.VER_DSP.value,
    FieldName.DEVICE_TYPE.value,
    FieldName.DEVICE_SN.value,
}


# Register 96 counts the battery packs that are installed. It is only useful to
# the pack walk, which decides how many slots to probe, and the walk is opt-in
# per cycle (see DeviceReader.read): a consumer that walks the slots now and
# then was paying a whole round trip for this one register on every other cycle.
#
# Deliberately not folded into STARTUP_FIELDS, because the answer is not
# permanent the way a serial number is: a pack can be swapped while the station
# stays connected, and a consumer that does walk the slots needs to notice. The
# reader asks for it once per connection only while the walk is switched off,
# and polls it normally on the cycles that walk.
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
    # Block and gap limits for this profile. The defaults are the request sizes
    # every station is known to answer. A profile may widen them, which trades
    # fewer round trips for a longer answer, and for a wider blast radius if
    # that station refuses the wider read, so it is only done where the wider
    # read has been checked against real hardware.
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

        # Per field that parse() had to leave out: the reason last reported,
        # and how many reads of that same value were skipped quietly since.
        self._skipped_fields: dict[str, tuple[str, int]] = {}
        # Registers already reported for the block being parsed right now.
        self._skipped_block: set[int] = set()

        self.fields.sort(key=lambda f: f.address)
        self.pack_fields.sort(key=lambda f: f.address)

        # Split the fields into what is worth asking for every cycle and what
        # only has to be answered once. parse() still walks the whole field
        # list, so a startup block that happens to cover a live register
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
        # The startup set keeps the default limits even for a profile that
        # merges harder. It is asked for once per connection rather than every
        # cycle, so a wider block there saves no round trip, and it would put
        # the identity and firmware fields behind a request size that has not
        # been checked on that station.
        self.startup_registers: List[ReadableRegisters] = _polling_blocks(
            self.startup_fields
        )
        self.pack_polling_registers: List[ReadableRegisters] = []

        # The same cycle minus the pack-count register, for a consumer that is
        # not walking the slots this cycle. Left as the normal blocks unless the
        # profile can walk slots and declares a pack-count field.
        self.pack_count_fields: List[DeviceField] = []
        self.packless_polling_registers: List[ReadableRegisters] = self.polling_registers

        # No pack walk without both slots to walk and fields to read there. A
        # profile that declares pack fields but leaves max_packs at 0 is
        # switched off on purpose, not half-wired: EP600 does exactly that
        # because no V2 bank selector has been confirmed on hardware.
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

        # Pack fields are not merged. Their bank is switched by a selector write
        # followed by a settle wait, and an AC300 was seen ignoring a merged
        # 98+2 read that the same station answers as two separate reads. The
        # walk only saves one request per slot, which is not worth that risk.
        for f in self.pack_fields:
            self.pack_polling_registers.append(ReadableRegisters(f.address, f.size))

    def get_polling_registers(self) -> List[ReadableRegisters]:
        """Returns all registers required to poll device fields"""
        return self.polling_registers

    def get_packless_polling_registers(self) -> List[ReadableRegisters]:
        """The polling blocks without the register that counts battery packs.

        A cycle that is not walking the pack slots has no use for it; see
        PACK_COUNT_FIELDS. Same fields otherwise, so the blocks are usually
        just the polling blocks with one of them missing.
        """
        return self.packless_polling_registers

    def get_startup_registers(self) -> List[ReadableRegisters]:
        """Returns the registers for the fields that only answer once"""
        return self.startup_registers

    def coalesce_fields(self, fields: List[DeviceField]) -> List[ReadableRegisters]:
        """Cover the given fields with as few read requests as the limits allow.

        A block covers a range, so re-asking for the few startup fields that
        are still unanswered is cheaper than asking for the startup set again.
        Uses the default limits, like the startup set it is re-asking for.
        """
        return _polling_blocks(fields)

    def get_pack_polling_registers(self) -> List[ReadableRegisters]:
        """Returns all registers required to poll device battery pack fields"""
        return self.pack_polling_registers

    def get_full_registers_range(self) -> List[ReadableRegisters]:
        """Returns all registers which are tested with the readall command"""
        raise NotImplementedError

    def get_iot_version(self) -> int:
        """Get the IoT protocol version of the device"""
        raise NotImplementedError

    def get_pack_selector(self, pack: int) -> WriteableRegister:
        """Returns the register to request a specific battery pack.

        Only BaseDeviceV1 implements this. BaseDeviceV2 has its override
        commented out because no V2 station has been available to confirm the
        selector register, and its profiles therefore keep max_packs at 0,
        which stops the reader from ever reaching this (see devices/ep600.py).
        """
        raise NotImplementedError

    def get_pack_selector_register(self) -> int | None:
        """Address of the register that picks which pack bank is readable.

        None when the profile has no bank selector. The reader uses it to put
        the value back after probing the slots: writing slot numbers into this
        register changes the number of packs the station reports. Only
        BaseDeviceV1 provides one, like get_pack_selector().
        """
        return None

    def parse(
        self, starting_address: int, data: bytes, pack_num: int | None = None
    ) -> dict:
        """Parse data"""

        # Offsets and size are counted in 2 byte chunks, so for the range we
        # need to divide the byte size by 2
        data_size = int(len(data) / 2)

        # Filter out fields not in range
        r = range(starting_address, starting_address + data_size)
        fields = [
            f
            for f in (self.fields + self.pack_fields)
            if f.address in r and f.address + f.size - 1 in r
        ]

        # Parse fields
        parsed = {}
        # Two fields can sit on one register (ctrl_system_on_off and
        # ctrl_silent_charging are both register 15600 on a Charger 2), so one
        # bad word there is one fault. Only the first field to trip over an
        # address in this block reports it.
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
                # One field with a value it does not know (a Charger 2 that
                # briefly reports an unknown control word right after a
                # reconnect, for one) must not cost the whole cycle: leave
                # that field out and keep the others.
                #
                # struct.error is deliberately not caught. A truncated answer
                # never gets here: the reader only accepts a frame whose
                # length, byte count and CRC match the request, and the filter
                # above only hands a field to parse() when all of its
                # registers are inside the data, so field_data is always
                # 2 * f.size bytes long. A struct.error would mean a field
                # whose parse() disagrees with its own size, which is a bug in
                # that field and should fail loudly rather than be skipped.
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

        A station that is waking up reads a control word that is not in the
        table for a cycle or two, and the field is back on the next poll, so the
        first skips go to debug and only a streak that lasts
        PERSISTENT_SKIP_POLLS polls in a row warns. A station that sits in such
        a state would otherwise repeat the same warning on every poll, which
        says nothing new after the first one. Once the field parses again the
        count starts over, so a later recurrence has to build a streak again.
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
            # One warning per streak: a station that sits in this state for an
            # hour would otherwise repeat it on every poll.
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

        A SharedRegisterControlField is one half of a state word, so the word to
        send depends on what the register already holds and the writer needs a
        reader to ask. A caller that only has a field name - the write script,
        which decides how to build its writer before it has one - asks here
        instead of naming the fields it has seen before.
        """
        return any(
            f.name == name and isinstance(f, SharedRegisterControlField)
            for f in self.fields
        )

    def build_write_command(self, name: str, value: Any) -> WriteableRegister | None:
        """Build a command to write values to the device"""

        matches = [f for f in self.fields if f.name == name]
        fields = [f for f in matches if f.is_writeable()]

        if len(fields) == 0:
            return None

        field = next(iter(fields))

        # Convert value to an integer if its not already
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
                # Turning a one-way switch off asks for the state it is always
                # in. There is no word there that means "stay on", so there is
                # no command to build; DeviceWriter answers the request
                # without one rather than reporting it as a rejected write.
                return None
            value = field.action_value
        elif isinstance(field, SelectField):
            option = field.to_option(value)
            if option is None:
                # Not an option this field can hold.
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
        """Returns all bool fields for this device"""
        return [
            f
            for f in self.fields
            if (isinstance(f, BoolField) or isinstance(f, BoolFieldNonZero))
            and not isinstance(f, SwitchField)
        ]

    def get_switch_fields(self):
        """Returns all switch fields for this device"""
        return [f for f in self.fields if isinstance(f, SwitchField)]

    def get_select_fields(self):
        """Returns all select fields for this device"""
        return [f for f in self.fields if isinstance(f, SelectField)]

    def get_sensor_fields(self):
        """Returns all sensor fields for this device"""
        return [
            f
            for f in self.fields
            if not isinstance(f, BoolField)
            and not isinstance(f, BoolFieldNonZero)
            and not isinstance(f, SwitchField)
            and not isinstance(f, SelectField)
        ]
