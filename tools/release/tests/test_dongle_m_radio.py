import hashlib
import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dongle_m_radio import RADIOS, validate_gbl


def tag(kind, body):
    return struct.pack("<II", kind, len(body)) + body


def fixture(extra=b""):
    body = tag(0x03A617EB, bytes(8)) + tag(0xF40A0AF4, bytes(28))
    identity = RADIOS["nerivec-312"]["spinel"].encode()
    body += tag(0xFD0303FD, identity + b"; EFR32; test") + extra
    body += struct.pack("<II", 0xFC0404FC, 4)
    body += struct.pack("<I", zlib.crc32(body))
    return body + b"\xff" * (-len(body) % 4)


def profile(blob):
    return dict(RADIOS["nerivec-312"], size=len(blob), sha256=hashlib.sha256(blob).hexdigest())


class RadioTests(unittest.TestCase):
    def test_known_layouts(self):
        for extra in (b"", tag(0xFD0303FD, b"x") + tag(0xF60808F6, b"info")):
            blob = fixture(extra)
            validate_gbl(blob, profile(blob))

    def test_wrong_target_or_stale_download(self):
        blob = fixture()
        for change in ({"sha256": "0"*64}, {"spinel": RADIOS["sonoff-245"]["spinel"]},
                       {"runtime_baud": 9600}, {"bootloader_baud": 460800}):
            with self.assertRaises(ValueError):
                validate_gbl(blob, {**profile(blob), **change})

    def test_reject_non_application_and_broken_files_even_if_hash_matches(self):
        bad_crc = bytearray(fixture())
        bad_crc[12] ^= 1
        for blob in (fixture(tag(0xF50909F5, b"bootloader")), fixture()[:-5],
                     fixture() + b"extra", bytes(bad_crc), b""):
            with self.assertRaises(ValueError):
                validate_gbl(blob, profile(blob))
