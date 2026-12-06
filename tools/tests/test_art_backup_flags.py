from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from art_backup_flags_config import validate


class BackupFlagsScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2]
        cls.before = subprocess.check_output(["git", "-C", str(root), "show", "947dfdc5a496f365563fb3edf5c10ebcba904af0:recovery/root/system/etc/twrp.flags"])
        cls.after = (root / "recovery/root/system/etc/twrp.flags").read_bytes()

    def test_native_partition_fields_are_complete(self):
        validate(self.before, self.after)
        entries = {row.split()[0]: row.split(maxsplit=3)[1:] for row in self.after.decode().splitlines()}
        self.assertEqual(entries["/vendor_boot"][:2], ["emmc", "/dev/block/by-name/vendor_boot"])
        self.assertIn('display="Vendor Boot"', entries["/vendor_boot"][2])

    def test_partition_redirection_is_rejected(self):
        with self.assertRaises(ValueError):
            validate(self.before, self.after.replace(b"by-name/vendor_boot ", b"by-name/boot "))

    def test_flag_or_extra_partition_changes_are_rejected(self):
        for data in (self.after.replace(b"backup=1", b"backup=0"), self.after + b"/persist ext4 /dev/block/by-name/persist flags=backup=1\n"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                validate(self.before, data)


if __name__ == "__main__":
    unittest.main()
