from pathlib import Path
import struct
import sys
import unittest


TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import art_vendor_boot as image


class VendorBootTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.components = TOOLS.parent / "prebuilt/vendor_boot"
        cls.manifest, cls.blobs = image.load_components(cls.components)
        cls.ramdisk = b"\x02\x21\x4c\x18" + b"AERA test ramdisk" * 64
        cls.raw, cls.report = image.pack(cls.components, cls.ramdisk)

    def test_preserves_all_boot_components_and_table_identity(self):
        self.assertEqual(len(self.raw), 100663296)
        self.assertTrue(all(self.report["checks"].values()))
        count = struct.unpack_from("<I", self.raw, 2116)[0]
        self.assertEqual(count, 3)
        ramdisk_size = struct.unpack_from("<I", self.raw, 24)[0]
        dtb_size = struct.unpack_from("<I", self.raw, 2100)[0]
        table_offset = image.align(image.align(4096 + ramdisk_size, 4096) + dtb_size, 4096)
        for index, expected in enumerate(self.manifest["fragments"]):
            table = self.raw[table_offset + index * 108:table_offset + (index + 1) * 108]
            self.assertEqual(table[8:], bytes.fromhex(expected["entry"])[8:])

    def test_bootconfig_starts_on_a_separate_page(self):
        parsed = image.parse(self.raw)
        self.assertEqual(parsed["bootconfig"], self.blobs["bootconfig.bin"])
        self.assertNotIn(b"slot_suffix", parsed["bootconfig"])
        self.assertIn(b"androidboot.hardware=qcom", parsed["bootconfig"])

    def test_rejects_ramdisk_overflow(self):
        with self.assertRaisesRegex(ValueError, "exceeds its stock-preserving budget"):
            image.pack(self.components, self.ramdisk + bytes(100663296))

    def test_rejects_truncated_and_wrong_type_images(self):
        for payload in (b"ANDROID!" + bytes(4096), self.raw[:2128], self.raw[:-100000000]):
            with self.assertRaises(ValueError):
                image.parse(payload)

    def test_rejects_bootconfig_overlapping_vbmeta(self):
        broken = bytearray(self.raw)
        struct.pack_into("<I", broken, 2124, 16384)
        with self.assertRaisesRegex(ValueError, "overlapping AVB"):
            image.parse(broken)

    def test_preserves_vbmeta_without_claiming_oem_resigning(self):
        self.assertFalse(self.report["oem_resigned"])
        self.assertFalse(self.report["oem_hash_matches_modified_image"])
        self.assertEqual(self.report["vbmeta_sha256"], self.manifest["files"]["vbmeta.bin"]["sha256"])


if __name__ == "__main__":
    unittest.main()
