#!/usr/bin/env python3
"""Rebuild/verify WWE 2K14 PS3 plistPS3.arc (and plistPS3_4x3.arc) from .def + .pac files."""
import argparse
import os
import struct

SECTOR = 0x800


def convert_pac_dir_to_arc_block(pac_path: str) -> bytes:
    """Read a PS3 EPAC/EPK8 directory at 0x800 and convert to big-endian plistPS3.arc format."""
    with open(pac_path, "rb") as f:
        hdr = f.read(16)
        magic, dir_size, _, _ = struct.unpack("<4sIII", hdr)
        if magic not in (b"EPAC", b"EPK8"):
            raise ValueError(f"{pac_path}: unexpected magic {magic!r}")
        f.seek(SECTOR)
        raw = f.read(dir_size)

    out = bytearray()
    pos = 0
    while pos + 12 <= len(raw):
        tag = raw[pos : pos + 4]
        if tag == b"\x00\x00\x00\x00":
            break
        size_words, flags, reserved = struct.unpack("<HHI", raw[pos + 4 : pos + 12])
        pos += 12
        byte_len = size_words * 4
        name_len = 8 if (flags & 1) or magic == b"EPK8" else 4
        entry_sz = name_len + 8
        count = byte_len // entry_sz

        # In plistPS3.arc: size_words & flags are stored as big-endian with nibble shift
        # Wait: verify exact encoding against original plistPS3.arc!
        out += tag
        out += struct.pack(">HHI", (size_words << 4) & 0xFFFF, (flags << 12) & 0xFFFF, reserved)
        for _ in range(count):
            name = raw[pos : pos + name_len]
            off_sec, sz_blk = struct.unpack("<II", raw[pos + name_len : pos + entry_sz])
            pos += entry_sz
            out += name + struct.pack(">II", off_sec, sz_blk)
    return bytes(out)


def build_arc(usrdir: str, def_name: str) -> bytes:
    def_path = os.path.join(usrdir, def_name)
    with open(def_path, "r", encoding="latin1") as f:
        pacs = [line.strip() for line in f if line.strip() and not line.startswith(";")]

    out = bytearray()
    for idx, rel in enumerate(pacs):
        pac_path = os.path.join(usrdir, rel)
        if idx == 0:
            out += b"\xff\x00\x00\x00"
        else:
            out += struct.pack(">HH", 0xFFFF, idx)
        out += convert_pac_dir_to_arc_block(pac_path)
    out += b"\xff\xff\xff\xff"
    return bytes(out)


def main():
    p = argparse.ArgumentParser(description="Verify or rebuild WWE 2K14 plistPS3.arc")
    p.add_argument("usrdir", help="Path to PS3_GAME/USRDIR")
    p.add_argument("--verify", action="store_true", help="Compare rebuilt .arc byte-for-byte against existing")
    p.add_argument("--write", action="store_true", help="Write updated plistPS3.arc and plistPS3_4x3.arc")
    args = p.parse_args()

    for base in ("plistPS3", "plistPS3_4x3"):
        def_f = f"{base}.def"
        arc_f = f"{base}.arc"
        arc_path = os.path.join(args.usrdir, arc_f)
        if not os.path.exists(os.path.join(args.usrdir, def_f)):
            continue
        rebuilt = build_arc(args.usrdir, def_f)
        if args.verify and os.path.exists(arc_path):
            with open(arc_path, "rb") as f:
                orig = f.read()
            if rebuilt == orig:
                print(f"[OK] {arc_f}: EXACT byte-for-byte match ({len(rebuilt)} bytes)")
            else:
                print(f"[DIFF] {arc_f}: rebuilt={len(rebuilt)} bytes vs orig={len(orig)} bytes")
                for i in range(min(len(rebuilt), len(orig))):
                    if rebuilt[i] != orig[i]:
                        print(f"  first diff at 0x{i:x}: rebuilt={rebuilt[i:i+16].hex(' ')} orig={orig[i:i+16].hex(' ')}")
                        break
        if args.write:
            with open(arc_path, "wb") as f:
                f.write(rebuilt)
            print(f"[WROTE] {arc_path} ({len(rebuilt)} bytes)")


if __name__ == "__main__":
    main()
