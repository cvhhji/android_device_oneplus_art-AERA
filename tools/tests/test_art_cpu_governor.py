from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from art_cpu_governor_config import validate, WRITES


class GovernorConfigurationScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2]
        cls.before = subprocess.check_output(["git", "-C", str(root), "show", "947dfdc5a496f365563fb3edf5c10ebcba904af0:recovery/root/init.recovery.qcom.rc"])
        cls.current = (root / "recovery/root/init.recovery.qcom.rc").read_bytes()
        cls.after = cls.before.replace(b"\non init\n", b"\non init\n" + WRITES, 1)

    def test_current_native_tree_keeps_all_validated_walt_defaults(self):
        self.assertIn(b"\non init\n" + WRITES, self.current)
        self.assertEqual(self.current.count(b"scaling_governor"), 3)

    def test_only_validated_walt_defaults_are_accepted(self):
        result = validate(self.before, self.after)
        self.assertEqual(result["governor"], "walt")
        self.assertEqual(result["policies"], [0, 3, 6])

    def test_frequency_and_service_changes_are_rejected(self):
        for suffix in (b"    write /sys/devices/system/cpu/cpufreq/policy6/scaling_min_freq 4000000\n", b"    start unrelated-service\n"):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                validate(self.before, self.after + suffix)

    def test_other_governors_are_rejected(self):
        with self.assertRaises(ValueError):
            validate(self.before, self.after.replace(b" walt\n", b" performance\n"))


if __name__ == "__main__":
    unittest.main()
