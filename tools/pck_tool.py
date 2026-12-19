#!/usr/bin/env python3
"""Inspect and extract Audiokinetic Wwise AKPK (.pck) audio archives (PS3 big-endian / PC little-endian)."""
import argparse
import os
import struct
import subprocess


def parse_akpk(path: str):
    with open(path, "rb") as f:
        hdr = f.read(28)
        if hdr[:4] != b"AKPK":
            raise ValueError(f"Not an AKPK file: {hdr[:4]!r}")
        # Detect endianness from version field (always 1)
        if struct.unpack(">I", hdr[8:12])[0] == 1:
            end = ">"
        elif struct.unpack("<I", hdr[8:12])[0] == 1:
            end = "<"
        else:
            raise ValueError("Cannot detect AKPK endianness")

        hdr_size, ver, lang_sz, bnk_sz, wem_sz, ext_sz = struct.unpack(end + "IIIIII", hdr[4:28])
        # Header layout: magic(4) + hdr_size(4) + ver(4) + lang_sz(4) + bnk_sz(4) + wem_sz(4) + ext_sz(4) = 28 bytes
        f.seek(28)
        lang_sec = f.read(lang_sz)
        bnk_sec = f.read(bnk_sz)
        wem_sec = f.read(wem_sz)

    def parse_table(sec: bytes, is_64=False):
        if len(sec) < 4:
            return []
        cnt = struct.unpack(end + "I", sec[:4])[0]
        entries = []
        pos = 4
        fmt = (end + "QIIII") if is_64 else (end + "IIIII")
        esz = struct.calcsize(fmt)
        for _ in range(cnt):
            if pos + esz > len(sec):
                break
            fid, mult, size, off_mult, lang = struct.unpack(fmt, sec[pos : pos + esz])
            pos += esz
            entries.append({
                "id": fid,
                "offset": off_mult * mult,
                "size": size,
                "lang_id": lang,
            })
        return entries

    return {
        "endian": "big" if end == ">" else "little",
        "banks": parse_table(bnk_sec),
        "streams": parse_table(wem_sec),
    }


def main():
    p = argparse.ArgumentParser(description="Inspect/extract PS3 Wwise AKPK (.pck) audio packages")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_ls = sub.add_parser("list", help="List banks and WEM audio streams in a .pck file")
    p_ls.add_argument("pck")
    p_ls.add_argument("--limit", type=int, default=30)

    p_ex = sub.add_parser("extract", help="Extract WEM/BNK entries from a .pck file")
    p_ex.add_argument("pck")
    p_ex.add_argument("out")
    p_ex.add_argument("--id", help="Optional hex or decimal stream ID to extract (extracts all if omitted)")
    p_ex.add_argument("--wav", action="store_true", help="Also decode extracted .wem to .wav via vgmstream-cli")

    args = p.parse_args()
    info = parse_akpk(args.pck)

    if args.cmd == "list":
        print(f"{args.pck} ({info['endian']}-endian): {len(info['banks'])} banks, {len(info['streams'])} WEM streams")
        for label, items in (("Banks (.bnk)", info["banks"]), ("Streams (.wem)", info["streams"])):
            print(f"  {label}:")
            for it in items[: args.limit]:
                print(f"    id={it['id']} (0x{it['id']:08x})  off=0x{it['offset']:08x}  size={it['size']:>10}B  lang={it['lang_id']}")
            if len(items) > args.limit:
                print(f"    ... ({len(items) - args.limit} more)")
    elif args.cmd == "extract":
        os.makedirs(args.out, exist_ok=True)
        target_id = int(args.id, 0) if args.id else None
        count = 0
        with open(args.pck, "rb") as f:
            for ext, items in (("bnk", info["banks"]), ("wem", info["streams"])):
                for it in items:
                    if target_id is not None and it["id"] != target_id:
                        continue
                    f.seek(it["offset"])
                    blob = f.read(it["size"])
                    out_p = os.path.join(args.out, f"{it['id']:010d}_{it['id']:08X}.{ext}")
                    with open(out_p, "wb") as of:
                        of.write(blob)
                    if args.wav and ext == "wem":
                        subprocess.run(["vgmstream-cli", "-o", out_p[:-4] + ".wav", out_p], check=False)
                    count += 1
        print(f"Extracted {count} item(s) -> {args.out}")


if __name__ == "__main__":
    main()
