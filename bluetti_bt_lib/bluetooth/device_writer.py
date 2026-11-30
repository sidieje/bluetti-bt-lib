import asyncio
import logging
import struct
from time import monotonic
from typing import Any
from dataclasses import dataclass

import async_timeout
from bleak import BleakClient
from bleak.exc import BleakError
from cryptography.exceptions import InvalidSignature

from .encryption import AES_BLOCK_SIZE, BluettiEncryption, Message, MessageType
from .bleak_errors import describe_bleak_error
from ..const import NOTIFY_UUID, WRITE_UUID
from ..base_devices import BluettiDevice
from ..fields import (
    EnumField,
    OneWaySwitchField,
    PulseSwitchField,
    SharedRegisterControlField,
)
from ..utils.privacy import mac_loggable
from .device_reader import DeviceReader, HANDSHAKE_TIMEOUT_SECONDS
from ..registers import ReadableRegisters, WriteableRegister


# Write verification is a window, not a pause: the first read-back goes out
# VERIFICATION_FIRST_READ_SECONDS after the write, then every
# VERIFICATION_REREAD_SECONDS until the register shows the new value or the
# window runs out.
VERIFICATION_FIRST_READ_SECONDS = 1.0
VERIFICATION_REREAD_SECONDS = 0.5

# Window used when a field does not declare its own. AC300 registers can lag a
# control by more than three seconds, and its UPS mode has landed outside a
# 3.5s window even though the write took effect.
DEFAULT_VERIFICATION_WINDOW_SECONDS = 4.0

# How long a standalone writer waits for the station to answer a write.
WRITE_ACK_TIMEOUT_SECONDS = 5


def _expected_readback(field_obj, value: Any) -> Any:
    """Put a requested write value in the form the field parses back to.

    A select option can be requested by Enum member, by the option name Home
    Assistant passes, or by the raw number, but the read-back always parses to
    the Enum member, so comparing them as they were fails.
    """
    if isinstance(field_obj, EnumField):
        option = field_obj.to_option(value)
        if option is not None:
            return option

    return value


@dataclass
class WriteVerificationResult:
    """Result of writing a field and reading its state back from the device.

    ``verified`` is False when no read-back across the window matched. The
    station may still have applied the change and only report the register
    later, so that means "not confirmed yet", not "the write failed".
    """

    write_succeeded: bool
    readback_succeeded: bool
    values: dict[str, Any] | None = None
    verified: bool = False

class DeviceWriterConfig:
    def __init__(self, timeout: int = 15, use_encryption: bool = False):
        self.timeout = timeout
        self.use_encryption = use_encryption


def _select_verification_delay(field_obj) -> float:
    """Pick how long a write's verification read-back may keep trying.

    A field can declare its own window for a setting that is genuinely slower
    to apply than the rest; everything else uses
    DEFAULT_VERIFICATION_WINDOW_SECONDS.
    """
    if field_obj is not None and field_obj.verification_delay is not None:
        return field_obj.verification_delay
    return DEFAULT_VERIFICATION_WINDOW_SECONDS


class DeviceWriter:
    def __init__(
        self,
        bleak_client: BleakClient,
        bluetti_device: BluettiDevice,
        config: DeviceWriterConfig = DeviceWriterConfig(),
        lock: asyncio.Lock | None = None,
        reader: DeviceReader | None = None,
    ):
        """Create a writer.

        One link, one lock: a writer sharing a reader's connection must
        serialise on the reader's polling_lock, since _write() calls
        read_locked() and an interleaved frame breaks the encrypted session.
        """
        self.client = bleak_client
        self.reader = reader
        self.bluetti_device = bluetti_device
        self.config = config
        if reader is None:
            self.polling_lock = lock or asyncio.Lock()
        else:
            try:
                reader_lock = reader.polling_lock
            except AttributeError:
                raise TypeError("reader must provide a polling_lock") from None
            if lock is not None and lock is not reader_lock:
                raise ValueError(
                    "lock must be the reader's polling_lock: one link, one lock"
                )
            self.polling_lock = reader_lock
        self.encryption = BluettiEncryption()
        self.encrypted_buffer = bytearray()
        self.encryption_ready = asyncio.Event()
        self.handshake_failed = False
        """Set when a key exchange cannot complete; only a new link fixes it."""
        self._handshake_failed_event = asyncio.Event()
        """Wakes _await_handshake() when the exchange failed instead of hung."""
        self.has_notifier = False
        self._connected = False
        self._owns_notifier = False
        self._borrowed_encryption = False
        self._attached = False
        """True when the client belongs to a DeviceReader's shared connection."""
        self._write_future: asyncio.Future[bytes] | None = None
        self._write_command: WriteableRegister | None = None
        """The write _write_future waits for; only its echo or exception settles it."""

        self.logger = logging.getLogger(
            f"{__name__}.{mac_loggable(bleak_client.address).replace(':', '_')}"
        )

    def attach(self, encryption: BluettiEncryption | None = None) -> None:
        """Attach to a client that is already connected and notifying.

        Use this when a DeviceReader and a DeviceWriter share one persistent
        connection. The reader owns the notifier, the handshake and the client,
        so the writer must not subscribe a second time, cannot wait for write
        acknowledgements it never receives, and leaves the connection alone in
        disconnect().

        Attaching does not establish the shared lock: pass the reader to the
        constructor (or its polling_lock as lock) so a poll and a write are
        never on the wire together.

        With use_encryption=True, pass the reader's BluettiEncryption as the
        session; without it _await_encryption_ready() refuses every write.
        """
        self._connected = True
        self._attached = True
        if encryption is not None:
            # Share the session rather than copy keys, so both sides stay in
            # sync. It is not ours to reset on disconnect.
            self.encryption = encryption
            self._borrowed_encryption = True
        self.encryption_ready.set()

    async def _await_encryption_ready(self) -> bool:
        """Wait for the handshake to finish before an encrypted write.

        The wait is bounded so the caller gets the reason rather than a bare
        timeout, and the reader is not locked out meanwhile.
        """
        # Only part of the write budget goes to the wait: the write itself
        # still needs time to be sent.
        wait_for = min(HANDSHAKE_TIMEOUT_SECONDS, self.config.timeout / 2)
        deadline = monotonic() + wait_for

        # Wait on the session this writer actually encrypts with, not the
        # reader's: attach() borrows that same object, and checking
        # self.encryption also refuses a writer attached without a session.
        while not self.encryption.is_ready_for_commands:
            if monotonic() >= deadline:
                self.logger.warning(
                    "Encryption session was not ready within %ss, so the write "
                    "was not sent",
                    wait_for,
                )
                return False

            await asyncio.sleep(0.1)

        return True

    async def _await_handshake(self) -> bool:
        """Wait for the key exchange of a fresh standalone connection.

        Returns as soon as the exchange completes or fails. A failed exchange
        never recovers over a live link -- the peer only sends a new challenge
        on a new connection -- so waiting out the timeout buys nothing.
        """
        ready = asyncio.ensure_future(self.encryption_ready.wait())
        failed = asyncio.ensure_future(self._handshake_failed_event.wait())
        try:
            done, _ = await asyncio.wait(
                {ready, failed},
                timeout=self.config.timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
        finally:
            ready.cancel()
            failed.cancel()

        if self.encryption_ready.is_set():
            return True

        if self.handshake_failed:
            self.logger.warning("Key exchange failed, dropping the connection")
        elif not done:
            self.logger.warning(
                "Key exchange did not complete within %ss", self.config.timeout
            )
        return False

    def _fail_handshake(self) -> None:
        """Stop waiting for a key exchange that cannot complete.

        Called from the notification callback, where raising is not an option
        because bleak runs it as a detached task and the exception is lost.
        """
        self.handshake_failed = True
        self._handshake_failed_event.set()

    async def _write_handshake(self, payload: bytes, what: str) -> bool:
        """Send a key exchange reply.

        A BleakError here would be swallowed by bleak's dispatch, leaving
        connect() waiting its full timeout for an event that can no longer
        arrive, so flag the handshake and give the connection up instead.
        """
        try:
            await self.client.write_gatt_char(WRITE_UUID, payload)
            return True
        except BleakError as err:
            self.logger.warning("Failed to send the %s: %s", what, err)
            self._fail_handshake()
            return False

    async def connect(self) -> bool:
        """Establish a persistent connection to the device.
        
        Call while holding the polling_lock; write() does that already.
        """
        if self._connected and self.client.is_connected:
            if (
                self.config.use_encryption
                and not self._attached
                and not self.encryption.is_ready_for_commands
            ):
                # The link is up but its session is not, so there is nothing to
                # encrypt a command with. The peer only restarts the exchange on
                # a new connection, so rebuilding here is what unblocks it.
                self.logger.warning(
                    "Connection carries no encryption session, reconnecting"
                )
                await self._mark_disconnected()
            else:
                return True

        if self._attached and self.config.use_encryption:
            # The link and its session belong to the reader. Reconnecting here
            # would bring the link up with no subscription and the old session,
            # so a write would go out with dead keys and look successful.
            if not self.client.is_connected:
                self.logger.warning(
                    "Shared connection is down; the client's owner reconnects "
                    "it (a reader with its own connection reconnects on a new "
                    "client, which needs a new writer)"
                )
                return False
            self._connected = True
            return True

        try:
            if not self.client.is_connected:
                self.logger.debug("Connecting to device")
                await self.client.connect()

            if (
                self.config.use_encryption
                and not self._attached
                and not self._owns_notifier
            ):
                # A standalone writer must re-subscribe on every new connection:
                # reconnecting reopens the GATT link on the same client object,
                # so the old subscription and handshake are gone. An attached
                # writer never owns a notifier -- the reader owns both.
                self.encryption_ready.clear()
                # Cleared here rather than in _mark_disconnected() so the flag
                # still records why the last attempt failed once it is torn down.
                self.handshake_failed = False
                self._handshake_failed_event.clear()
                await self.client.start_notify(
                    NOTIFY_UUID, self._notification_handler
                )
                self.has_notifier = True
                self._owns_notifier = True
                if not await self._await_handshake():
                    await self._mark_disconnected()
                    return False

            self.logger.debug("Connected to device")
            self._connected = True
            return True

        except BleakError as err:
            self.logger.warning("BLE connect failed: %s", describe_bleak_error(err))
            await self._mark_disconnected()
            return False
        except asyncio.CancelledError:
            # Propagate cancellation (HA reload/unload) after teardown.
            await self._mark_disconnected()
            raise
        except Exception as err:
            # Exception, not BaseException: KeyboardInterrupt, SystemExit and
            # GeneratorExit are not connection failures, and awaiting teardown
            # inside one turns shutdown into "coroutine ignored GeneratorExit".
            self.logger.warning("Unknown error during connect: %s", err)
            await self._mark_disconnected()
            return False

    async def _mark_disconnected(self) -> None:
        """Forget a dropped or half-established connection.

        A standalone writer's notifier ownership and session are cleared so the
        next connect() re-subscribes and re-runs the handshake. An attached
        writer leaves the reader's notifier, session and client alone.
        """
        self._connected = False

        if self._attached:
            return

        # The link may still be up with the subscription in place. Drop it
        # before the link goes, or the next connect() subscribes a second time,
        # which some backends (bleak-esphome) refuse for good.
        if self.has_notifier and self.client and self.client.is_connected:
            try:
                await self.client.stop_notify(NOTIFY_UUID)
            except Exception as err:
                # Cleanup must not hold up the reconnect, but a subscription the
                # backend kept is what a later double subscribe would come from.
                self.logger.debug("Failed to unsubscribe: %s", err)
        self.has_notifier = False
        self._owns_notifier = False
        if not self._borrowed_encryption:
            self.encryption.reset()
        self.encrypted_buffer.clear()
        self.encryption_ready.clear()

        if self.client and self.client.is_connected:
            try:
                await self.client.disconnect()
            except Exception as err:
                # Raising is normal on a link the stack already dropped, hence
                # debug rather than warning.
                self.logger.debug("Failed to disconnect: %s", err)

    async def disconnect(self):
        """Disconnect from the device.

        Every step is exception-safe and the state reset happens in a finally:
        a backend that already dropped the link raises things bleak does not
        wrap (COMError, OSError, RuntimeError), and a reset skipped here leaves
        the next connect() taking its fast path over a notifier that is gone.
        """
        if not self._connected:
            return

        async with self.polling_lock:
            try:
                if self.has_notifier:
                    try:
                        await self.client.stop_notify(NOTIFY_UUID)
                    except Exception as err:
                        # The subscription is not ours to retry either way:
                        # the flag goes down below regardless.
                        self.logger.debug("Failed to unsubscribe: %s", err)
                    self.has_notifier = False

                # Only disconnect clients this writer established. When attached,
                # the client belongs to the reader, and pulling it down here
                # would kill the reader's connection under it.
                if (
                    not self._attached
                    and self.client
                    and self.client.is_connected
                ):
                    try:
                        await self.client.disconnect()
                        self.logger.debug("Disconnected from device")
                    except Exception as err:
                        # Normal on a link the stack already dropped, hence
                        # debug rather than warning.
                        self.logger.debug("Failed to disconnect: %s", err)
            finally:
                # These belong to the writer alone, so they are reset even when
                # a step above raised: without them the next connect() skips the
                # subscription and the key exchange.
                self._owns_notifier = False
                if not self._borrowed_encryption:
                    self.encryption.reset()
                self.encrypted_buffer.clear()
                self.encryption_ready.clear()
                self.handshake_failed = False
                self._handshake_failed_event.clear()
                self._connected = False


    async def write(self, field: str, value: Any) -> bool:
        """Write a field, retaining the existing boolean API.

        A pulse control that already matches the request is skipped even when
        its state cannot be read; write_verified refuses instead. See _write().
        """
        return await self._write(field, value, verify=False)

    async def write_verified(
        self, field: str, value: Any
    ) -> WriteVerificationResult:
        """Write a field and read back its actual device state.

        A pulse control is only sent once its current state is known: skipped if
        it already matches the request, refused if the state word cannot be read.
        """
        result = await self._write(field, value, verify=True)
        assert isinstance(result, WriteVerificationResult)
        return result

    async def _write(
        self, field: str, value: Any, verify: bool
    ) -> bool | WriteVerificationResult:
        available_fields = {f.name: f for f in self.bluetti_device.fields}
        field_obj = available_fields.get(field)

        if field_obj is None:
            self.logger.error("Field not supported: %s", field)
            return (
                WriteVerificationResult(False, False)
                if verify
                else False
            )

        if verify and self.reader is None:
            self.logger.error("Verified writes require a DeviceReader")
            return WriteVerificationResult(False, False)

        # A SharedRegisterControlField is one boolean half of a state word, so
        # writing it is a read-modify-write: the word to send depends on what is
        # already there, which needs a reader. The field names the register, the
        # boolean and the legal words, so nothing here is per model.
        shared_control = (
            field_obj
            if isinstance(field_obj, SharedRegisterControlField)
            else None
        )
        is_shared_control = shared_control is not None
        # A pulse control is checked against the station's state before sending.
        pulse = field_obj if isinstance(field_obj, PulseSwitchField) else None
        # A one-way switch is checked against no state before, and not by a
        # read-back after.
        one_way = field_obj if isinstance(field_obj, OneWaySwitchField) else None
        device_label = type(self.bluetti_device).__name__

        if one_way is not None and value is False:
            # Turning it off asks for the state the switch is always in, and no
            # word on that register means "stay on". Answering without a command
            # keeps Home Assistant, which re-issues the call, off the error path.
            self.logger.debug(
                "%s is a one-way switch already reporting off: nothing to send",
                field,
            )
            return (
                WriteVerificationResult(
                    write_succeeded=True,
                    readback_succeeded=True,
                    values={field: False},
                    verified=True,
                )
                if verify
                else True
            )

        if is_shared_control:
            if not isinstance(value, bool):
                self.logger.error(
                    "%s control value must be bool: %s=%r", device_label, field, value
                )
                return (
                    WriteVerificationResult(False, False)
                    if verify
                    else False
                )
            if self.reader is None:
                self.logger.error(
                    "%s control %s requires a reader for register %d",
                    device_label,
                    field,
                    shared_control.address,
                )
                return (
                    WriteVerificationResult(False, False)
                    if verify
                    else False
                )
            command = None
        else:
            command = self.bluetti_device.build_write_command(field, value)
            if command is None:
                self.logger.error(
                    "Write rejected (field not writeable or value out of "
                    "range): %s=%r",
                    field,
                    value,
                )
                return (
                    WriteVerificationResult(False, False)
                    if verify
                    else False
                )

        write_succeeded = False

        async with self.polling_lock:
            try:
                async with async_timeout.timeout(self.config.timeout):
                    if not self._connected:
                        if not await self.connect():
                            return (
                                WriteVerificationResult(False, False)
                                if verify
                                else False
                            )

                    if self.config.use_encryption:
                        # Any encrypted write needs a session, not just a
                        # verified one, or aes_encrypt() runs with no key.
                        if not await self._await_encryption_ready():
                            return (
                                WriteVerificationResult(False, False)
                                if verify
                                else False
                            )

                    if is_shared_control:
                        address = shared_control.address
                        raw_data = await self.reader.read_locked(
                            [ReadableRegisters(address, 1)],
                            raw=True,
                        )
                        raw_word = raw_data.get(address) if raw_data else None

                        if raw_word is None or len(raw_word) != 2:
                            self.logger.warning(
                                "Unable to read valid %s register %d",
                                device_label,
                                address,
                            )
                            return (
                                WriteVerificationResult(False, False)
                                if verify
                                else False
                            )

                        current_word = struct.unpack("!H", raw_word)[0]
                        current_state = shared_control.state_table.get(current_word)

                        if current_state is None:
                            self.logger.warning(
                                "Unknown %s control value: 0x%04X",
                                device_label,
                                current_word,
                            )
                            return (
                                WriteVerificationResult(False, False)
                                if verify
                                else False
                            )

                        state = list(current_state)
                        state[shared_control.state_index] = value
                        new_state = tuple(state)

                        new_word = next(
                            (
                                word
                                for word, mapped_state
                                in shared_control.state_table.items()
                                if mapped_state == new_state
                            ),
                            None,
                        )
                        if new_word is None:
                            self.logger.error(
                                "No %s register value for state %s",
                                device_label,
                                new_state,
                            )
                            return (
                                WriteVerificationResult(False, False)
                                if verify
                                else False
                            )

                        command = WriteableRegister(address, new_word)

                    if pulse is not None and self.reader is not None:
                        # A pulse moves the station whichever way it is asked, so
                        # a request that already matches the reported state must
                        # not send one: the station would land in the other state
                        # and the read-backs would call that a write that had not
                        # landed. HA retries switch calls, so this is the norm.
                        current_values = await self.reader.read_locked(
                            [ReadableRegisters(pulse.address, pulse.size)]
                        )
                        current = (
                            current_values.get(field) if current_values else None
                        )

                        if current is None:
                            # The state word is the only one these controls
                            # answer, so nothing else can settle the direction.
                            if verify:
                                # A verified write promises a state, and a pulse
                                # of unknown direction cannot deliver one: it
                                # moves the station to the state it is not in.
                                self.logger.warning(
                                    "Unable to read the %s state, so the pulse to "
                                    "%d was not sent",
                                    field,
                                    pulse.write_address,
                                )
                                return WriteVerificationResult(False, False)

                            # A plain write only promises to send the command, so
                            # it keeps the pulse: refusing would take the control
                            # out on one failed read of a register that is polled
                            # anyway.
                            self.logger.warning(
                                "Unable to read the %s state before pulsing %d: "
                                "sending it anyway",
                                field,
                                pulse.write_address,
                            )
                        elif current == value:
                            self.logger.debug(
                                "%s already reports %r: skipping the pulse to %d",
                                field,
                                value,
                                pulse.write_address,
                            )
                            return (
                                WriteVerificationResult(
                                    write_succeeded=True,
                                    readback_succeeded=True,
                                    values={field: current},
                                    verified=True,
                                )
                                if verify
                                else True
                            )

                    command_bytes = bytes(command)
                    if self.config.use_encryption:
                        command_bytes = self.encryption.aes_encrypt(
                            command_bytes,
                            self.encryption.secure_aes_key,
                            None,
                        )

                    self.logger.debug("Writing command: %s", command)

                    if self._owns_notifier:
                        self._write_command = command
                        self._write_future = (
                            asyncio.get_running_loop().create_future()
                        )

                    await self.client.write_gatt_char(WRITE_UUID, command_bytes)
                    write_succeeded = True

                    if self._write_future is not None:
                        try:
                            response = await asyncio.wait_for(
                                self._write_future,
                                timeout=WRITE_ACK_TIMEOUT_SECONDS,
                            )
                            self.logger.debug(
                                "Write response received: %s", response.hex()
                            )
                            if not command.is_valid_response(response):
                                # A MODBUS exception: the station refused it.
                                self.logger.warning(
                                    "Write of %s refused: %s", command, response.hex()
                                )
                                write_succeeded = False
                        except asyncio.TimeoutError:
                            self.logger.warning("Write response timeout")
                            write_succeeded = False
                            # A late answer would be taken for the next write's:
                            # a refusal names no register. Drop the link.
                            await self._mark_disconnected()

                    if not verify:
                        return write_succeeded

                    if not write_succeeded:
                        return WriteVerificationResult(False, False)

                    if one_way is not None:
                        # The action is the station going away, so there is no
                        # state left to read back: the read-backs would find the
                        # link down or answer from before the write. The station
                        # accepting the command is the most this can confirm.
                        self.logger.debug(
                            "Write of %s=%r was accepted; the switch reports "
                            "off and there is no state left to read back",
                            field,
                            value,
                        )
                        return WriteVerificationResult(
                            write_succeeded=True,
                            readback_succeeded=True,
                            values={field: False},
                            verified=True,
                        )

                    # A station needs a moment to reflect a control write in its
                    # own register, and how long that takes varies, so the
                    # window is spent on repeated read-backs rather than one
                    # fixed pause.
                    window = _select_verification_delay(field_obj)
                    self.logger.debug(
                        "Write verification: device_class=%s field=%s "
                        "is_shared_control=%s window=%.1fs",
                        type(self.bluetti_device).__name__,
                        field,
                        is_shared_control,
                        window,
                    )

                    async def read_back() -> dict | None:
                        """One read-back of the register(s) holding the field.

                        None when the attempt produced no usable answer. A shared
                        control needs no special case: the field's address and
                        size name the register that was written, and its parse()
                        decodes every half of the word.
                        """
                        return await self.reader.read_locked(
                            [
                                ReadableRegisters(
                                    field_obj.address, field_obj.size
                                )
                            ],
                        )

                    expected = _expected_readback(field_obj, value)
                    loop = asyncio.get_running_loop()
                    deadline = loop.time() + window
                    step = min(VERIFICATION_FIRST_READ_SECONDS, window)
                    values: dict[str, Any] | None = None
                    attempts = 0
                    verified = False

                    while True:
                        attempts += 1
                        await asyncio.sleep(step)
                        attempt_values = await read_back()

                        if attempt_values and field in attempt_values:
                            values = attempt_values
                            if values.get(field) == expected:
                                verified = True
                                break
                        elif attempts == 1:
                            self.logger.warning(
                                "Write sent, but %s could not be read back",
                                f"register {shared_control.address}"
                                if is_shared_control
                                else f"field {field}",
                            )

                        remaining = deadline - loop.time()
                        if remaining <= 0:
                            break
                        step = min(VERIFICATION_REREAD_SECONDS, remaining)

                    actual_value = values.get(field) if values else None

                    self.logger.debug(
                        "Write verification result for %s: requested %r, "
                        "device reports %r after %d read-back(s)",
                        field,
                        value,
                        actual_value,
                        attempts,
                    )

                    if not verified:
                        # The device accepted the write; the read-backs across
                        # the window still disagreed. The station's own copy of
                        # the register lags the control it has already applied,
                        # so the next poll usually shows the change.
                        self.logger.warning(
                            "Write of %s=%r was accepted, but %d read-back%s "
                            "across %.1fs still reported %r; the change may "
                            "only show up on the next poll",
                            field,
                            value,
                            attempts,
                            "" if attempts == 1 else "s",
                            window,
                            actual_value,
                        )

                    return WriteVerificationResult(
                        write_succeeded=True,
                        readback_succeeded=values is not None,
                        values=values,
                        verified=verified,
                    )

            except TimeoutError:
                self.logger.warning("Timeout during write or verification")
                return (
                    WriteVerificationResult(write_succeeded, False)
                    if verify
                    else False
                )
            except BleakError as err:
                self.logger.warning(
                    "BLE write failed: %s; the link will be rebuilt on the"
                    " next write",
                    describe_bleak_error(err),
                )
                # Drop per-connection state so the next write() reconnects,
                # re-subscribes and re-runs the key exchange.
                await self._mark_disconnected()
                return (
                    WriteVerificationResult(write_succeeded, False)
                    if verify
                    else False
                )
            except Exception as err:
                # Not only a BleakError leaves a link untrustworthy: an error
                # part way through a write means a frame went out whose fate is
                # unknown, and a station that answered with something unparseable
                # usually answers the next write the same way. Rebuild as above.
                self.logger.warning("Error during write or verification: %s", err)
                await self._mark_disconnected()
                return (
                    WriteVerificationResult(write_succeeded, False)
                    if verify
                    else False
                )
            finally:
                self._write_future = None
                self._write_command = None

    def _calculate_expected_encrypted_length(
        self, buffer: bytearray
    ) -> int | None:
        if len(buffer) < 2:
            return None

        data_len = (buffer[0] << 8) + buffer[1]
        _, iv = self.encryption.getKeyIv()
        header_size = 2 if iv is not None else 6
        padded_len = (
            (data_len + AES_BLOCK_SIZE - 1) // AES_BLOCK_SIZE
        ) * AES_BLOCK_SIZE
        return header_size + padded_len

    def _kex_context(self, kind: str) -> str:
        """Name the link a key exchange frame arrived on, for the checksum log."""
        address = getattr(self.client, "address", "unknown")
        return f"{type(self.bluetti_device).__name__} {address} {kind}"

    async def _notification_handler(self, _: int, data: bytearray):
        """Handle notifications on a connection this writer owns itself.

        Only a standalone writer subscribes this; an attached writer does not
        (see attach()). It carries no connection lifecycle, but it must survive
        a bad frame: bleak runs the callback as a detached task, so anything
        raised here is lost and the writer waits for a handshake that can no
        longer arrive.
        """
        message = Message(data)

        if message.is_pre_key_exchange:
            message.verify_checksum(self._kex_context("plaintext"))

            try:
                message_type = message.type
            except (ValueError, IndexError):
                # Unknown type byte, or a frame too short to carry one.
                self.logger.warning("Unknown key exchange message type")
                return

            if message_type == MessageType.CHALLENGE:
                response = self.encryption.msg_challenge(message)
                if response is None:
                    # No reply means no session to wait for; fail now rather
                    # than sit out the caller's timeout.
                    self._fail_handshake()
                    return
                await self._write_handshake(response, "challenge response")
            return

        if self.encryption.unsecure_aes_key is None:
            self.logger.error("Received encrypted message before key initialization")
            return

        self.encrypted_buffer.extend(data)
        expected_len = self._calculate_expected_encrypted_length(
            self.encrypted_buffer
        )
        if expected_len is None or len(self.encrypted_buffer) < expected_len:
            return

        complete_message = bytes(self.encrypted_buffer[:expected_len])
        self.encrypted_buffer = self.encrypted_buffer[expected_len:]
        key, iv = self.encryption.getKeyIv()

        try:
            decrypted = Message(self.encryption.aes_decrypt(complete_message, key, iv))
        except ValueError as err:
            # ValueError covers the block-alignment check and a key or IV of
            # the wrong size. The frame was already taken out of the buffer,
            # so the clear() is belt-and-braces rather than the recovery.
            self.logger.error("Decryption failed: %s", err)
            self.encrypted_buffer.clear()
            return

        if not decrypted.is_pre_key_exchange:
            # This is a regular response (e.g., write acknowledgment)
            pending = self._write_command
            answer = bytes(decrypted.buffer)
            if (
                self._write_future
                and not self._write_future.done()
                and pending is not None
                and (pending.is_valid_response(answer) or pending.is_valid_exception(answer))
            ):
                self._write_future.set_result(answer)
            else:
                # A late answer or other stray frame must not pass for the ack.
                self.logger.debug("Ignoring frame that does not answer the write: %s", answer.hex())
            return

        decrypted.verify_checksum(self._kex_context("decrypted"))
        try:
            decrypted_type = decrypted.type
        except (ValueError, IndexError):
            self.logger.warning("Unknown key exchange message type")
            return

        if decrypted_type == MessageType.CHALLENGE:
            # A station can restart the exchange inside the encrypted channel.
            # Answering is not a courtesy: the reply refreshes the unsecure IV
            # that the peer pubkey signature is verified against, so ignoring
            # the challenge makes the pubkey that follows look badly signed.
            challenge_response = self.encryption.msg_challenge(decrypted)
            if challenge_response is not None:
                await self._write_handshake(
                    self.encryption.aes_encrypt(challenge_response, key, None),
                    "challenge response",
                )
            return

        if decrypted_type == MessageType.CHALLENGE_ACCEPTED:
            self.logger.debug("Challenge accepted (encrypted)")
            return

        if decrypted_type == MessageType.PEER_PUBKEY:
            try:
                response = self.encryption.msg_peer_pubkey(decrypted)
            except (InvalidSignature, ValueError) as err:
                # Usually the stale IV the branch above exists to prevent. A
                # ValueError means the frame was too short or too long to hold a
                # signed pubkey at all (128 bytes), or the pubkey inside it will
                # not parse. Either way the session cannot be salvaged, and only
                # a new connection makes the peer challenge again; tearing the
                # link down is not this writer's job.
                self.logger.warning(
                    "Peer pubkey rejected (%s)", str(err) or "bad signature"
                )
                self.encryption.reset()
                self.encrypted_buffer.clear()
                self.encryption_ready.clear()
                self._fail_handshake()
                return
            await self._write_handshake(response, "peer pubkey reply")
            return

        if decrypted_type == MessageType.PUBKEY_ACCEPTED:
            try:
                self.encryption.msg_key_accepted(decrypted)
            except (ValueError, AttributeError) as err:
                # A refused acceptance, or one that arrives with no local
                # keypair left to finish, leaves no session to mark ready.
                self.logger.warning("Key exchange rejected: %s", err)
                self._fail_handshake()
                return
            # A finished exchange supersedes any earlier failure on this link.
            self.handshake_failed = False
            self._handshake_failed_event.clear()
            self.encryption_ready.set()
