"""Keep the measured S20 Ultra identity and geometry through the existing packager."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def validate(device, hardware=None):
    if device["id"] != "z3s":
        return
    if hardware is None:
        hardware = json.loads((ROOT / "devices/exynos990/z3s/hardware.json").read_text())
    target = device["target"]
    def require(ok, field):
        if not ok:
            raise ValueError(f"z3s hardware mismatch: {field}")

    require(hardware["schema"] == 1 and hardware["device"] == "z3s"
            and hardware["model"] == "SM-G988B", "observation identity")
    require(device["models"] == ["SM-G988B"] and device["recovery_products"] == ["z3s"],
            "installer identity")
    display = hardware["display"]
    expected = {
        "TARGET_CODENAME": "z3s", "TARGET_PACKAGE_NAME": "z3s",
        "TARGET_ASSERT_MODEL": "SM-G988B", "TARGET_RECOVERY_PRODUCTS": "z3s",
        "TARGET_BOARD_CONF": "common/devices/z3s.conf",
        "TARGET_RAM_GB": str(hardware["ram_gb"]), "TARGET_STORAGE_GB": str(hardware["storage_gb"]),
        "TARGET_DISPLAY_RESOLUTION": f'{display["native_width"]}x{display["native_height"]}',
        "TARGET_DISPLAY_CUTOUT": "center", "TARGET_PANEL": display["panel"],
        "TARGET_HAS_SPEN": "false", "TARGET_CAMERA": "",
    }
    for key, value in expected.items():
        require(target.get(key) == value, key)
    # Check the final inherited target. Never change strings in unrelated devices.
    forbidden = re.compile(r'\bc2s\b|\bSM-N986B\b|Note\s*20|1440x3088|1080x2316|\bs6e3hac\b', re.I)
    require(not any(forbidden.search(str(v)) for v in target.values()), "Note20 target settings")
    require(hardware["spen"] is False and hardware["camera_profile"] is None
            and hardware["laser_af_profile"] is None, "unqualified pen/camera profile")
    block = hardware["partition_block_bytes"]
    require(type(block) is int and block == 4096, "block size")
    previous = 0
    for name in ("boot", "recovery", "super", "userdata"):
        start, end = (hardware["partition_ranges"][name][k] for k in ("first", "last"))
        require(type(start) is int and type(end) is int and previous < start <= end,
                name + " range")
        require((end-start+1) * block == device["partitions"][name], name + " size")
        previous = end
    # The current installer uses by-name block devices and verifies their sizes.
    # These physical observations do not replace the inherited Android LP map.
    require(int(target["TARGET_SUPER_PARTITION_SIZE"]) == device["partitions"]["super"], "super size")
    require("c2s" not in target["TARGET_PARENT_DIRS"].split(), "target inheritance")
