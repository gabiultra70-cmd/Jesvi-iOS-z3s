#!/usr/bin/env python3
"""Read-only local check for the exact iPhone 11 IPSW used by this port."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import zipfile

from prepare import require

# https://ipsw.me/download/iPhone12%2C1/24B119/
PRODUCT = "iPhone12,1"
BUILD = "24B119"
VERSION = "27.2"
FILENAME = f"{PRODUCT}_{VERSION}_{BUILD}_Restore.ipsw"
SIZE = 10_977_446_442
SHA256 = "35cb92a648aa7ed8fa1c609f4f900bc6e51e339f4b7c2e3b66ecc39f5f23906a"


def read_plist(archive, name):
    item = archive.getinfo(name)
    require(item.file_size <= 32 << 20, "Oversized " + name)
    return plistlib.loads(archive.read(item))


def inspect(archive):
    names = archive.namelist()
    require(len(names) == len(set(names)), "Duplicate IPSW members")
    manifest = read_plist(archive, "BuildManifest.plist")
    require(manifest["ProductVersion"] == VERSION and manifest["ProductBuildVersion"] == BUILD,
            "This port needs iOS 27.2 build 24B119")
    require(PRODUCT in manifest["SupportedProductTypes"], "This port needs iPhone 11 firmware")
    identities = [i for i in manifest["BuildIdentities"] if i["Info"]["DeviceClass"].lower() == "n104ap"]
    require(identities, "Missing iPhone 11 board identity")
    images = {}
    for identity in identities:
        for key, entry in identity["Manifest"].items():
            path = entry.get("Info", {}).get("Path", "")
            if not (path.endswith((".dmg", ".dmg.aea")) or key == "DeviceTree"):
                continue
            if path not in images:
                item = archive.getinfo(path)
                with archive.open(item) as src:
                    magic = src.read(4)
                require(len(magic) == 4, "Truncated IPSW member")
                images[path] = dict(components=[], bytes=item.file_size, aea=magic == b"AEA1")
            if key not in images[path]["components"]:
                images[path]["components"].append(key)
    require(any("OS" in i["components"] for i in images.values()), "Missing OS image")
    require(any("DeviceTree" in i["components"] for i in images.values()), "Missing device tree")
    return dict(product=PRODUCT, version=VERSION, build=BUILD, board="n104ap", images=images)


def verify(path):
    require(not path.name.lower().endswith(".part"), "Wait for Firefox to finish")
    with path.open("rb") as src:
        require(src.seek(0, 2) == SIZE, f"IPSW incomplete or incorrect size. Expected {SIZE:,} bytes")
        src.seek(0)
        digest = hashlib.file_digest(src, "sha256").hexdigest()
        require(digest == SHA256, "Incorrect iPhone 11 firmware SHA-256")
        src.seek(0)
        with zipfile.ZipFile(src) as archive:
            report = inspect(archive)
    return dict(**report, bytes=SIZE, sha256=digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipsw", type=Path, nargs="?", default=Path.home() / "Downloads" / FILENAME)
    try:
        print(json.dumps(verify(parser.parse_args().ipsw), indent=2))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, plistlib.InvalidFileException) as e:
        parser.exit(1, f"IPSW check failed. {e}\n")
