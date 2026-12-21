"""Check an optional private MG24 application and generate the runtime constants."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

ROOT = Path(__file__).resolve().parents[2]
RADIOS = json.loads(Path(__file__).with_name("dongle_m_radios.json").read_text(encoding="utf-8"))


def validate_gbl(data, profile):
    if len(data) != profile["size"] or hashlib.sha256(data).hexdigest() != profile["sha256"]:
        raise ValueError("private Dongle-M GBL size or SHA-256 mismatch")
    if profile["runtime_baud"] not in (115200, 460800) or profile["bootloader_baud"] != 115200:
        raise ValueError("unsupported Dongle-M UART settings")
    identity = profile["spinel"]
    if not re.fullmatch(r"SL-OPENTHREAD/[0-9.]+_GitHub-[a-f0-9]+", identity):
        raise ValueError("invalid Spinel identifier")
    # Accept the two known uncompressed application layouts. A bootloader or
    # secure element update must never ride along with a radio experiment.
    header, app, program, metadata, end = 0x03A617EB, 0xF40A0AF4, 0xFD0303FD, 0xF60808F6, 0xFC0404FC
    offset = 0
    tags = []
    found = False
    while offset + 8 <= len(data):
        tag, length = struct.unpack_from("<II", data, offset)
        start = offset + 8
        offset = start + length
        tags.append(tag)
        if offset > len(data):
            raise ValueError("truncated GBL tag")
        if tag == program and (identity + "; EFR32;").encode() in data[start:offset]:
            found = True
        if tag == end:
            break
    if tags not in ([header, app, program, end], [header, app, program, program, metadata, end]):
        raise ValueError("unrecognized GBL layout, expected a radio application only")
    if length != 4 or data[offset:] != b"\xff" * (-offset % 4) or zlib.crc32(data[:offset]) != 0x2144DF1C:
        raise ValueError("invalid GBL footer, padding or checksum")
    if not found:
        raise ValueError("Spinel identifier does not match the radio application")


def read_radio(name):
    profile = RADIOS[name]
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+\.gbl", profile["filename"]):
        raise ValueError("invalid GBL filename")
    path = ROOT / ".local/firmware" / profile["filename"]
    data = path.read_bytes()
    validate_gbl(data, profile)
    return profile, path, data


def configure(name, output):
    profile, path, _ = read_radio(name)
    output.write_text(
        f'#define DONGLE_M_RCP_EXPECTED_SIZE {profile["size"]}U\n'
        f'#define DONGLE_M_RCP_EXPECTED_SHA256 "{profile["sha256"]}"\n'
        f'#define DONGLE_M_RCP_EXPECTED_SPINEL_VERSION "{profile["spinel"]}"\n'
        f'#define DONGLE_M_RCP_RUNTIME_BAUD {profile["runtime_baud"]}U\n'
        f'#define DONGLE_M_RCP_BOOTLOADER_BAUD {profile["bootloader_baud"]}U\n',
        encoding="ascii")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=RADIOS)
    parser.add_argument("header", type=Path)
    args = parser.parse_args()
    try:
        print(configure(args.name, args.header))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
