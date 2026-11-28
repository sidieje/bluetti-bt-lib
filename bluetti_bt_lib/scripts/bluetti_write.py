
"""Bluetti write command."""

import argparse
import asyncio
import logging
from typing import Any

from bleak import BleakClient

from ..bluetooth import DeviceWriter, DeviceWriterConfig
from ..bluetooth.device_reader import DeviceReader, DeviceReaderConfig
from ..fields import OneWaySwitchField
from ..utils.device_builder import build_device
from bleak.exc import BleakError


async def async_write(
    address: str, type: str, encryption: bool, field: str, value: Any
):
    client = BleakClient(address)
    built = build_device(type + "12345678")

    if built is None:
        print("Unsupported powerstation type")
        return

    print("Client created")

    # A one-way switch has no value of its own to write: the word it sends is a
    # property of the field, so --on means "send the word" and there is nothing
    # for the caller to choose. -v overrides that word, which is how a model
    # whose word has not been confirmed gets swept without a rebuild per
    # candidate. The device here is built fresh for this run, so the override
    # cannot leak into anything else.
    one_way = next(
        (
            f
            for f in built.fields
            if f.name == field and isinstance(f, OneWaySwitchField)
        ),
        None,
    )
    if one_way is not None:
        if isinstance(value, int) and not isinstance(value, bool):
            if not 0 <= value <= 0xFFFF:
                print(f"Word out of range 0-65535: {value}")
                return
            one_way.action_value = value
            value = True
        if value is True:
            print(f"Writing {one_way.action_value} to register {one_way.address}")

    # A field that is half of a shared state word needs a reader to supply the
    # rest of that word, so the writer has to be built on the reader's link.
    needs_reader = built.requires_read_modify_write(field)

    # Initialised up front so the cleanup below can tell what was built.
    reader = None
    writer = None
    try:
        if needs_reader:
            # The reader and writer must share one BLE connection and lock.
            polling_lock = asyncio.Lock()

            reader = DeviceReader(
                address,
                built,
                asyncio.Future,
                DeviceReaderConfig(use_encryption=encryption),
                lock=polling_lock,
                ble_client=client,
            )

            print("Reader created")

            # Connect the shared BLE client before the reader sets up notifications.
            try:
                async with polling_lock:
                    if not client.is_connected:
                        await client.connect()

                    if not await reader.connect():
                        print("Unable to connect to device")
                        return
            except BleakError as err:
                print(f"Unable to connect to device: {err}")
                return

            writer = DeviceWriter(
                client,
                built,
                DeviceWriterConfig(use_encryption=encryption),
                lock=polling_lock,
                reader=reader,
            )

            # Reuse the reader's notification handler and encryption session.
            writer.attach(reader.encryption)

        else:
            # Preserve the existing path for other devices and fields.
            writer = DeviceWriter(
                client,
                built,
                DeviceWriterConfig(use_encryption=encryption),
            )

        print("Writer created")

        await writer.write(field, value)
    finally:
        # Three separate responsibilities: the reader stops its notification
        # subscription, the writer clears its own state, and this script --
        # which built the BleakClient -- owns the physical disconnect on every
        # path.  Neither library component drops a caller-supplied client:
        # DeviceReader leaves it alone by design, and an attached DeviceWriter
        # deliberately never touches the shared link (there the reader owns the
        # notifier, not the writer).
        #
        # Order matters: stop_notify needs a live connection, so the client
        # goes down last.  Both disconnect() methods take polling_lock, so
        # this must stay outside the `async with polling_lock` above or it
        # deadlocks against the same coroutine.
        #
        # Each step is guarded on its own: a failure stopping notifications
        # must not skip the disconnect that frees the powerstation.  Bare
        # Exception is deliberate -- asyncio.CancelledError derives from
        # BaseException and should keep propagating.
        if reader is not None:
            try:
                await reader.disconnect()
            except Exception as err:
                print(f"Error cleaning up reader: {err}")
        if writer is not None:
            try:
                await writer.disconnect()
            except Exception as err:
                print(f"Error cleaning up writer: {err}")
        try:
            if client.is_connected:
                await client.disconnect()
        except Exception as err:
            print(f"Error disconnecting client: {err}")


def start():
    """Entrypoint."""
    parser = argparse.ArgumentParser(description="Write to bluetti device")
    parser.add_argument("-m", "--mac", type=str, help="Mac-address of the powerstation")
    parser.add_argument(
        "-t", "--type", type=str, help="Type of the powerstation (AC70 f.ex.)"
    )
    value_group = parser.add_mutually_exclusive_group()
    value_group.add_argument(
        "--on", action="store_true", help="Turn the field on (takes no value)"
    )
    value_group.add_argument(
        "--off", action="store_true", help="Turn the field off (takes no value)"
    )
    parser.add_argument(
        "-v",
        "--value",
        type=int,
        help="Value to write (for a one-way switch, the word to send)",
    )
    parser.add_argument(
        "-s", "--select", type=str, help="Value to write to a Select/Enum field"
    )
    parser.add_argument(
        "-e",
        "--encryption",
        action="store_true",
        help="Add this if encryption is needed",
    )
    parser.add_argument("field", type=str, help="Field name (ctrl_dc f.ex.)")
    args = parser.parse_args()

    if args.mac is None or args.type is None or args.field is None:
        parser.print_help()
        return

    # No value given
    if not (args.on or args.off or args.value is not None or args.select):
        parser.print_help()
        return

    # --on/--off are flags now; precedence stays select > value > off > on.
    if args.select:
        value = args.select
    elif args.value is not None:
        value = args.value
    elif args.off:
        value = False
    else:
        value = True

    logging.basicConfig(level=logging.WARNING)

    asyncio.run(
        async_write(
            args.mac,
            args.type,
            args.encryption,
            args.field,
            value,
        )
    )


if __name__ == "__main__":
    start()
