#!/usr/bin/env python3
"""The published list passes, and a list broken in one place does not."""
import base64
import contextlib
import copy
import hashlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import address_book  # noqa: E402
from check import MAX_BOOK_BYTES, MAX_BOOK_NAMES, check, check_address_book, main  # noqa: E402

LIST = pathlib.Path(__file__).parent.parent / "i2p-starter-list.json"
BOOK_NAME = "i2p-address-book.json"


def encoded(doc):
    return json.dumps(doc).encode()


class Check(unittest.TestCase):
    def setUp(self):
        self.raw = LIST.read_bytes()
        self.doc = json.loads(self.raw)

    def broken(self, change):
        doc = copy.deepcopy(self.doc)
        change(doc)
        return check(encoded(doc))

    def test_the_published_list_passes(self):
        self.assertEqual(check(self.raw), [])

    def test_a_source_that_is_not_plain_https_fails(self):
        for url in ("http://seed.invalid/", "https://user@seed.invalid/", "https://seed.invalid/?a=1"):
            self.assertTrue(self.broken(lambda d: d["sources"][0].update(url=url)), url)

    def test_a_repeated_source_signer_or_name_fails(self):
        for key in ("sources", "signers", "names"):
            self.assertTrue(self.broken(lambda d: d[key].append(d[key][0])), key)

    def test_a_short_or_even_modulus_fails(self):
        short = self.doc["signers"][0]["modulusBase64"][4:]
        self.assertTrue(self.broken(lambda d: d["signers"][0].update(modulusBase64=short)))
        even = "A" * 683 + "="
        self.assertTrue(self.broken(lambda d: d["signers"][0].update(modulusBase64=even)))

    def test_a_b32_name_or_a_cut_destination_fails(self):
        self.assertTrue(self.broken(lambda d: d["names"][0].update(name="abc.b32.i2p")))
        self.assertTrue(self.broken(lambda d: d["names"][0].update(addressBase64="AAAA")))

    def test_an_unknown_or_missing_field_fails(self):
        self.assertTrue(self.broken(lambda d: d.update(su3Base64="AAAA")))
        self.assertTrue(self.broken(lambda d: d.pop("names")))
        self.assertTrue(self.broken(lambda d: d["sources"][0].update(note="x")))

    def test_too_many_entries_or_too_many_bytes_fails(self):
        self.assertTrue(self.broken(lambda d: d.update(sources=[])))
        self.assertTrue(check(self.raw + b" " * (1 << 20)))

    def test_a_repeated_key_fails(self):
        self.assertTrue(check(b'{"version":1,"version":1,"sources":[],"signers":[],"names":[]}'))


class CheckAddressBook(unittest.TestCase):
    def setUp(self):
        self.doc = {
            "version": 1,
            "names": [
                {"name": "alpha.i2p", "b32": "a" * 52},
                {"name": "beta.i2p", "b32": "b" * 51 + "q"},
            ],
        }

    def broken(self, change):
        doc = copy.deepcopy(self.doc)
        change(doc)
        return check_address_book(encoded(doc))

    def test_a_filled_book_and_an_empty_one_pass(self):
        self.assertEqual(check_address_book(encoded(self.doc)), [])
        self.assertEqual(self.broken(lambda d: d.update(names=[])), [])

    def test_a_name_that_is_not_a_lowercase_i2p_name_fails(self):
        for name in ("alphA.i2p", "alpha.b32.i2p", "alpha.com", "-a.i2p", "alpha.i2p\n", ".i2p", "a" * 252 + ".i2p"):
            self.assertTrue(self.broken(lambda d: d["names"][0].update(name=name)), name)

    def test_a_b32_that_is_not_a_hash_fails(self):
        for b32 in ("a" * 51, "a" * 53, "A" * 52, "1" + "a" * 51, "a" * 51 + "b", "a" * 52 + "\n", "a" * 52 + ".b32.i2p"):
            self.assertTrue(self.broken(lambda d: d["names"][0].update(b32=b32)), b32)

    def test_unsorted_or_repeated_names_fail(self):
        self.assertEqual(self.broken(lambda d: d["names"].reverse()), ["names[1]: names must be sorted"])
        self.assertEqual(
            self.broken(lambda d: d["names"].append(d["names"][1])), ["names[2]: name appears twice"]
        )

    def test_an_unknown_missing_or_repeated_key_fails(self):
        self.assertTrue(self.broken(lambda d: d.update(sources=[])))
        self.assertTrue(self.broken(lambda d: d.pop("names")))
        self.assertTrue(self.broken(lambda d: d["names"][0].update(note="x")))
        self.assertTrue(self.broken(lambda d: d["names"][0].pop("b32")))
        self.assertTrue(check_address_book(b'{"version":1,"names":[],"names":[]}'))

    def test_a_wrong_version_or_type_fails(self):
        for version in (2, True, "1", 1.0):
            self.assertTrue(self.broken(lambda d: d.update(version=version)), version)
        self.assertTrue(self.broken(lambda d: d.update(names={})))
        self.assertTrue(self.broken(lambda d: d["names"][0].update(b32=1)))

    def test_too_many_entries_or_too_many_bytes_fails(self):
        entries = [{"name": f"n{i:06}.i2p", "b32": "a" * 52} for i in range(MAX_BOOK_NAMES + 1)]
        self.assertEqual(self.broken(lambda d: d.update(names=entries[:-1])), [])
        self.assertTrue(self.broken(lambda d: d.update(names=entries)))
        raw = encoded(self.doc)
        self.assertEqual(check_address_book(raw.ljust(MAX_BOOK_BYTES)), [])
        self.assertTrue(check_address_book(raw.ljust(MAX_BOOK_BYTES + 1)))

    def test_the_file_name_selects_the_rules(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / BOOK_NAME
            path.write_bytes(encoded(self.doc))
            self.assertEqual(main(["check.py", str(LIST), str(path)]), 0)
            path.write_bytes(LIST.read_bytes())
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["check.py", str(LIST), str(path)]), 1)


def i2p_base64(data):
    return base64.b64encode(data, altchars=b"-~").decode()


def b32_by_hand(data):
    """The digest as one number, padded to 260 bits and read 5 bits at a time."""
    number = int(hashlib.sha256(data).hexdigest(), 16) << 4
    return "".join("abcdefghijklmnopqrstuvwxyz234567"[number >> shift & 31] for shift in range(255, -1, -5))


class AddressBook(unittest.TestCase):
    # 0xfb and 0xff bytes encode to both characters I2P Base64 changes.
    # The certificate is type 5 with 4 bytes, so the destination is 391 bytes.
    FIRST = b"\xfb\xef\xbe" + b"\xff" * 381 + b"\x05\x00\x04" + b"\x00\x07\x00\x04"
    # The certificate is empty: 387 bytes.
    SECOND = bytes(range(256)) + bytes(131)

    def hosts(self):
        first, second = i2p_base64(self.FIRST), i2p_base64(self.SECOND)
        self.assertIn("-", first)
        self.assertIn("~", first)
        self.assertTrue(first.endswith("=="))
        return "\n".join(
            (
                "# a comment",
                "",
                f"zeta.i2p={first}",
                f"Alpha.i2p={second}#!date=1#owner=x=y\r",
                "no destination here",
                "empty.i2p=",
                f"standard.i2p={'+/' * 258}",
                f"cut.i2p={second[:-1]}",
                f"zeta.i2p={second}",
                f"abc.b32.i2p={second}",
                f"under_score.i2p={second}",
                f"short.i2p={i2p_base64(bytes(386))}",
                "",
            )
        ).encode()

    def test_a_hosts_file_becomes_a_sorted_book(self):
        book, skipped = address_book.convert(self.hosts())
        self.assertEqual(
            book,
            {
                "version": 1,
                "names": [
                    {"name": "alpha.i2p", "b32": b32_by_hand(self.SECOND)},
                    {"name": "zeta.i2p", "b32": b32_by_hand(self.FIRST)},
                ],
            },
        )
        self.assertEqual(
            skipped,
            {
                "malformed line": 4,
                "b32 name": 1,
                "invalid name": 1,
                "short destination": 1,
                "duplicate name": 1,
            },
        )

    def test_only_the_destination_is_hashed(self):
        self.assertEqual((len(self.FIRST), len(self.SECOND)), (391, 387))
        for destination in (self.FIRST, self.SECOND):
            for extra in (b"", b"\x01", b"\x01\x02\x03"):
                line = f"site.i2p={i2p_base64(destination + extra)}\n".encode()
                book, _ = address_book.convert(line)
                self.assertEqual(book["names"], [{"name": "site.i2p", "b32": b32_by_hand(destination)}])

    def test_a_destination_cut_inside_its_certificate_is_short(self):
        for size in (386, 387, 390):
            book, skipped = address_book.convert(f"site.i2p={i2p_base64(self.FIRST[:size])}".encode())
            self.assertEqual(book["names"], [])
            self.assertEqual(skipped["short destination"], 1)

    def test_too_few_names_write_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            hosts, out = pathlib.Path(folder) / "hosts.txt", pathlib.Path(folder) / BOOK_NAME
            hosts.write_bytes(self.hosts())
            command = ["address_book.py", str(hosts), str(out), "--min-names"]
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(address_book.main(command + ["3"]), 1)
                self.assertFalse(out.exists())
                self.assertEqual(address_book.main(command + ["2"]), 0)
                self.assertTrue(out.exists())

    def test_the_written_file_is_minified_and_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            hosts, out = pathlib.Path(folder) / "hosts.txt", pathlib.Path(folder) / BOOK_NAME
            hosts.write_bytes(self.hosts())
            with contextlib.redirect_stderr(io.StringIO()) as summary:
                self.assertEqual(address_book.main(["address_book.py", str(hosts), str(out)]), 0)
            raw = out.read_bytes()
        self.assertIn("names: 2\n", summary.getvalue())
        self.assertIn("skipped, malformed line: 4\n", summary.getvalue())
        self.assertTrue(raw.startswith(b'{"version":1,"names":[{"name":"alpha.i2p","b32":"'))
        self.assertTrue(raw.endswith(b'"}]}\n'))
        self.assertNotIn(b" ", raw)
        self.assertEqual(check_address_book(raw), [])


if __name__ == "__main__":
    unittest.main()
