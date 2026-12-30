#!/usr/bin/env python3
"""Check MIPS NOR TRX space for a FreshTomato upgrade without writing flash."""

import argparse
import json
from pathlib import Path
import re
import struct
import sys

MODELS = json.loads(Path(__file__).with_name("mips-layouts.json").read_text(encoding="ascii"))
TRX = struct.Struct("<4s6I")


def geometry(profile, dump):
    """Return linux partition bytes and erase size from a dump or an explicit estimate."""
    flash = profile["flash_mib"] << 20
    if dump is None:
        return flash - 0x40000 - 0x10000, 0x10000
    rows = [line for line in dump.read_text(encoding="ascii").splitlines() if '"linux"' in line]
    if len(rows) != 1:
        raise ValueError('expected exactly one "linux" partition')
    match = re.fullmatch(r'\s*mtd\d+:\s+([\da-fA-F]+)\s+([\da-fA-F]+)\s+"linux"\s*', rows[0])
    if not match:
        raise ValueError("invalid /proc/mtd row")
    size, erase = (int(value, 16) for value in match.groups())
    if not 0 < erase <= size < flash or erase & (erase - 1) or size % erase or erase < TRX.size:
        raise ValueError("inconsistent linux size, erase size or model capacity")
    return size, erase


def payload(path, profile):
    """Read the TRX length and outer header size for the selected Linksys family."""
    if not path.is_file():
        raise ValueError("expected a regular firmware file")
    with path.open("rb") as stream:
        header = stream.read(32 + TRX.size)
        length = stream.seek(0, 2)
    offset = 0
    if header[:4] != b"HDR0":
        if header[:4] != profile["magic"].encode("ascii") or header[14:18] != b"U2ND":
            raise ValueError("unsupported image or wrong model header")
        offset = 32
    if len(header) < offset + TRX.size:
        raise ValueError("truncated TRX header")
    magic, size, _, flags, *_ = TRX.unpack_from(header, offset)
    if magic != b"HDR0" or size <= TRX.size or size + offset > length:
        raise ValueError("invalid TRX magic or declared length")
    if flags & 1:
        raise ValueError("TRX_NO_HEADER is outside this check's scope")
    return size, offset, length - offset - size


def main():
    """Report each selected image and return the most severe result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=sorted(MODELS), required=True)
    layout = parser.add_mutually_exclusive_group(required=True)
    layout.add_argument("--mtd", type=Path, help="saved /proc/mtd from this device")
    layout.add_argument("--estimate", action="store_true", help="assume 256 KiB boot and 64 KiB NVRAM")
    parser.add_argument("--min-free", type=int, default=0, metavar="BYTES",
                        help="require this much room for additional TRX bytes")
    parser.add_argument("images", nargs="+", type=Path, help="raw TRX or supported Linksys image")
    args = parser.parse_args()
    if args.min_free < 0:
        parser.error("--min-free must be nonnegative")
    profile = MODELS[args.model]
    try:
        limit, erase = geometry(profile, args.mtd)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    source = "ESTIMATE ONLY" if args.estimate else "MTD dump"
    print(f"{args.model} [{source}] linux={limit} erase={erase} bytes")
    print("Size only. No CRC, hardware compatibility or flash safety check.")
    status = 0
    for image in args.images:
        try:
            size, wrapper, trailing = payload(image, profile)
        except (OSError, ValueError) as error:
            print(f"ERROR {str(image)!r}: {error}", file=sys.stderr)
            status = 2
            continue
        aligned = ((size + erase - 1) // erase) * erase
        free = limit - aligned
        result = "OVER" if free < 0 else "LAST BLOCK" if free == 0 else "WITHIN"
        if 0 <= limit - size < args.min_free:
            result = "LOW SPACE"
        print(f"{result} {str(image)!r} trx={size} wrapper={wrapper} trailing={trailing} "
              f"headroom={limit - size:+d} rounded={aligned} blocks_free={free // erase:+d}")
        if free < 0 or limit - size < args.min_free:
            status = max(status, 1)
    return status


if __name__ == "__main__":
    sys.exit(main())
