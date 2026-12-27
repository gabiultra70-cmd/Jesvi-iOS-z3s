#!/usr/bin/env python3
"""Check the real phone binaries, create RAM test payloads and verify their contents."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

from prepare import PIN, PROFILES, PORT, require


def entries(raw):
    magic, size = struct.unpack_from("<II", raw)
    require(magic == 0x50554e58 and size == len(raw) - 8, "invalid XNUP header")
    found = {}
    pos = 8
    while pos + 24 <= len(raw):
        name, length, reserved = struct.unpack_from("<16sII", raw, pos)
        pos += 24
        require(not reserved and pos + length <= len(raw), "invalid entry")
        name = name.rstrip(b"\0").decode("ascii")
        if not name:
            require(not length and pos == len(raw), "invalid end marker")
            return found
        require(name not in found, "duplicate entry")
        found[name] = raw[pos:pos+length]
        pos += (length + 15) & ~15
    raise ValueError("missing end marker")


def check_loader(raw):
    pe = struct.unpack_from("<I", raw, 60)[0]
    require(raw[:2] == b"MZ" and raw[pe:pe+4] == b"PE\0\0", "not a PE file")
    require(struct.unpack_from("<H", raw, pe+4)[0] == 0xaa64, "not ARM64")
    require(struct.unpack_from("<H", raw, pe+24+68)[0] == 10, "not an EFI application")
    require(b"z3s RAM diagnostic loader" in raw and b"z3s\0" in raw and b"c2s\0" not in raw,
            "not the z3s diagnostic loader")


def package(tree, kernel, root, out):
    boot = tree / "arch/arm64/boot"
    loader = boot / "loader.efi"
    check_loader(loader.read_bytes())
    mach = kernel.read_bytes()
    require(struct.unpack_from("<II", mach) == (0xfeedfacf, 0x0100000c), "not an ARM64 Mach-O kernel")
    require(b"z3s\0" in mach and b"Darwin Kernel Version" in mach, "board or kernel version missing")
    require(root.read_bytes()[32:36] == b"NXSB", "expected the open APFS RAM disk")
    out.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(loader, out / "loader.efi")
    shutil.copyfile(kernel, out / "mach.z3s")
    shutil.copyfile(root, out / "diagnostic.apfs")
    mk = [sys.executable, str(boot / "mkpayload.py")]
    handoff = out / "mu-loader.xnup"
    subprocess.run([*mk, "-o", str(handoff), "loader.efi=" + str(loader), "--usb"], check=True)
    require(handoff.stat().st_size <= 0x80000, "exceeds the Jesvi Mu handoff slot")
    require(entries(handoff.read_bytes()) == {"loader.efi": loader.read_bytes(), "usb": b"1\0"}, "Mu mismatch")
    for profile, args in PROFILES.items():
        dest = out / (profile + ".xnup")
        subprocess.run([*mk, "-o", str(dest), "kernel=" + str(kernel), "ramdisk=" + str(root),
                        "--cmdline", args], check=True)
        require(dest.stat().st_size <= 63 * 1024 * 1024, "USB payload too large")
        require(entries(dest.read_bytes()) == {"kernel": mach, "ramdisk": root.read_bytes(),
                                                "cmdline": args.encode() + b"\0"}, "USB payload mismatch")
    metadata = dict(arch="arm64", device="z3s", model="SM-G988B", upstream=PIN,
                    flashable=False, ios_included=False, profiles=PROFILES)
    (out / "manifest.json").write_text(json.dumps(metadata, indent=2) + "\n")
    shutil.copyfile(PORT / "KIT.txt", out / "READ-ME-FIRST.txt")
    lines = [hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name for f in sorted(out.iterdir())]
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tree", "kernel", "root", "out"):
        parser.add_argument(name, type=Path)
    package(**vars(parser.parse_args()))
