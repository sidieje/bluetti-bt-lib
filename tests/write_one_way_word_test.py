"""Tests for how bluetti-write drives a one-way switch.

A one-way switch has no value of its own: the word it sends is a property of
the field, so ``--on`` means "send the word" and the caller has nothing to
choose. The script lets ``-v`` override that word so a model whose word has not
been confirmed on hardware can be swept without a rebuild per candidate, and it
prints the word and register it settled on, because the station's only reply to
a power off is going away.
"""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from bluetti_bt_lib.devices.el100v2 import EL100V2
from bluetti_bt_lib.scripts import bluetti_write

MAC = "00:11:22:33:44:55"


def power_off_field(device):
    return next(f for f in device.fields if f.name == "ctrl_power_off")


class FakeClient:
    """Stand-in for BleakClient that records nothing but its own state."""

    def __init__(self, address):
        self.address = address
        self._connected = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    async def connect(self):
        self._connected = True

    async def disconnect(self):
        self._connected = False


class FakeWriter:
    """Stands in for DeviceWriter and records what it was asked to write."""

    def __init__(self, client, device, config, lock=None, reader=None):
        self.client = client
        self.device = device
        self.writes = []

    def attach(self, encryption):
        pass

    async def write(self, field, value):
        self.writes.append((field, value))
        return True

    async def disconnect(self):
        pass


class TestOneWayWord(unittest.IsolatedAsyncioTestCase):
    async def run_write(self, field, value, device=None):
        device = device if device is not None else EL100V2()
        writers = []

        def build_writer(client, built, config, lock=None, reader=None):
            writer = FakeWriter(client, built, config, lock, reader)
            writers.append(writer)
            return writer

        out = io.StringIO()
        with (
            patch.object(bluetti_write, "BleakClient", lambda a: FakeClient(a)),
            patch.object(bluetti_write, "build_device", lambda _: device),
            patch.object(bluetti_write, "DeviceWriter", build_writer),
            redirect_stdout(out),
        ):
            await bluetti_write.async_write(MAC, "EL100V2", True, field, value)

        return out.getvalue(), writers, device

    async def test_on_sends_the_word_the_field_carries(self):
        output, writers, _ = await self.run_write("ctrl_power_off", True)

        # The caller asked for "on" without naming a word, so the request that
        # reaches the writer is still a bool and the word came from the profile.
        self.assertEqual([("ctrl_power_off", True)], writers[0].writes)
        self.assertIn("Writing 1 to register 2013", output)

    async def test_value_overrides_the_word_for_a_sweep(self):
        output, writers, device = await self.run_write("ctrl_power_off", 4)

        self.assertIn("Writing 4 to register 2013", output)
        self.assertEqual([("ctrl_power_off", True)], writers[0].writes)
        self.assertEqual(4, power_off_field(device).action_value)

    async def test_override_does_not_outlive_the_run(self):
        # The device is built per run, so sweeping words here cannot leave a
        # different word behind for the next caller.
        _, _, device = await self.run_write("ctrl_power_off", 4)
        self.assertEqual(4, power_off_field(device).action_value)
        self.assertEqual(1, power_off_field(EL100V2()).action_value)

    async def test_off_asks_for_nothing_and_prints_no_word(self):
        output, writers, _ = await self.run_write("ctrl_power_off", False)

        self.assertEqual([("ctrl_power_off", False)], writers[0].writes)
        self.assertNotIn("Writing", output)

    async def test_a_word_wider_than_a_register_is_refused(self):
        output, writers, _ = await self.run_write("ctrl_power_off", 0x10000)

        self.assertIn("out of range", output)
        self.assertEqual([], writers)

    async def test_a_plain_switch_keeps_its_numeric_value(self):
        # The override is for one-way switches only; a NumberField still takes
        # the number the caller gave it.
        output, writers, _ = await self.run_write("ctrl_eco_min_power_dc", 12)

        self.assertEqual([("ctrl_eco_min_power_dc", 12)], writers[0].writes)
        self.assertNotIn("Writing", output)


if __name__ == "__main__":
    unittest.main()
