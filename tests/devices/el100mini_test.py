import unittest

from bluetti_bt_lib.devices.el100mini import EL100mini
from bluetti_bt_lib.fields import OneWaySwitchField


class TestEL100mini(unittest.TestCase):
    def setUp(self):
        self.device = EL100mini()

    def _field(self, name):
        return next(f for f in self.device.fields if f.name == name)

    def test_builds_from_advertisement_name(self):
        from bluetti_bt_lib.utils.device_builder import build_device

        self.assertIsInstance(build_device("EL100mini12345678"), EL100mini)

    def test_power_off_is_a_one_way_switch_on_2013(self):
        # Like the Elite 100 V2, this model has no standby, so 2013 only shuts
        # it down: there is no state to read back and no word that turns it back
        # on. The control is shared with the Elite 100 V2, whose 1 was confirmed
        # on hardware, so it was not swept here.
        off = self._field("ctrl_power_off")
        self.assertIsInstance(off, OneWaySwitchField)
        self.assertEqual(off.address, 2013)
        self.assertTrue(off.is_writeable())
        self.assertIs(off.parse(b"\x00\x00"), False)

        command = self.device.build_write_command("ctrl_power_off", True)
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
        # 2013 already sits inside the 2005-2014 block the profile asks for, so
        # the switch adds no round trip to the poll cycle.
        blocks = [
            (b.starting_address, b.quantity) for b in self.device.polling_registers
        ]
        self.assertIn((2005, 10), blocks)
        self.assertEqual(7, len(blocks))

    def test_it_has_no_standby_switch(self):
        # The pulse switch belongs to the models with standby. Offering one here
        # would be a switch that does nothing at all.
        self.assertNotIn("ctrl_sleep_mode", [f.name for f in self.device.fields])


if __name__ == "__main__":
    unittest.main()
