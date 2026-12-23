#!/usr/bin/env python3
"""The published list passes, and a list broken in one place does not."""
import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from check import check  # noqa: E402

LIST = pathlib.Path(__file__).parent.parent / "i2p-starter-list.json"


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


if __name__ == "__main__":
    unittest.main()
