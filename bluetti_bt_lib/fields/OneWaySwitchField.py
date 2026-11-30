from . import FieldName, SwitchField


class OneWaySwitchField(SwitchField):
    """A switch that fires an action the station cannot be talked back out of.

    The Elite 100 V2's power off is the case: 1 to 2013 shuts the station down,
    and with no standby nothing is left listening for a wake command -- the
    front panel is the only way back on.

    A SwitchField writes the 0 or 1 it reads back and confirms by reading it
    again, so the word would go out unacted-on and then be reported as a failed
    write. A PulseSwitchField assumes the pulse moves the state either way and
    that the result can be read back; here there is no state to move back.

    So the word lives in ``action_value`` and the field reports off whatever
    the register holds: a station still answering has not been switched off.
    Writing off is already that state, so the writer sends nothing, and
    ``verification_delay`` is not offered -- there is no read-back to time.
    """

    def __init__(
        self,
        name: FieldName,
        address: int,
        action_value: int,
    ):
        super().__init__(name, address)
        self.action_value = action_value

    def parse(self, data: bytes) -> bool:
        # No state of its own, so the word is not looked at. A BoolField would
        # answer None for any word that is not 0 or 1, and the field would be
        # dropped from the poll as unparseable.
        return False
