import unittest

from bluetti_bt_lib.devices.el100v2 import EL100V2
from bluetti_bt_lib.enums import WorkingModeV2
from bluetti_bt_lib.fields import OneWaySwitchField, SelectField, SwitchField

# Selects the device is slow to reflect back after a write.
SLOW_SELECTS = (
    "ctrl_eco_time_mode_dc",
    "ctrl_eco_time_mode_ac",
    "ctrl_charging_mode",
    "ctrl_display_timeout",
)


class TestEL100V2(unittest.TestCase):
    def setUp(self):
        self.device = EL100V2()

    def _field(self, name):
        return next(f for f in self.device.fields if f.name == name)

    def test_ups_mode_uses_v2_working_mode_values(self):
        # The V2 portables hold the UPS mode at 2005, with different values
        # than the V1 UpsMode register (3001).
        ups = self._field("ctrl_ups_mode")
        self.assertIsInstance(ups, SelectField)
        self.assertEqual(ups.address, 2005)
        self.assertIs(ups.e, WorkingModeV2)
        self.assertIsNone(ups.verification_delay)

        self.assertEqual(
            self.device.build_write_command("ctrl_ups_mode", "STANDARD").value, 4
        )
        self.assertEqual(
            self.device.build_write_command("ctrl_ups_mode", "TIME_CONTROL").value, 5
        )

    def test_ups_mode_rejects_v1_only_values(self):
        # 3 is UpsMode.STANDARD on V1 but is not a valid value on 2005.
        self.assertIsNone(self._field("ctrl_ups_mode").parse(b"\x00\x03"))
        self.assertEqual(
            self._field("ctrl_ups_mode").parse(b"\x00\x04"), WorkingModeV2.STANDARD
        )

    def test_grid_charge_switch_is_at_2008(self):
        # Same function as the AC300's ctrl_grid_charge_on, different register.
        grid = self._field("ctrl_grid_charge_on")
        self.assertIsInstance(grid, SwitchField)
        self.assertEqual(grid.address, 2008)
        self.assertTrue(grid.is_writeable())

        command = self.device.build_write_command("ctrl_grid_charge_on", True)
        self.assertEqual((command.address, command.value), (2008, 1))

    def test_register_105_is_not_exposed(self):
        # 105 mirrors the charge time at 104, so it is not a separate sensor.
        self.assertFalse(any(f.address == 105 for f in self.device.fields))

    def test_ac_output_voltage_is_at_1431(self):
        # 1511 tracks the grid input on this family: on a live EL100 V2 it
        # equalled ac_input_voltage (1314) and moved with it when the grid
        # voltage changed. The real AC output is 1431.
        self.assertEqual(self._field("ac_output_voltage").address, 1431)
        self.assertFalse(any(f.address == 1511 for f in self.device.fields))

    def test_power_off_is_a_one_way_switch_on_2013(self):
        # 2013 is the register the Elite V2 sleep control pulses, and this model
        # has no standby, so the only thing the word does here is shut the
        # station down: there is no state to read back and no word that turns it
        # back on.
        off = self._field("ctrl_power_off")
        self.assertIsInstance(off, OneWaySwitchField)
        self.assertEqual(off.address, 2013)
        self.assertTrue(off.is_writeable())
        self.assertIs(off.parse(b"\x00\x00"), False)

        command = self.device.build_write_command("ctrl_power_off", True)
        # 1 is the word an owner confirmed on an Elite 100 V2; the 2 the Apex
        # 300 answers with is taken at 2013 on this model and does nothing.
        self.assertEqual((command.address, command.value), (2013, 1))

    def test_power_off_off_builds_no_command(self):
        # Turning it off asks for the state the switch is always in, and no word
        # on 2013 means "stay on". DeviceWriter answers the request without one.
        self.assertIsNone(self.device.build_write_command("ctrl_power_off", False))

    def test_power_off_rejects_a_direction_that_is_not_a_bool(self):
        for value in (1, 2, "on", None):
            with self.subTest(value=value):
                self.assertIsNone(
                    self.device.build_write_command("ctrl_power_off", value)
                )

    def test_power_off_costs_no_read_request(self):
        # 2013 already sits inside the 2005-2020 block the profile asks for, so
        # the switch adds no round trip to the poll cycle.
        blocks = [
            (b.starting_address, b.quantity) for b in self.device.polling_registers
        ]
        self.assertIn((2005, 16), blocks)
        self.assertEqual(7, len(blocks))

    def test_selects_take_the_default_verification_window(self):
        for name in SLOW_SELECTS:
            with self.subTest(field=name):
                self.assertIsNone(self._field(name).verification_delay)

    def test_soc_range_takes_the_default_verification_window(self):
        self.assertIsNone(self._field("soc_range_start").verification_delay)
        self.assertIsNone(self._field("soc_range_end").verification_delay)


if __name__ == "__main__":
    unittest.main()
