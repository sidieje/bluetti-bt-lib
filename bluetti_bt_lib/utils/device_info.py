"""Device info helper."""

from ..devices import DEVICE_NAME_RE


def get_type_by_bt_name(bt_name: str) -> str | None:
    """Check bluetooth name and return type if supported."""

    # Some devices advertise no name, and re.match() fails on None.
    if bt_name is None:
        return None

    match = DEVICE_NAME_RE.match(bt_name)

    if match is None:
        return None

    return match[1]
