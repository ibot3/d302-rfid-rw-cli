"""CLI for the D302 EM card encoder (125kHz).

Implements the protocol described in `d302_protocol.txt`.

Quick start:
  python3 d302_cli.py probe
  python3 d302_cli.py read
  python3 d302_cli.py write --hexid 0102030405
  python3 d302_cli.py interactive

Notes:
- Default baudrate is 4800 (per docs).
- Device may discard commands sent too early after opening the port, so we wait
  ~500ms by default (`--open-delay`).
- Initial line state: DTR OFF, RTS OFF.
"""

from __future__ import annotations

import argparse
import binascii
import shlex
import time
from typing import Optional

from d302 import D302Client


def _hex_to_bytes(s: str) -> bytes:
    s = s.strip().lower().replace("0x", "").replace(" ", "")
    if len(s) % 2:
        raise argparse.ArgumentTypeError("hex string must have an even number of characters")
    try:
        return binascii.unhexlify(s)
    except binascii.Error as e:
        raise argparse.ArgumentTypeError(str(e))


def _open_dev(args: argparse.Namespace) -> D302Client:
    return D302Client(
        port=args.port,
        baudrate=args.baudrate,
        timeout=args.timeout,
        debug=args.debug,
        open_delay=args.open_delay,
    )


def cmd_probe(args: argparse.Namespace) -> int:
    with _open_dev(args) as dev:
        ok = dev.hello()
        print("hello/ack ok" if ok else "hello/ack failed")
        return 0 if ok else 2


def cmd_read(args: argparse.Namespace) -> int:
    with _open_dev(args) as dev:
        cid = dev.read_card()
        print(f"card id (5 bytes): {cid.hex()}")
        return 0


def cmd_write(args: argparse.Namespace) -> int:
    cid = _hex_to_bytes(args.hexid)
    if len(cid) != 5:
        raise SystemExit("--hexid must be exactly 5 bytes (= 10 hex chars)")

    wp = 0xFF if args.read_only else 0x00

    with _open_dev(args) as dev:
        ok = dev.write_card(cid, wp=wp)
        print("write ok" if ok else "write failed")
        return 0 if ok else 2


def cmd_sniff(args: argparse.Namespace) -> int:
    # D302 usually only responds to commands; this is mostly useful to confirm
    # *any* bytes come in (e.g. echoes/garbage from wrong baudrate).
    with _open_dev(args) as dev:
        end = time.monotonic() + args.seconds
        seen = b""
        while time.monotonic() < end:
            chunk = dev.ser.read(256)
            if chunk:
                seen += chunk
                if args.debug:
                    print(f"<~ {chunk.hex(' ')}")
            time.sleep(0.05)

        if seen:
            print(f"received {len(seen)} bytes")
            if not args.debug:
                print(seen.hex(" "))
            return 0
        print("no bytes received")
        return 2


def _print_help() -> None:
    print(
        """Commands:
  help
  probe                  (HELLO/ACK)
  read                   (READ card id)
  write <hexid> [--ro]   (WRITE card id; <hexid>=10 hex chars)
  quit/exit

Examples:
  probe
  read
  write 0102030405
  write 0102030405 --ro
"""
    )


def cmd_interactive(args: argparse.Namespace) -> int:
    with _open_dev(args) as dev:
        print("D302 interactive mode. Type 'help' for commands.")
        while True:
            try:
                line = input("d302> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0

            if not line:
                continue

            try:
                parts = shlex.split(line)
            except ValueError as e:
                print(f"parse error: {e}")
                continue

            cmd = parts[0].lower()
            rest = parts[1:]

            try:
                if cmd in {"quit", "exit"}:
                    return 0
                if cmd == "help":
                    _print_help()
                    continue

                if cmd == "probe":
                    print("hello/ack ok" if dev.hello() else "hello/ack failed")
                    continue

                if cmd == "read":
                    cid = dev.read_card()
                    print(f"card id: {cid.hex()}")
                    continue

                if cmd == "write":
                    if not rest:
                        print("usage: write <hexid> [--ro]")
                        continue
                    cid = _hex_to_bytes(rest[0])
                    if len(cid) != 5:
                        print("hexid must be exactly 10 hex chars")
                        continue
                    ro = "--ro" in rest[1:] or "--read-only" in rest[1:]
                    wp = 0xFF if ro else 0x00
                    ok = dev.write_card(cid, wp=wp)
                    print("write ok" if ok else "write failed")
                    continue

                print(f"unknown command: {cmd} (type 'help')")

            except Exception as e:
                print(f"error: {e}")

    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser()
    p.add_argument("--port", default="/dev/ttyUSB0")
    p.add_argument("--baudrate", type=int, default=4800)
    p.add_argument("--timeout", type=float, default=1.0)
    p.add_argument("--open-delay", type=float, default=0.5)
    p.add_argument("--debug", action="store_true")

    sub = p.add_subparsers(dest="cmd", required=True)

    probe = sub.add_parser("probe", help="send HELLO and expect ACK")
    probe.set_defaults(func=cmd_probe)

    read = sub.add_parser("read", help="read 5-byte card id")
    read.set_defaults(func=cmd_read)

    write = sub.add_parser("write", help="write 5-byte card id")
    write.add_argument("--hexid", required=True, help="10 hex chars (5 bytes)")
    write.add_argument("--read-only", action="store_true", help="set write-protect to 0xFF")
    write.set_defaults(func=cmd_write)

    sniff = sub.add_parser("sniff", help="read any raw bytes for a few seconds")
    sniff.add_argument("--seconds", type=float, default=2.0)
    sniff.set_defaults(func=cmd_sniff)

    interactive = sub.add_parser("interactive", help="interactive REPL")
    interactive.set_defaults(func=cmd_interactive)

    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
