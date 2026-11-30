from enum import Enum, unique


@unique
class WorkingModeV2alt(Enum):
    """Alternative numbering of the V2 working mode (register 2005).

    Seen on the Elite 300 only: Customized UPS mode, as the BLUETTI app and
    official integration label it, reads 3 here, a value WorkingModeV2 does not
    know. The other modes (PV Priority, Standard, Time Control) have not been
    seen, so they stay unmapped rather than guessed. Do not attach this enum to
    another model until its values have been seen there.
    """

    CUSTOMIZED = 3
