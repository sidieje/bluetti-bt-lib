import struct
import unittest

from bluetti_bt_lib.fields import FieldName, OneWaySwitchField


class TestOneWaySwitchField(unittest.TestCase):
    def setUp(self):
        # Shaped like the Elite 100 V2's power off: the word to send is 2 to
        # 2013, which answers 0 while the station is up and says nothing about
        # a switch whose whole job is the moment of leaving.
        self.field = OneWaySwitchField(
            FieldName.CTRL_POWER_OFF, 2013, action_value=2
        )

    def test_it_reports_off_whatever_the_register_holds(self):
        # There is no state behind the switch: a station still answering has
        # not been switched off, and one that has is no longer answering. A
        # BoolField would answer None for every word that is not 0 or 1, and the
        # field would be dropped from the poll as unparseable.
        for word in (0x0000, 0x0001, 0x0002, 0x8008, 0xFFFF):
            with self.subTest(word=hex(word)):
                self.assertIs(self.field.parse(struct.pack("!H", word)), False)

    def test_the_write_goes_to_the_register_the_field_is_read_from(self):
        # Unlike a pulse control, which reads one word and pulses another.
        self.assertEqual((self.field.address, self.field.size), (2013, 1))
        self.assertEqual(self.field.write_address, 2013)

    def test_it_carries_the_word_to_send(self):
        self.assertEqual(self.field.action_value, 2)

    def test_is_writeable(self):
        self.assertTrue(self.field.is_writeable())

    def test_only_a_direction_can_be_asked_for(self):
        self.assertTrue(self.field.allowed_write_type(True))
        self.assertTrue(self.field.allowed_write_type(False))
        for value in (1, 2, "on", None):
            with self.subTest(value=value):
                self.assertFalse(self.field.allowed_write_type(value))

    def test_it_declares_no_verification_window(self):
        # Nothing is read back after the action, so there is no window to size.
        self.assertIsNone(self.field.verification_delay)


if __name__ == "__main__":
    unittest.main()
