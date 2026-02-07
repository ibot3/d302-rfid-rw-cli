"""D302 EM card encoder (125kHz) serial protocol client.

Based on `d302_protocol.txt`.

Serial settings:
- 4800 8N1
- initial line states: DTR off, RTS off
- wait ~500ms after opening the port before sending commands

Frame format:
    0x02 | CMD1 CMD2 | LEN | PAYLOAD... | CHECKSUM | 0x03

Checksum is XOR of all bytes from 0x02 through the last payload byte, inclusive.
"""

from __future__ import annotations

from dataclasses import dataclass
import time

import serial


STX = 0x02
ETX = 0x03


def checksum_xor(data: bytes) -> int:
    c = 0
    for b in data:
        c ^= b
    return c & 0xFF


def build_frame(cmd1: int, cmd2: int, payload: bytes = b"") -> bytes:
    if not (0 <= cmd1 <= 0xFF and 0 <= cmd2 <= 0xFF):
        raise ValueError("cmd bytes must be 0..255")
    if len(payload) > 0xFF:
        raise ValueError("payload too long")

    body = bytes([STX, cmd1, cmd2, len(payload)]) + payload
    csum = checksum_xor(body)
    return body + bytes([csum, ETX])


@dataclass
class D302Response:
    cmd1: int
    cmd2: int
    payload: bytes


def parse_frame(frame: bytes) -> D302Response:
    if len(frame) < 6:
        raise ValueError("frame too short")
    if frame[0] != STX or frame[-1] != ETX:
        raise ValueError("bad STX/ETX")

    cmd1, cmd2 = frame[1], frame[2]
    ln = frame[3]
    payload = frame[4 : 4 + ln]
    csum = frame[4 + ln]

    if 4 + ln + 2 != len(frame):
        raise ValueError("length mismatch")

    if checksum_xor(frame[: 4 + ln]) != csum:
        raise ValueError("bad checksum")

    return D302Response(cmd1=cmd1, cmd2=cmd2, payload=payload)


class D302Error(RuntimeError):
    pass


class D302Timeout(D302Error):
    pass


class D302ProtocolError(D302Error):
    pass


class D302Client:
    def __init__(
        self,
        port: str = "/dev/ttyUSB0",
        baudrate: int = 4800,
        timeout: float = 1.0,
        debug: bool = False,
        open_delay: float = 0.5,
    ):
        self.ser = serial.Serial(
            port,
            baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=timeout,
        )
        self.debug = debug

        # D302 doc: DTR off, RTS off
        try:
            self.ser.dtr = False
            self.ser.rts = False
        except Exception:
            pass

        # D302 doc: wait after open
        if open_delay:
            time.sleep(open_delay)

        try:
            self.ser.reset_input_buffer()
            self.ser.reset_output_buffer()
        except Exception:
            pass

    def close(self) -> None:
        if self.ser and self.ser.is_open:
            self.ser.close()

    def __enter__(self) -> "D302Client":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _log(self, direction: str, data: bytes) -> None:
        if self.debug:
            print(f"{direction} {data.hex(' ')}")

    def _read_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.ser.read(n - len(buf))
            if not chunk:
                raise D302Timeout(f"timeout reading {n} bytes (got {len(buf)})")
            buf += chunk
        return buf

    def read_frame(self) -> bytes:
        # resync to STX
        start = self.ser.read(1)
        while start and start[0] != STX:
            if self.debug:
                print(f"<- (desync byte) {start.hex(' ')}")
            start = self.ser.read(1)
        if not start:
            raise D302Timeout("timeout waiting for STX")

        header = self._read_exact(3)  # cmd1 cmd2 len
        ln = header[2]
        tail = self._read_exact(ln + 2)  # payload + checksum + ETX
        frame = start + header + tail
        self._log("<-", frame)
        return frame

    def transact(self, cmd1: int, cmd2: int, payload: bytes = b"") -> D302Response:
        frame = build_frame(cmd1, cmd2, payload)
        self._log("->", frame)
        try:
            self.ser.reset_input_buffer()
        except Exception:
            pass
        self.ser.write(frame)
        raw = self.read_frame()
        try:
            return parse_frame(raw)
        except ValueError as e:
            raise D302ProtocolError(str(e)) from e

    # --- high-level commands ---

    def hello(self) -> bool:
        # 02 01 00 00 03 03
        resp = self.transact(0x01, 0x00, b"")
        return resp.cmd1 == 0x01 and resp.cmd2 == 0x00 and resp.payload == b""

    def read_card(self) -> bytes:
        # -> 02 01 a4 0b 00..00 ac 03  (11 bytes payload)
        payload = b"\x00" * 11
        resp = self.transact(0x01, 0xA4, payload)
        # <- 02 01 00 05 XX XX XX XX XX CC 03
        if resp.cmd1 != 0x01 or resp.cmd2 != 0x00:
            raise D302ProtocolError(f"unexpected response cmd {resp.cmd1:02x} {resp.cmd2:02x}")
        if len(resp.payload) != 5:
            raise D302ProtocolError("expected 5-byte card id payload")
        return resp.payload

    def write_card(self, card_id5: bytes, wp: int = 0x00) -> bool:
        if len(card_id5) != 5:
            raise ValueError("card_id must be exactly 5 bytes")
        if wp not in (0x00, 0xFF):
            raise ValueError("wp must be 0x00 (rw) or 0xFF (ro)")

        payload = b"\x00" * 5 + bytes([wp]) + card_id5
        resp = self.transact(0x01, 0xA5, payload)
        # ack
        return resp.cmd1 == 0x01 and resp.cmd2 == 0x00 and resp.payload == b""
