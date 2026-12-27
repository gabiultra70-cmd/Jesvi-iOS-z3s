#!/usr/bin/env python3
"""Check an existing private z3s boot image against a new Mu payload in memory. No files written."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ports/darwin27"))
from prepare import require
from package import check_loader, entries

SLOT = 0x100870
LIMIT = 0x80000


def properties(tree):
    magic, total, struct_at, strings, _, _, _, _, nstrings, nstruct = struct.unpack_from(">10I", tree)
    require(magic == 0xd00dfeed and total == len(tree), "DTB header")
    require(struct_at+nstruct <= total and strings+nstrings <= total, "DTB sections")
    cursor, end = struct_at, struct_at+nstruct
    stack, nodes = [], {}
    while cursor < end:
        token = struct.unpack_from(">I", tree, cursor)[0]
        cursor += 4
        if token == 1:  # FDT_BEGIN_NODE
            pos = tree.index(b"\0", cursor, end)
            stack.append(tree[cursor:pos].decode("ascii"))
            cursor = (pos+4) & ~3
            nodes["/".join(stack)] = {}
        elif token == 2:
            stack.pop()
        elif token == 3:
            size, offset = struct.unpack_from(">II", tree, cursor)
            cursor += 8
            require(offset < nstrings and cursor + size <= end, "DTB property bounds")
            name = tree[strings+offset:tree.index(b"\0", strings+offset, strings+nstrings)].decode("ascii")
            nodes["/".join(stack)][name] = tree[cursor:cursor+size]
            cursor += (size+3) & ~3
        elif token == 9:
            require(not stack, "DTB closing nodes")
            return nodes
        else:
            require(token == 4, "Unknown DTB token")
    raise ValueError("Missing end of DTB")


def check_board(tree):
    nodes = properties(tree)
    require(b"samsung,exynos990" in nodes[""]["compatible"].split(b"\0"), "Unexpected SoC")
    ids = sorted(int.from_bytes(p["reg"], "big") for n, p in nodes.items() if n.startswith("/cpus/cpu@"))
    require(ids == [0, 1, 2, 3, 4, 5, 256, 257], "Unexpected core map")
    expected = {
        "/mali@18500000": [(0x18500000, 0x5000)],
        "/interrupt-controller@10100000": [(0x10101000, 4096), (0x10102000, 4096)],
        "/system-controller@15860000": [(0x15860000, 0x10000)],
        "/watchdog_cl0@10050000": [(0x10050000, 256)],
        "/ufs@0x13100000": [(0x13100000, 512)],
        "/reserved-memory/cp_rmem": [(0xf0000000, 0x800000)],
        "/reserved-memory/cp_rmem_2": [(0xd0000000, 0x4000000)],
    }
    for key, ranges in expected.items():
        reg = nodes[key]["reg"]
        require(reg.startswith(b"".join(struct.pack(">QI", *r) for r in ranges)), key + " mismatch")
    return ids


def check_head(boot):
    require(boot[:8] == b"ANDROID!" and boot[0x838:0x83c] == b"ARMd", "BootShim required")
    word = lambda at: struct.unpack_from("<I", boot, at)[0]
    require(word(36) == 2048 and word(40) == 2 and word(1644) == 1660, "Unexpected Android boot header")
    require(word(8) == 0x200070 and not word(24) and not word(1632), "Unexpected Mu layout")
    start = 2048 + ((word(8)+2047) & ~2047) + ((word(16)+2047) & ~2047)
    size = word(1648)
    require(start == 0x201800 and size <= len(boot)-start, "DTBH outside boot head")
    dtbh = boot[start:start+size]
    header = struct.unpack_from(">6I", dtbh)
    require(header == (0xd7b7ab1e, size, 32, 32, 1, 32), "Expected a single Samsung DTB")
    length, offset = struct.unpack_from(">II", dtbh, 32)
    require(offset == 64 and length == size-offset, "Invalid tree bounds")
    return check_board(dtbh[offset:])


def validate(rom, handoff):
    with zipfile.ZipFile(rom) as archive:
        require(archive.getinfo("candidate.json").file_size < 65536, "Candidate manifest too large")
        manifest = json.loads(archive.read("candidate.json"))
        require(manifest["device"] == "z3s" and manifest["layout"] == "ios-only-v1", "Expected a z3s v2 candidate")
        boot_info = manifest["files"]["boot.img"]
        require(archive.getinfo("boot.img").file_size == boot_info["bytes"] < 0x1000000, "Invalid boot head size")
        boot = archive.read("boot.img")
        require(hashlib.sha256(boot).hexdigest() == boot_info["sha256"], "Damaged boot head")
        with archive.open("recovery.img") as recovery:
            require(recovery.read(len(boot)) == boot, "Boot and recovery heads differ")
    cores = check_head(boot)
    slot = boot[SLOT:SLOT+LIMIT]
    size = 8 + struct.unpack_from("<I", slot, 4)[0]
    require("loader.efi" in entries(slot[:size]) and slot[size:] == b"\xff"*(LIMIT-size), "Unexpected existing slot")
    require(handoff.stat().st_size <= LIMIT, "Mu payload too large")
    new = handoff.read_bytes()
    pieces = entries(new)
    require(set(pieces) == {"loader.efi", "usb"} and pieces["usb"] == b"1\0", "Expected a USB-only handoff")
    check_loader(pieces["loader.efi"])
    # Dry-run just the FD slot. Never emit a modified boot or recovery image.
    test_slot = new.ljust(LIMIT, b"\xff")
    end = 8 + struct.unpack_from("<I", test_slot, 4)[0]
    require(entries(test_slot[:end]) == pieces, "Mu handoff readback mismatch")
    return dict(cpu_ids=cores, soc="exynos990", handoff_bytes=end,
                slot_bytes=LIMIT, free_bytes=LIMIT-end, phone_tested=False, flashable=False)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("rom", type=Path, help="Local v2.0.0 fresh candidate ZIP")
    args.add_argument("handoff", type=Path, help="mu-loader.xnup from the z3s diagnostics")
    try:
        options = args.parse_args()
        print(json.dumps(validate(options.rom, options.handoff), indent=2))
    except (OSError, ValueError, KeyError, IndexError, struct.error, zipfile.BadZipFile) as e:
        args.exit(1, f"z3s Mu check failed. {e}\n")
