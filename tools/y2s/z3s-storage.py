#!/usr/bin/env python3
"""Read only the boot, recovery, super and userdata geometry in a Jesvi loader log."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

PROFILE = Path(__file__).resolve().parents[2] / "devices/exynos990/z3s/device.json"
PARTS = ("boot", "recovery", "super", "userdata")
LIMIT = 16 * 1024 * 1024


def read_log(path):
    if path.stat().st_size > LIMIT:
        raise ValueError("Unexpected log size")
    return path.read_bytes().decode("latin1").replace("\0", "")


def lastlog():
    def run(*cmd):
        p = subprocess.run(["fastboot", *cmd], capture_output=True, timeout=30)
        if p.returncode:
            raise ValueError("The loader could not supply " + cmd[0])
        return (p.stdout + p.stderr).decode("ascii", "replace")
    if len(re.findall(r"(?m)^\S+[ \t]+fastboot\s*$", run("devices"))) != 1:
        raise ValueError("Connect just the S20 Ultra in Jesvi Log access (USB)")
    if not re.search(r"\bproduct:\s*xnuloader\b", run("getvar", "product")):
        raise ValueError("Expected the Jesvi USB loader")
    if not re.search(r"\bscreen:\s*1440 3200 5760\b", run("getvar", "screen")):
        raise ValueError("Unexpected display geometry")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "loader.log"
        run("oem", "lastlog")
        run("get_staged", str(path))
        return read_log(path)


def survey(log):
    expected = json.loads(PROFILE.read_text(encoding="utf-8"))["partitions"]
    out = {}
    pattern = r"ufs: part (boot|recovery|super|userdata): lba (\d+)\.\.(\d+), (\d+) KB\b"
    for name, first, last, kib in re.findall(pattern, log):
        start, end, size = int(first), int(last), int(kib) * 1024
        if name in out or start <= 0 or end < start or size != expected[name]:
            raise ValueError(f"{name} is duplicated or differs from the z3s profile")
        block, remainder = divmod(size, end-start+1)
        if remainder or block not in (512, 4096):
            raise ValueError(f"Inconsistent sector size for {name}")
        out[name] = dict(start_lba=start, end_lba_inclusive=end, bytes=size, block_bytes=block)
    missing = [k for k in PARTS if k not in out]
    if missing:
        raise ValueError("Boot log is missing the loader survey of " + ", ".join(missing))
    # Do not infer the physical unit from the order the EFI handles were enumerated.
    # This is observational data only. It must not be used as an installer profile.
    return dict(partitions=out, units_confirmed=False, flashable=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--log", type=Path, help="Local full loader log")
    source.add_argument("--usb", action="store_true", help="Read last boot log over Jesvi USB log access")
    args = parser.parse_args()
    try:
        print(json.dumps(survey(lastlog() if args.usb else read_log(args.log)), indent=2))
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Storage check incomplete. {exc}\n")
