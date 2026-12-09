import time
import unittest

import sargon
from test_vice_connect import ADDR_JIFFY_CLOCK, JIFFY_CLOCK_LEN, LIVE_READS, vice_listening

# text monitor `m` command output
MON_BYTES_PER_ROW = 16
WARP_SAMPLE_SECONDS = 0.5
WARP_MIN_SPEEDUP = 2


@unittest.skipUnless(vice_listening(), "needs xvic with -binarymonitor")
class TestLiveSargon(unittest.TestCase):

    def test_reads_do_not_stop_emulator(self):
        readings = [int.from_bytes(sargon.read_mem(ADDR_JIFFY_CLOCK, ADDR_JIFFY_CLOCK + JIFFY_CLOCK_LEN - 1), "big")
                    for _ in range(LIVE_READS)]
        self.assertEqual(sorted(readings), readings)
        self.assertGreater(readings[-1], readings[0])

    def test_vmon_text_returns_whole_response(self):
        screen_rows = 32
        response = sargon.vmon_text(f"m {sargon.SCREEN_START:x} {sargon.SCREEN_START + screen_rows * MON_BYTES_PER_ROW - 1:x}\n")
        self.assertEqual(screen_rows, response.count(">C:"))

    def jiffies_per_interval(self):
        clock = lambda: int.from_bytes(sargon.read_mem(ADDR_JIFFY_CLOCK, ADDR_JIFFY_CLOCK + JIFFY_CLOCK_LEN - 1), "big")
        before = clock()
        time.sleep(WARP_SAMPLE_SECONDS)
        return clock() - before

    def test_warp_is_monitor_command(self):
        normal = self.jiffies_per_interval()
        sargon.warp(True)
        try:
            warped = self.jiffies_per_interval()
        finally:
            sargon.warp(False)
        self.assertGreater(warped, normal * WARP_MIN_SPEEDUP)

    def test_read1_returns_int(self):
        self.assertIsInstance(sargon.read1(sargon.ADDR_MOVE_NUM), int)


if __name__ == "__main__":
    unittest.main()
