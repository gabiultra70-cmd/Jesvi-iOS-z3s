"""Small offline fixtures. No Apple files, phone logs, or USB device required."""
import io
import json
from pathlib import Path
import plistlib
import runpy
import sys
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ports/darwin27"))
from firmware import inspect
from package import entries

storage = runpy.run_path(str(ROOT / "tools/y2s/z3s-storage.py"))


def sample(product="iPhone12,1", build="24B119", board="n104ap", version="27.2"):
    data = io.BytesIO()
    components = {"OS": {"Info": {"Path": "os.dmg.aea"}},
                  "DeviceTree": {"Info": {"Path": "tree.im4p"}}}
    identity = {"Info": {"DeviceClass": board}, "Manifest": components}
    manifest = dict(ProductVersion=version, ProductBuildVersion=build,
                    SupportedProductTypes=[product], BuildIdentities=[identity])
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("BuildManifest.plist", plistlib.dumps(manifest))
        z.writestr("os.dmg.aea", b"AEA1")
        z.writestr("tree.im4p", b"tree")
    return zipfile.ZipFile(data)


def log_fixture(block):
    sizes = json.loads(storage["PROFILE"].read_text())["partitions"]
    first = 8192
    lines = []
    for part in storage["PARTS"]:
        size = sizes[part]
        end = first + size//block - 1
        lines.append(f"ufs: part {part}: lba {first}..{end}, {size//1024} KB\n")
        first = end + 1
    return "".join(lines)


class PortChecks(unittest.TestCase):
    def test_device_and_encrypted_container(self):
        with sample() as z:
            result = inspect(z)
        self.assertTrue(result["images"]["os.dmg.aea"]["aea"])
        self.assertFalse(result["images"]["tree.im4p"]["aea"])
        for value in (dict(board="n841ap"), dict(product="iPhone12,3"),
                      dict(version="27.1"), dict(build="24A000")):
            with self.subTest(value), sample(**value) as z, self.assertRaises(ValueError):
                inspect(z)

    def test_incomplete_mu_slot(self):
        with self.assertRaises(ValueError):
            entries(b"XNUP" + (8).to_bytes(4, "little") + b"\0"*8)

    def test_storage(self):
        for block in (512, 4096):
            log = log_fixture(block)
            result = storage["survey"](log)
            self.assertEqual(result["partitions"]["boot"]["block_bytes"], block)
            self.assertFalse(result["flashable"])
            for bad in (log+log, log.replace("boot", "missing"), log.replace("8192..", "8193.."),
                        log.replace(" KB", " B")):
                with self.assertRaises(ValueError):
                    storage["survey"](bad)

    def test_verify_native_storage(self):
        log = log_fixture(4096)
        p = storage["survey"](log)["partitions"]["userdata"]
        start, end = p["start_lba"], p["end_lba_inclusive"]
        log += (f"ufs: unit 5: media 1, {end+1} blocks of 4096 (test)\n"
                "ufs: 1 raw units, 4 partitions\n"
                "ufs: unit 5: GPT header crc right (abcd), table of 128 entries crc right (abcd)\n"
                "ufs: native: unit5 is LUN 0: its GPT header read both ways is the same\n"
                f"ufs: native: writes allowed into LUN 0, blocks {start}..{end} (test)\n")
        self.assertEqual(storage["survey"](log)["userdata_lun"], 0)
        for bad in (log.replace("unit5", "unit0"), log.replace("crc right", "crc WRONG"),
                    log.replace("1 raw", "2 raw"), log.replace("allowed", "refused")):
            self.assertIsNone(storage["survey"](bad)["userdata_lun"])

    def test_only_read_jesvi_log(self):
        calls = []
        staged = True

        def fake(cmd, **kwargs):
            if cmd[1] == "-s":
                self.assertEqual(cmd[2], "xnuloader")
                cmd = [cmd[0], *cmd[3:]]
            calls.append(cmd[1:] if cmd[1] != "get_staged" else cmd[1:2])
            replies = {"devices": b"xnuloader\tfastboot\n", "product": b"product: xnuloader\n",
                       "result": b"result: returned 12000 0\n" if staged else b"result: none\n",
                       "screen": b"screen: 1440 3200 5760\n"}
            if cmd[1] == "get_staged":
                Path(cmd[2]).write_text(log_fixture(4096))
            return type("Response", (), dict(returncode=0, stdout=replies.get(cmd[-1], b""), stderr=b""))

        with patch("subprocess.run", side_effect=fake):
            for staged in (True, False):
                calls.clear()
                storage["survey"](storage["lastlog"]())
                sequence = [["devices"], ["getvar", "product"], ["getvar", "screen"], ["getvar", "result"]]
                if not staged:
                    sequence.append(["oem", "lastlog"])
                self.assertEqual(calls, sequence + [["get_staged"]])


if __name__ == "__main__":
    unittest.main()
