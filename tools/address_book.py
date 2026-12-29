#!/usr/bin/env python3
"""Converts a local hosts.txt file into i2p-address-book.json.

Usage: python3 tools/address_book.py <hosts.txt> [output] [--min-names N]

Lines that do not name a complete destination are skipped and counted on
stderr. The first line for a name wins. Exit status 1, with nothing written,
when the result holds fewer than N names or breaks a rule of tools/check.py.
"""
import argparse
import base64
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from check import (  # noqa: E402
    ADDRESS,
    ADDRESS_BOOK,
    MIN_DESTINATION,
    check_address_book,
    is_name,
)

SKIPPED = ("malformed line", "b32 name", "invalid name", "short destination", "duplicate name")


def b32(destination):
    digest = hashlib.sha256(destination).digest()
    return base64.b32encode(digest).decode("ascii").rstrip("=").lower()


def complete(decoded):
    """Returns the destination decoded starts with, or None when it is cut."""
    if len(decoded) < MIN_DESTINATION:
        return None
    # The certificate header is a type byte and the length of what follows it.
    length = MIN_DESTINATION + int.from_bytes(decoded[MIN_DESTINATION - 2 : MIN_DESTINATION], "big")
    return decoded[:length] if len(decoded) >= length else None


def convert(raw):
    """Returns the address book for a hosts.txt file, and the skipped counts."""
    names = {}
    skipped = dict.fromkeys(SKIPPED, 0)
    for line in raw.decode("utf-8-sig", errors="replace").split("\n"):
        # A comment line, or the metadata after a destination.
        line = line.partition("#")[0].strip()
        if not line:
            continue
        name, _, address = line.partition("=")
        name, address = name.strip().lower(), address.strip()
        if not name or not ADDRESS.fullmatch(address):
            skipped["malformed line"] += 1
            continue
        try:
            decoded = base64.b64decode(address, altchars=b"-~", validate=True)
        except ValueError:
            skipped["malformed line"] += 1
            continue
        destination = complete(decoded)
        if name.endswith(".b32.i2p"):
            skipped["b32 name"] += 1
        elif not is_name(name):
            skipped["invalid name"] += 1
        elif destination is None:
            skipped["short destination"] += 1
        elif name in names:
            skipped["duplicate name"] += 1
        else:
            names[name] = b32(destination)
    book = {
        "version": 1,
        "names": [{"name": name, "b32": names[name]} for name in sorted(names)],
    }
    return book, skipped


def encode(book):
    return (json.dumps(book, separators=(",", ":")) + "\n").encode("utf-8")


def main(argv):
    parser = argparse.ArgumentParser(prog="address_book.py")
    parser.add_argument("hosts", help="a hosts.txt file")
    parser.add_argument("output", nargs="?", default=ADDRESS_BOOK)
    parser.add_argument("--min-names", type=int, default=0, metavar="N")
    args = parser.parse_args(argv[1:])
    with open(args.hosts, "rb") as file:
        book, skipped = convert(file.read())
    print(f"names: {len(book['names'])}", file=sys.stderr)
    for reason, count in skipped.items():
        print(f"skipped, {reason}: {count}", file=sys.stderr)
    encoded = encode(book)
    problems = check_address_book(encoded)
    if len(book["names"]) < args.min_names:
        problems.append(f"fewer than {args.min_names} names")
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    with open(args.output, "wb") as file:
        file.write(encoded)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
