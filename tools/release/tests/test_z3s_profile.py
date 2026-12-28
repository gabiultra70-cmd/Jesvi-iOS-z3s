import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manage import ROOT, profile
from targets import bootline
from twrp_package import device_config
from z3s_profile import validate


class S20UltraTests(unittest.TestCase):
    def setUp(self):
        self.device = profile("z3s")
        self.hardware = json.loads((ROOT / "devices/exynos990/z3s/hardware.json").read_text())

    def test_sizes_and_installer_identity(self):
        expected = dict(boot=61865984, recovery=69009408, super=9437184000, userdata=116253523968)
        for action in ("install", "restore"):
            for writes in (False, True):
                config = device_config(self.device, action, "fresh" if action == "install" else "restore", writes)
                self.assertEqual(config["models"], ["SM-G988B"])
                self.assertEqual(config["products"], ["z3s"])
                self.assertEqual({k:config["partitions"][k] for k in expected}, expected)
                self.assertEqual(config["allow_writes"], writes)
                self.assertLess(config["system_max_bytes"], config["partitions"]["super"])
                self.assertEqual(config["stash_offset"], 9435086848)
        self.assertFalse(self.device["installer_validated"])

    def test_note20_target_inheritance_rejected(self):
        for key, value in {
            "TARGET_HAS_SPEN":"true", "TARGET_DISPLAY_RESOLUTION":"1440x3088",
            "TARGET_PANEL":"s6e3hac", "TARGET_CAMERA":"HM1 Note20", "TARGET_PARENT_DIRS":"c2s",
            "TARGET_ASSERT_MODEL":"SM-N986B", "TARGET_PACKAGE_NAME":"c2s",
            "TARGET_BOOTARGS":"fbwidth=1080 fbheight=2400 board=c2s",
        }.items():
            with self.subTest(key=key):
                altered = copy.deepcopy(self.device)
                altered["target"][key] = value
                with self.assertRaises(ValueError):
                    validate(altered, self.hardware)

    def test_partition_and_observation_mismatch_rejected(self):
        for name in ("boot", "recovery", "super", "userdata"):
            altered = copy.deepcopy(self.device)
            altered["partitions"][name] += 4096
            with self.subTest(partition=name), self.assertRaises(ValueError):
                validate(altered, self.hardware)
        for change in ({"first":3129344,"last":62473215}, {"first":1,"last":2}):
            altered = copy.deepcopy(self.hardware)
            altered["partition_ranges"]["userdata"] = change
            with self.assertRaises(ValueError):
                validate(self.device, altered)

    def test_active_bootline_does_not_enable_note_peripherals(self):
        words = bootline(self.device["target"]).split()
        for prefix in ("pen=", "spen=", "cam=", "cam_s20", "laser=", "haptic=", "shub=", "torch="):
            self.assertFalse([w for w in words if w.startswith(prefix)], prefix)
        self.assertIn("fb_mode=2", words)
        self.assertEqual(self.hardware["display"]["default_refresh_hz"], 60)

    def test_other_board_is_unchanged(self):
        validate(profile("y2s"))
