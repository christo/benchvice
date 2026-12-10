import os
import time
import unittest
from unittest import mock

import sargon
from test_vice_connect import ADDR_JIFFY_CLOCK, JIFFY_CLOCK_LEN, LIVE_READS, vice_listening

# text monitor `m` command output
MON_BYTES_PER_ROW = 16
WARP_SAMPLE_SECONDS = 0.5
WARP_MIN_SPEEDUP = 2
ENV_FRESH_GAME = "SARGON_FRESH_GAME"


class TestCoords(unittest.TestCase):

    def test_coord_to_pos_top_left_origin(self):
        self.assertEqual(["a8", "h8", "a1", "h1"], [sargon.coord_to_pos(c) for c in [(0, 0), (7, 0), (0, 7), (7, 7)]])

    def test_round_trip(self):
        for f in range(len(sargon.FILES)):
            for r in range(sargon.RANKS):
                self.assertEqual((f, r), sargon.position_to_coord(sargon.coord_to_pos((f, r))))


@mock.patch("time.sleep")
class TestAwaitComputer(unittest.TestCase):

    def test_waits_for_flip_to_computer_then_back(self, _):
        turns = [False, False, True, True, False]
        with mock.patch("sargon.is_computer_move", side_effect=turns) as is_computer:
            sargon.await_computer()
        self.assertEqual(len(turns), is_computer.call_count)

    def test_times_out_if_computer_never_takes_turn(self, _):
        with mock.patch("sargon.is_computer_move", return_value=False), \
                mock.patch("time.monotonic", side_effect=[0, sargon.TURN_TAKEN_TIMEOUT_SECONDS]):
            self.assertRaises(TimeoutError, sargon.await_computer)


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


@unittest.skipUnless(vice_listening() and os.environ.get(ENV_FRESH_GAME), f"needs a new Sargon game and {ENV_FRESH_GAME}=1")
class TestLiveInitialPosition(unittest.TestCase):

    def test_back_ranks(self):
        P, C = sargon.Piece, sargon.Colour
        expected = {
            "a8": (P.ROOK, C.BLACK), "e8": (P.KING, C.BLACK), "d8": (P.QUEEN, C.BLACK),
            "a1": (P.ROOK, C.WHITE), "e1": (P.KING, C.WHITE), "e2": (P.PAWN, C.WHITE),
        }
        self.assertEqual(expected, {p: (sargon.piece_at(p).piece, sargon.piece_at(p).colour) for p in expected})

    def test_board_screen_codes_matches_piece_at(self):
        codes = sargon.board_screen_codes()
        self.assertEqual(len(sargon.FILES) * sargon.RANKS, len(codes))
        for coord, value in codes.items():
            self.assertEqual(sargon.piece_at(sargon.coord_to_pos(coord)), sargon.TOP_LEFT_SCREEN_CODE[value])

    def test_empty_square_colours(self):
        for p in ["d4", "e4", "a3", "h6"]:
            self.assertEqual(sargon.coord_square_colour(sargon.position_to_coord(p)), sargon.piece_at(p).colour, p)


if __name__ == "__main__":
    unittest.main()
