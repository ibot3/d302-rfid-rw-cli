import unittest

from d302 import build_frame, parse_frame, checksum_xor


class TestD302Protocol(unittest.TestCase):
    def test_hello_frame(self):
        fr = build_frame(0x01, 0x00, b"")
        self.assertEqual(fr, bytes.fromhex("02 01 00 00 03 03"))
        parsed = parse_frame(fr)
        self.assertEqual((parsed.cmd1, parsed.cmd2, parsed.payload), (0x01, 0x00, b""))

    def test_read_frame_checksum(self):
        # Example: -> 02 01 a4 0b 00..00 ac 03
        payload = b"\x00" * 11
        fr = build_frame(0x01, 0xA4, payload)
        # checksum should match XOR of 02 01 a4 0b and 11 zeros
        expected = checksum_xor(bytes.fromhex("02 01 a4 0b") + payload)
        self.assertEqual(fr[-2], expected)
        parse_frame(fr)  # does not raise


if __name__ == "__main__":
    unittest.main()
