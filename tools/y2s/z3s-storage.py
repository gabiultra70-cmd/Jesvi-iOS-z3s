#!/usr/bin/env python3
"""Report storage and display evidence from a local Jesvi v2 boot log without exposing the log."""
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
        target = [] if cmd[0] == "devices" else ["-s", "xnuloader"]
        p = subprocess.run(["fastboot", *target, *cmd], capture_output=True, timeout=30)
        if p.returncode:
            raise ValueError("The loader could not supply " + cmd[0])
        return (p.stdout + p.stderr).decode("ascii", "replace")
    if re.findall(r"(?m)^(\S+)[ \t]+fastboot\s*$", run("devices")) != ["xnuloader"]:
        raise ValueError("Connect just the S20 Ultra in Jesvi Log access (USB)")
    if not re.search(r"\bproduct:\s*xnuloader\b", run("getvar", "product")):
        raise ValueError("Expected the Jesvi USB loader")
    if not re.search(r"\bscreen:\s*1440 3200 5760\b", run("getvar", "screen")):
        raise ValueError("Unexpected display geometry")
    with tempfile.TemporaryDirectory() as tmp:
        # A returned kernel stages its full log in RAM. Asking for lastlog first can
        # replace that copy and can fail if the UFS driver did not save it to disk.
        if re.search(r"\bresult:\s*returned\b", run("getvar", "result")):
            current = Path(tmp) / "returned.log"
            try:
                run("get_staged", str(current))
                data = read_log(current)
            except (ValueError, OSError):
                data = ""
            if "ufs: part " in data:
                return data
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
    if any(out[a]["end_lba_inclusive"] >= out[b]["start_lba"] for a,b in zip(PARTS, PARTS[1:])):
        raise ValueError("Unexpected z3s partition order or overlapping ranges")
    if len({part["block_bytes"] for part in out.values()}) != 1:
        raise ValueError("Mixed block sizes in z3s partition ranges")

    # Match the UEFI unit to the native LUN by the explicit GPT cross-check.
    # Never infer the unit from the order of the EFI handles.
    units = re.findall(r"ufs: unit (\d+): media \d+, (\d+) blocks of (\d+) ", log)
    counts = re.findall(r"ufs: (\d+) raw units, \d+ partitions", log)
    complete = counts == [str(len(units))] and len({u for u, _, _ in units}) == len(units)
    possible = {u for u,n,b in units if all(p["block_bytes"] == int(b)
                and p["end_lba_inclusive"] < int(n) for p in out.values())}
    confirmed = False
    data = out["userdata"]
    if complete and len(possible) == 1:
        unit = possible.pop()
        valid = re.search(rf"ufs: unit {unit}: GPT header crc right \([0-9a-f]+\), table of \d+ entries crc right ", log)
        same = f"ufs: native: unit{unit} is LUN 0: its GPT header read both ways is the same" in log
        bounds = f'ufs: native: writes allowed into LUN 0, blocks {data["start_lba"]}..{data["end_lba_inclusive"]} '
        confirmed = bool(valid and same and bounds in log and "crc WRONG" not in log)

    report = dict(partitions=out, userdata_lun=0 if confirmed else None, flashable=False)
    gpu = re.search(r"mali: Mali-G77 GPU_ID (0x[0-9a-f]+), shader cores (0x[0-9a-f]+) \((\d+)\)", log)
    if gpu:
        if bin(int(gpu[2], 16)).count("1") != int(gpu[3]):
            raise ValueError("Inconsistent Mali shader core count")
        report["mali_g77"] = dict(id=gpu[1], shader_cores=int(gpu[3]))
    display = re.search(r"fb: dpu: as found: .*?IDMA0 enable \S+ size (0x[0-9a-f]+) base (0x[0-9a-f]+)", log)
    if display:
        size = int(display[1], 16)
        report["display"] = dict(width=size & 0xffff, height=size >> 16, base=display[2])
    panel = re.search(r"fb: bl: panel as found: .*? ID 04 = ([0-9a-f]{2} [0-9a-f]{2} [0-9a-f]{2}) ", log)
    if panel:
        report["panel_id"] = panel[1]
    return report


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
