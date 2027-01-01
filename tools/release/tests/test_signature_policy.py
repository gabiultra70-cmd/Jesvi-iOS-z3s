import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/release"))
import signature_policy


class SignaturePolicyTests(unittest.TestCase):
    def test_current_amfi_stand_in_is_blocked(self):
        source = (ROOT / "xnu/files/bsd/kern/kern_minimac.c").read_text(encoding="utf-8")
        issues = signature_policy.inspect_source(source)
        self.assertTrue(any("CS_SIGNED" in issue for issue in issues))
        self.assertTrue(any("dyld policy" in issue for issue in issues))
        self.assertTrue(any("enforcement as disabled" in issue for issue in issues))

    def test_unknown_policy_fails_closed(self):
        issues = signature_policy.inspect_source("/* no recognized verifier */\n")
        self.assertEqual(len(issues), 1)
        self.assertIn("manual security review is required", issues[0])

    def test_missing_policy_source_fails_closed(self):
        issues = signature_policy.blockers(Path("this-path-does-not-exist"))
        self.assertEqual(len(issues), 1)
        self.assertIn("cannot inspect", issues[0])


if __name__ == "__main__":
    unittest.main()
