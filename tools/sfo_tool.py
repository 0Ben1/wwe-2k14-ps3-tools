#!/usr/bin/env python3
"""Read and inspect PS3 PARAM.SFO files."""
import argparse
import struct
import sys


def parse_sfo(path: str) -> dict:
    with open(path, "rb") as f:
        data = f.read()
    magic, ver, key_off, data_off, count = struct.unpack("<4sIIII", data[:20])
    if magic != b"\x00PSF":
        raise ValueError(f"Not a valid SFO file (magic={magic!r})")
    result = {}
    for i in range(count):
        k_off, fmt, d_len, d_max, v_off = struct.unpack("<HHIII", data[20 + i * 16 : 36 + i * 16])
        k_end = data.index(b"\x00", key_off + k_off)
        key = data[key_off + k_off : k_end].decode("utf-8", "replace")
        raw = data[data_off + v_off : data_off + v_off + d_len]
        if fmt == 0x0404:
            val = struct.unpack("<I", raw[:4])[0]
        else:
            val = raw.rstrip(b"\x00").decode("utf-8", "replace")
        result[key] = val
    return result


def main():
    p = argparse.ArgumentParser(description="Inspect PS3 PARAM.SFO files")
    p.add_argument("sfo", help="Path to PARAM.SFO")
    args = p.parse_args()
    for k, v in parse_sfo(args.sfo).items():
        print(f"{k} = {v}")


if __name__ == "__main__":
    main()
