import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from art_audio_runtime_config import CONFIGS, ROOTS, validate


class AudioConfigurationScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2]
        cls.before = subprocess.check_output(["git", "-C", str(root), "show", "947dfdc5a496f365563fb3edf5c10ebcba904af0:recovery/root/vendor/etc/aera-runtime.json"])
        cls.after = (root / "recovery/root/vendor/etc/aera-runtime.json").read_bytes()

    def test_actual_validated_audio_change_is_accepted(self):
        report = validate(self.before, self.after)
        self.assertEqual(set(report["added_plugin_roots"]), ROOTS)
        self.assertEqual(set(report["added_odm_configs"]), CONFIGS)

    def test_unrelated_firmware_binding_is_rejected(self):
        config = json.loads(self.after)
        config["phases"]["firmware"]["bindings"][0]["to"] = "/data"
        with self.assertRaises(ValueError):
            validate(self.before, json.dumps(config).encode())

    def test_missing_plugin_and_extra_target_are_rejected(self):
        config = json.loads(self.after)
        phase = config["phases"]["post-decrypt"]
        cases = []
        missing = copy.deepcopy(config)
        missing["phases"]["post-decrypt"]["elf_roots"] = [entry for entry in phase["elf_roots"] if entry.get("path") != "lib64/libopluspal.so"]
        cases.append(missing)
        extra = copy.deepcopy(config)
        extra["phases"]["post-decrypt"]["allowed_targets"].append("/data")
        cases.append(extra)
        for case in cases:
            with self.subTest(config=cases.index(case)), self.assertRaises(ValueError):
                validate(self.before, json.dumps(case).encode())

    def test_duplicate_or_reordered_native_roots_are_rejected(self):
        config = json.loads(self.after)
        roots = config["phases"]["post-decrypt"]["elf_roots"]
        roots.reverse()
        with self.assertRaises(ValueError):
            validate(self.before, json.dumps(config).encode())
        roots.reverse()
        roots.append(roots[0])
        with self.assertRaises(ValueError):
            validate(self.before, json.dumps(config).encode())


if __name__ == "__main__":
    unittest.main()
