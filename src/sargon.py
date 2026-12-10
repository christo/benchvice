#!/usr/bin/env python

import os
import re
import sys
import time
import socket
import subprocess
from enum import Enum
import itertools
import vice_connect
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SARGON_PRG = Path(f"{SCRIPT_DIR}/../vic20-sargon-ii-chess/PRG/SargonII-2000.prg").resolve()
XVIC_CUSTOM = Path(f"{SCRIPT_DIR}/../../../other/github.com/drfiemost/vice-emu/install/bin/xvic").resolve()
XVIC_SF = Path(f"{SCRIPT_DIR}/../../../other/vice-emu-sourceforge-svn/vice-emu-code/vice/install/bin/xvic").resolve()
XVIC_PATH = "xvic"
XVIC = XVIC_SF

# text monitor
MON_PORT = 6510
MON_HOST = "127.0.0.1"

# binary monitor
BIN_MON_PORT = 6502
# memory get response body starts with the segment length
MEM_GET_LENGTH_BYTES = 2

# Unprintable character codes for keyboard buffer using c-style hex escapes per vice manual
CHR_F1 = '\\x85'
CHR_RETURN = '\\x0d'
CHR_CURSOR_RIGHT = '\\x1d'
CHR_CURSOR_DOWN = '\\x11'

# this is specific to the sargon prg which uses 8k memory
SCREEN_START = 0x1e00
SCREEN_WIDTH = 22
PIECE_WIDTH_CHARS = 2
PIECE_HEIGHT_CHARS = 2

FILES = "abcdefgh"
RANKS = 8

ADDR_HUMAN_COLOUR = 0x15
ADDR_TURN_COLOUR = 0x16
ADDR_MOVE_NUM = 0x18

# polled fast: a quick reply could otherwise flip the turn back unseen
TURN_TAKEN_POLL_SECONDS = 0.25
TURN_TAKEN_TIMEOUT_SECONDS = 10
COMPUTER_POLL_SECONDS = 25
COMPUTER_TIMEOUT_SECONDS = 250

request_ids = itertools.count(1)


class Piece(Enum):
    ROOK = 0
    KNIGHT = 1
    BISHOP = 2
    QUEEN = 3
    KING = 4
    PAWN = 5


class Graphic(Enum):
    SOLID = 0
    OUTLINE = 1


class Colour(Enum):
    BLACK = 0
    WHITE = 1


class Square():

    def __init__(self, piece, graphic, colour):
        super().__init__()
        self.piece = piece
        self.graphic = graphic
        self.colour = colour

    def __repr__(self) -> str:
        if (self.piece is None):
            return f"empty {self.colour.name}"
        else:
            return f"{self.colour.name} {self.piece.name} {self.graphic.name}"


# reading the board state

# the board is always oriented the same way
# with white at the bottom, so the top left
# square (a8) is white, and the black rook
# there uses the solid graphic.

# petscii/ascii mapping in order:
# top-left, top-right, bottom-left, bottom-right
# top left char is unique therefore sufficient to
# read board position
PIECES = {
    'efgh': (Piece.ROOK, Graphic.SOLID),
    '_!"#': (Piece.ROOK, Graphic.OUTLINE),
    'ijkl': (Piece.KNIGHT, Graphic.SOLID),
    "$%&'": (Piece.KNIGHT, Graphic.OUTLINE),
    'mnop': (Piece.BISHOP, Graphic.SOLID),
    '()*+': (Piece.BISHOP, Graphic.OUTLINE),
    'qrst': (Piece.QUEEN, Graphic.SOLID),
    ',-./': (Piece.QUEEN, Graphic.OUTLINE),
    'uvst': (Piece.KING, Graphic.SOLID),
    '01./': (Piece.KING, Graphic.OUTLINE),
    '[\\]^': (Piece.PAWN, Graphic.OUTLINE),
    'abcd': (Piece.PAWN, Graphic.SOLID),
    '@@@@': None
}

# screen code for the custom character at the
# top left of the chess piece 2x2 char graphic
# which is sufficient to identify the piece at
# a board location because the top left char is
# unique while some other parts are shared
# e.g. Q,K bottoms
# high bit is 1 for white, 0 for black
# (reverse video version); for an empty square
# it is the square colour
TOP_LEFT_SCREEN_CODE = {
    0x05: Square(Piece.ROOK, Graphic.SOLID, Colour.BLACK),
    0x24: Square(Piece.KNIGHT, Graphic.OUTLINE, Colour.BLACK),
    0x0d: Square(Piece.BISHOP, Graphic.SOLID, Colour.BLACK),
    0x2c: Square(Piece.QUEEN, Graphic.OUTLINE, Colour.BLACK),
    0x15: Square(Piece.KING, Graphic.SOLID, Colour.BLACK),
    0x28: Square(Piece.BISHOP, Graphic.OUTLINE, Colour.BLACK),
    0x09: Square(Piece.KNIGHT, Graphic.SOLID, Colour.BLACK),
    0x1f: Square(Piece.ROOK, Graphic.OUTLINE, Colour.BLACK),
    0x1b: Square(Piece.PAWN, Graphic.OUTLINE, Colour.BLACK),
    0x01: Square(Piece.PAWN, Graphic.SOLID, Colour.BLACK),
    0x80: Square(None, None, Colour.WHITE),
    0x00: Square(None, None, Colour.BLACK),
    0x9b: Square(Piece.PAWN, Graphic.OUTLINE, Colour.WHITE),
    0x81: Square(Piece.PAWN, Graphic.SOLID, Colour.WHITE),
    0x85: Square(Piece.ROOK, Graphic.SOLID, Colour.WHITE),
    0xa4: Square(Piece.KNIGHT, Graphic.OUTLINE, Colour.WHITE),
    0x8d: Square(Piece.BISHOP, Graphic.SOLID, Colour.WHITE),
    0xac: Square(Piece.QUEEN, Graphic.OUTLINE, Colour.WHITE),
    0x95: Square(Piece.KING, Graphic.SOLID, Colour.WHITE),
    0xa8: Square(Piece.BISHOP, Graphic.OUTLINE, Colour.WHITE),
    0x89: Square(Piece.KNIGHT, Graphic.SOLID, Colour.WHITE),
    0x9f: Square(Piece.ROOK, Graphic.OUTLINE, Colour.WHITE)
}


def position_to_coord(position):
    """converts an algebraic position like a8 to top-left origin numeric grid tuple (0,0)"""
    return FILES.find(position.lower()[0]), RANKS - int(position[1])


def ml_sc_pos(position):
    """returns the memory location of the top left of the screen grid for the position"""
    coord = position_to_coord(position)
    return sc_coord(coord)


def sc_coord(coord):
    """memory location of tl screen ch for for given board coord"""
    offset_file = coord[0] * PIECE_WIDTH_CHARS
    offset_rank = coord[1] * PIECE_HEIGHT_CHARS
    return offset_rank * SCREEN_WIDTH + offset_file + SCREEN_START


def piece_at(position):
    """reads the Square at an algebraic position like a8 from screen memory"""
    return TOP_LEFT_SCREEN_CODE[read1(ml_sc_pos(position))]


def coord_square_colour(coord):
    return Colour.WHITE if (coord[0] + coord[1]) % 2 == 0 else Colour.BLACK


def vmon_text(command):
    """
    Uses a synchronous socket to connect to the text monitor, sendthe given command string returning the response
    :param command: string as if entered in the text monitor
    :return: the full formatted text response for the command
    """
    print(f"calling vice monitor text socket with: {command}")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((MON_HOST, MON_PORT))
        s.sendall(command.encode('utf-8'))
        # half-close makes VICE send the full response then close, see vice_connect.close_gracefully
        s.shutdown(socket.SHUT_WR)
        data = b''
        while chunk := s.recv(vice_connect.RECV_DRAIN_SIZE):
            data += chunk
        return data.decode('utf-8', errors='replace')


def read_mem(start, finish):
    """Reads memory from start to finish inclusive via the binary monitor, returning bytes"""
    _, body = vice_connect.get_vice_memory_contents_binary(MON_HOST, BIN_MON_PORT, start, finish, next(request_ids))
    return body[MEM_GET_LENGTH_BYTES:]


def save_mem(filename):
    return vmon_text(f"s {filename} 0000 ffff\n")


def send_keys(keys):
    """
    Sets the keybuffer of the guest machine to the given string.
    Use c-style hex escapes for non-glyph keys
    """
    return vmon_text(f"keybuf {keys}\n")


def coord_to_pos(coord):
    return f"{FILES[coord[0]]}{RANKS - coord[1]}"


def board_screen_codes():
    """reads the board in one monitor call, returning {coord: top left screen code} in rank order"""
    coords = [(f, r) for r in range(RANKS) for f in range(len(FILES))]
    screen = read_mem(SCREEN_START, sc_coord(coords[-1]))
    return {coord: screen[sc_coord(coord) - SCREEN_START] for coord in coords}


def dump_board():
    for coord, value in board_screen_codes().items():
        piece = TOP_LEFT_SCREEN_CODE[value]
        sq = coord_square_colour(coord)
        print(f"{coord_to_pos(coord)} {piece} on {sq.name}")
        if coord[0] == len(FILES) - 1:
            print()


def dump_board_mem():
    for coord, value in board_screen_codes().items():
        addr = sc_coord(coord)
        print(f"{coord} {coord_to_pos(coord)} @ {addr} {hex(addr)}) = {hex(value)} ", end="")
        piece = TOP_LEFT_SCREEN_CODE[value]
        print(piece)


def xvic_running():
    """
    Returns true iff xvic is running.
    """
    if subprocess.run(['which', 'pgrep'], capture_output=True, text=True).returncode == 0:
        result = subprocess.run(['pgrep', 'xvic'], capture_output=True, text=True)
        return result.returncode == 0
    else:
        raise ValueError("missing pgrep, can't tell if xvic is running")


def quit_vice():
    print(vmon_text("quit\n"))


def sleep(t):
    print(f"sleeping {t}s")
    time.sleep(t)


def make_move(move):
    if re.fullmatch("^[a-hA-H][1-8]-[a-hA-H][1-8]$", move) is None:
        raise ValueError(f"move {move} not in src-dest form.")

    print(f"entering move {move}")
    send_keys(f"{move.lower()}{CHR_RETURN}")


def start_game(colour, level):
    if level != int(level) or level < 0 or level > 6:
        raise ValueError(f"level {level} must an integer from 0-6.")
    print(f"starting game as {colour.name} on level {level}")
    send_keys(CHR_F1)
    send_keys(f"g{"w" if colour == Colour.WHITE else "b"}{level}")
    sleep(1)


def shift_screen(right, down):
    print("centering screen")
    send_keys(CHR_CURSOR_RIGHT * right + CHR_CURSOR_DOWN * down)


def start_sargon_vice():
    """
    Starts xvic with sargon if it's not running already. Spews if it's already running.
    :return:
    """
    if xvic_running():
        raise ValueError("xvic already running")

    config_file = Path(f"{SCRIPT_DIR}/../vice.config").resolve()
    if not config_file.exists():
        raise ValueError(f"config file {config_file} does not exist")
    print(f"config file: {config_file}")
    subprocess.Popen([
        XVIC, "-remotemonitor",
        "-remotemonitoraddress", f"ip4://{MON_HOST}:{MON_PORT}",
        "-binarymonitor",
        "-memory", "8k",
        "-autostartprgmode", "1",
        "-config", config_file,
        SARGON_PRG
    ], stdout=open('vice.out.log', 'w'), stderr=open('vice.err.log', 'w'))
    print(f"waiting for {SARGON_PRG} to load")
    sleep(6)  # seems to take about 4-5s on my machine with autowarp on


def read1(addr):
    """ Reads and returns a single byte value from addr """
    return read_mem(addr, addr)[0]


def is_computer_move():
    """
    If the game has not started, the behaviour is undefined.
    :return: true if the computer is thinking
    """
    # human colour is 0x15, colour of whose turn is next is 0x16 so grab both at once:
    data = read_mem(ADDR_HUMAN_COLOUR, ADDR_TURN_COLOUR)
    # if they are the same, the hunan's move is *next* so computer's move is now!
    return data[0] == data[1]


def warp(is_warp):
    mode = "on" if is_warp else "off"
    vmon_text(f"warp {mode}\n")


def await_turn(computer, poll_seconds, timeout_seconds):
    """polls until it is the computer's turn iff computer, raising TimeoutError after timeout_seconds"""
    deadline = time.monotonic() + timeout_seconds
    while is_computer_move() != computer:
        if time.monotonic() >= deadline:
            raise TimeoutError(f"{'computer' if computer else 'human'} turn not reached in {timeout_seconds}s")
        print(".", end="", flush=True)
        time.sleep(poll_seconds)


def await_computer():
    """call right after make_move: waits for the turn to flip to the computer, then back to the human"""
    print("waiting for computer to take its turn")
    await_turn(True, TURN_TAKEN_POLL_SECONDS, TURN_TAKEN_TIMEOUT_SECONDS)
    print("\nwaiting for computer to move")
    # TODO the following blocks while xvic hangs
    await_turn(False, COMPUTER_POLL_SECONDS, COMPUTER_TIMEOUT_SECONDS)
    print("\nhuman move now")


def get_move_number():
    return read1(ADDR_MOVE_NUM)


def main():
    # if not xvic_running():
    #     start_sargon_vice()
    print(vmon_text("sfx off\n"))
    shift_screen(7, 8)
    sleep(8)
    start_game(Colour.WHITE, 2)
    sleep(2)

    # dump_board()
    make_move("d2-d4")

    await_computer()
    make_move("c1-f4")

    await_computer()

    make_move("e2-e3")
    await_computer()

    # quit_vice()


if __name__ == "__main__":
    main()
