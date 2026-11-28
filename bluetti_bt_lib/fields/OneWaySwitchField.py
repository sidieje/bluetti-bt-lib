from . import FieldName, SwitchField


class OneWaySwitchField(SwitchField):
    """A switch that fires an action the station cannot be talked back out of.

    The Elite 100 V2's power off is why this exists. Writing 1 to 2013 shuts the
    station down, and that is all 2013 will do for it: unlike the Apex 300, this
    model has no standby, so nothing is left listening for a wake command, and
    the only way back on is the owner pressing the front panel.

    A SwitchField cannot describe that. It writes the 0 or 1 it reads back and
    is confirmed by reading that value again, so a power off here would go out
    as a 1 the station does not act on, and then be reported as a write that
    had not landed because the station had gone. A PulseSwitchField assumes the
    pulse can move the state either way and that the state afterwards can be
    read to confirm it; neither holds when there is no state to move back.

    So the field carries the word to send in ``action_value`` and reports off
    whatever the register holds, because there is no state behind the switch: a
    station still answering has not been switched off, and one that has is no
    longer answering. Writing off is therefore the state the switch is already
    in, so the writer sends nothing; writing on sends the word and is confirmed
    by the station having taken it, since nothing is left to read back.

    ``verification_delay`` is not offered: there is no read-back to give a
    window.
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
        # The switch has no state of its own, so the word is not looked at. A
        # BoolField would answer None for any word that is not 0 or 1 and the
        # field would be dropped from the poll as unparseable; reporting off
        # keeps it a state the consumer can rely on.
        return False
