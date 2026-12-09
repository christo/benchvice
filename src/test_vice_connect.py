import unittest

import vice_connect as vc


class TestRequests(unittest.TestCase):

    def test_memory_get_is_little_endian(self):
        req = vc.cmd_memory_get(0x01020304, 0x1e00, 0x1fff)
        self.assertEqual(bytes([vc.API_START, vc.API_VERSION, 8, 0, 0, 0, 4, 3, 2, 1, vc.CMD_MEMORY_GET]), req[:11])
        self.assertEqual(bytes([vc.MEM_SIDE_FX_NONE, 0x00, 0x1e, 0xff, 0x1f, vc.MEM_SPACE_MAIN, 0, 0]), req[11:])

    def test_exit_is_little_endian(self):
        self.assertEqual(bytes([vc.API_START, vc.API_VERSION, 0, 0, 0, 0, 7, 0, 0, 0, vc.CMD_EXIT]), vc.cmd_exit(7))


if __name__ == "__main__":
    unittest.main()
