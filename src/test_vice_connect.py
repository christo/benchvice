import socket
import struct
import threading
import unittest

import vice_connect as vc


class TestRequests(unittest.TestCase):

    def test_memory_get_is_little_endian(self):
        req = vc.cmd_memory_get(0x01020304, 0x1e00, 0x1fff)
        self.assertEqual(bytes([vc.API_START, vc.API_VERSION, 8, 0, 0, 0, 4, 3, 2, 1, vc.CMD_MEMORY_GET]), req[:11])
        self.assertEqual(bytes([vc.MEM_SIDE_FX_NONE, 0x00, 0x1e, 0xff, 0x1f, vc.MEM_SPACE_MAIN, 0, 0]), req[11:])

    def test_exit_is_little_endian(self):
        self.assertEqual(bytes([vc.API_START, vc.API_VERSION, 0, 0, 0, 0, 7, 0, 0, 0, vc.CMD_EXIT]), vc.cmd_exit(7))


def response_header(response_type, error_code=vc.ERR_NONE, body_len=0, req_id=1):
    return struct.pack("<BBIBBI", vc.API_START, vc.API_VERSION, body_len, response_type, error_code, req_id)


class TestParseResponseHeader(unittest.TestCase):

    def test_parses_memory_get_response(self):
        h = vc.parse_res_header(response_header(vc.RES_MEMORY_GET, body_len=5, req_id=9))
        self.assertEqual((vc.RES_MEMORY_GET, 5, 9), (h.response_type, h.body_len, h.req_id))

    def test_tolerates_unknown_response_type(self):
        self.assertEqual(0x7f, vc.parse_res_header(response_header(0x7f)).response_type)

    def test_unknown_error_code_raises_value_error(self):
        with self.assertRaises(ValueError):
            vc.parse_res_header(response_header(vc.RES_MEMORY_GET, error_code=0x99))


class TestSocketReadExactly(unittest.TestCase):

    def test_reads_across_chunks(self):
        a, b = socket.socketpair()
        with a, b:
            a.sendall(b"ab")
            a.sendall(b"cd")
            self.assertEqual(b"abcd", vc.socket_read_exactly(b, 4))

    def test_closed_socket_raises_instead_of_spinning(self):
        a, b = socket.socketpair()
        with b:
            a.sendall(b"ab")
            a.close()
            b.settimeout(1)
            with self.assertRaises(ConnectionError):
                vc.socket_read_exactly(b, 4)


class TestAsyncSocketPair(unittest.TestCase):

    def test_reads_header_and_body(self):
        body = b"\x01\x00\x2a"
        srv = socket.create_server(("127.0.0.1", 0))

        def serve():
            conn, _ = srv.accept()
            with conn:
                conn.recv(64)
                conn.sendall(response_header(vc.RES_MEMORY_GET, body_len=len(body)) + body)

        t = threading.Thread(target=serve)
        t.start()
        with srv:
            header, got = vc.AsyncSocketPair(*srv.getsockname()).command(1, vc.cmd_memory_get(1, 0, 0))
        t.join()
        self.assertEqual((vc.RES_MEMORY_GET, body), (header.response_type, got))


if __name__ == "__main__":
    unittest.main()
