#!/usr/bin/env python3
"""Checks the lists against the rules Weaver applies on import.

Usage: python3 tools/check.py [file ...]

A file named i2p-address-book.json is checked as the address book, any other
file as the starter list. With no argument the starter list is checked.
Exit status 0 when every list passes, 1 with one line per problem otherwise.
"""
import base64
import json
import os
import re
import sys

STARTER_LIST = "i2p-starter-list.json"
ADDRESS_BOOK = "i2p-address-book.json"
MAX_BYTES = 1 << 20
MAX_SOURCES = 32
MAX_SIGNERS = 32
MAX_NAMES = 1000
MAX_BOOK_BYTES = 16 << 20
MAX_BOOK_NAMES = 100_000
URL = re.compile(r"^https://[^/@?#\s]+(?:/[^?#\s]*)?$")
MODULUS = re.compile(r"^[A-Za-z0-9+/]{683}=$")
NAME = re.compile(
    r"^(?!.*(?:^|[.])[bB]32[.][iI]2[pP]$)"
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?[.])+[iI]2[pP]$"
)
ADDRESS = re.compile(r"^[a-zA-Z0-9~-]+={0,2}$")
# 256-byte public key, 128-byte signing key, 3-byte certificate header.
MIN_DESTINATION = 387
# 256 bits in 52 characters: the last one carries a single bit.
B32 = re.compile(r"[a-z2-7]{51}[aq]")


def no_duplicate_keys(pairs):
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("an object repeats a key")
    return dict(pairs)


def fields(entry, wanted, where, problems):
    if not isinstance(entry, dict) or set(entry) != set(wanted):
        problems.append(f"{where}: must be an object with exactly {sorted(wanted)}")
        return None
    values = [entry[key] for key in wanted]
    if not all(isinstance(value, str) for value in values):
        problems.append(f"{where}: every field must be a string")
        return None
    return values


def unique(seen, value, where, what, problems):
    if value in seen:
        problems.append(f"{where}: {what} appears twice")
    seen.add(value)


def check(raw):
    problems = []
    if len(raw) > MAX_BYTES:
        return [f"the list is {len(raw)} bytes; the limit is {MAX_BYTES}"]
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicate_keys)
    except (UnicodeDecodeError, ValueError) as error:
        return [f"not a UTF-8 JSON document: {error}"]
    if not isinstance(doc, dict) or set(doc) != {"version", "sources", "signers", "names"}:
        return ["the top level must hold exactly version, sources, signers and names"]
    if type(doc["version"]) is not int or doc["version"] != 1:
        problems.append("version must be 1")
    for key in ("sources", "signers", "names"):
        if not isinstance(doc[key], list):
            return problems + [f"{key} must be an array"]

    sources = doc["sources"]
    if not 1 <= len(sources) <= MAX_SOURCES:
        problems.append(f"sources must hold 1 to {MAX_SOURCES} entries")
    urls = set()
    for i, entry in enumerate(sources):
        where = f"sources[{i}]"
        got = fields(entry, ("url", "operator"), where, problems)
        if got is None:
            continue
        url, operator = got
        if len(url) > 2048 or not URL.match(url):
            problems.append(f"{where}: url must be HTTPS without credentials, query or fragment")
        if not 1 <= len(operator) <= 255:
            problems.append(f"{where}: operator must be 1 to 255 characters")
        unique(urls, url, where, "url", problems)

    signers = doc["signers"]
    if not 1 <= len(signers) <= MAX_SIGNERS:
        problems.append(f"signers must hold 1 to {MAX_SIGNERS} entries")
    signer_names, moduli = set(), set()
    for i, entry in enumerate(signers):
        where = f"signers[{i}]"
        got = fields(entry, ("name", "modulusBase64"), where, problems)
        if got is None:
            continue
        name, modulus = got
        if not 1 <= len(name) <= 255:
            problems.append(f"{where}: name must be 1 to 255 characters")
        if not MODULUS.match(modulus):
            problems.append(f"{where}: modulusBase64 must be 512 bytes in padded standard Base64")
        else:
            value = base64.b64decode(modulus, validate=True)
            if len(value) != 512 or value[0] < 0x80 or value[-1] % 2 == 0:
                problems.append(f"{where}: modulusBase64 is not an RSA-4096 modulus")
        unique(signer_names, name, where, "name", problems)
        unique(moduli, modulus, where, "modulus", problems)

    names = doc["names"]
    if len(names) > MAX_NAMES:
        problems.append(f"names must hold at most {MAX_NAMES} entries")
    hosts = set()
    for i, entry in enumerate(names):
        where = f"names[{i}]"
        got = fields(entry, ("name", "addressBase64"), where, problems)
        if got is None:
            continue
        name, address = got
        if len(name) > 255 or not NAME.match(name):
            problems.append(f"{where}: name must be a .i2p name that is not a .b32.i2p name")
        if len(address) > 524 or not ADDRESS.match(address):
            problems.append(f"{where}: addressBase64 must be an I2P Base64 destination")
        else:
            try:
                destination = base64.b64decode(address, altchars=b"-~", validate=True)
            except ValueError:
                destination = b""
            if len(destination) < MIN_DESTINATION:
                problems.append(f"{where}: addressBase64 is not a complete destination")
        unique(hosts, name.lower(), where, "name", problems)
    return problems


def is_name(name):
    return len(name) <= 255 and name == name.lower() and NAME.fullmatch(name) is not None


def check_address_book(raw):
    problems = []
    if len(raw) > MAX_BOOK_BYTES:
        return [f"the list is {len(raw)} bytes; the limit is {MAX_BOOK_BYTES}"]
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicate_keys)
    except (UnicodeDecodeError, ValueError) as error:
        return [f"not a UTF-8 JSON document: {error}"]
    if not isinstance(doc, dict) or set(doc) != {"version", "names"}:
        return ["the top level must hold exactly version and names"]
    if type(doc["version"]) is not int or doc["version"] != 1:
        problems.append("version must be 1")
    names = doc["names"]
    if not isinstance(names, list):
        return problems + ["names must be an array"]
    if len(names) > MAX_BOOK_NAMES:
        return problems + [f"names must hold at most {MAX_BOOK_NAMES} entries"]

    hosts = set()
    previous = ""
    for i, entry in enumerate(names):
        where = f"names[{i}]"
        got = fields(entry, ("name", "b32"), where, problems)
        if got is None:
            continue
        name, b32 = got
        if not is_name(name):
            problems.append(f"{where}: name must be a lowercase .i2p name that is not a .b32.i2p name")
        if not B32.fullmatch(b32):
            problems.append(f"{where}: b32 must be a SHA-256 hash in 52 lowercase base32 characters")
        if name < previous:
            problems.append(f"{where}: names must be sorted")
        previous = name
        unique(hosts, name, where, "name", problems)
    return problems


def main(argv):
    failed = False
    for path in argv[1:] or (STARTER_LIST,):
        rules = check_address_book if os.path.basename(path) == ADDRESS_BOOK else check
        with open(path, "rb") as file:
            problems = rules(file.read())
        for problem in problems:
            print(f"{path}: {problem}", file=sys.stderr)
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
