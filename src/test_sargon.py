import unittest

import sargon
from test_vice_connect import ADDR_JIFFY_CLOCK, JIFFY_CLOCK_LEN, LIVE_READS, vice_listening


@unittest.skipUnless(vice_listening(), "needs xvic with -binarymonitor")
class TestLiveSargon(unittest.TestCase):

    def test_reads_do_not_stop_emulator(self):
        readings = [int.from_bytes(sargon.read_mem(ADDR_JIFFY_CLOCK, ADDR_JIFFY_CLOCK + JIFFY_CLOCK_LEN - 1), "big")
                    for _ in range(LIVE_READS)]
        self.assertEqual(sorted(readings), readings)
        self.assertGreater(readings[-1], readings[0])

    def test_read1_returns_int(self):
        self.assertIsInstance(sargon.read1(sargon.ADDR_MOVE_NUM), int)


if __name__ == "__main__":
    unittest.main()
