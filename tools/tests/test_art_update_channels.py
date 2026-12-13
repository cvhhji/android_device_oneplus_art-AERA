import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("art_update_catalog", Path(__file__).resolve().parents[1] / "publish_update_catalog.py")
catalog_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog_tool)


class UpdateChannelPublicationTests(unittest.TestCase):
    def check_mode(self, validation, channel):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = "a" * 40
            base = "https://github.com/cvhhji/android_device_oneplus_art-AERA/releases/download/test/"
            assets = [dict(name=name, digest="sha256:" + "b" * 64, size=32, browser_download_url=base + name)
                      for name in ("recovery.cpio", "recovery.cpio.sig")]
            publication = {"published": True, "repository": catalog_tool.REPOSITORY, "source_commit": source,
                           "tag": "test", "assets": assets, "publication_mode": "ota-validation" if validation else "formal",
                           "validation_round": 1 if validation else None}
            verification = {"source_commit": source, "image_zip_and_catalog_build_time": 100,
                            "sha256sums": {"recovery.cpio": {"sha256": "b" * 64, "bytes": 32}}}
            entry = {"filename": "recovery.cpio", "payload_type": "vendor_boot_recovery_cpio", "target_partition": "vendor_boot",
                     "sha256": "b" * 64, "size": 32, "build_time": 100, "fallback_url": base + "recovery.cpio",
                     "signature_fallback_url": base + "recovery.cpio.sig", "ota_url": "old", "signature_url": "old", "ota_parts": ["old"]}
            (root / "github-publication.json").write_text(json.dumps(publication))
            (root / "verification").mkdir()
            (root / "verification/artifact-verification.json").write_text(json.dumps(verification))
            for name in catalog_tool.NAMES:
                (root / name).write_text(json.dumps({"schema": 1, "devices": {"art": entry}}))
            release = {"draft": False, "prerelease": validation, "target_commitish": source, "assets": assets}
            with patch.object(catalog_tool, "gh_api", return_value=release):
                return catalog_tool.prepare(root, channel)

    def test_ota_validation_only_produces_a_nightly_update(self):
        result = self.check_mode(True, "nightly")
        self.assertEqual(set(result), {"catalog-nightly.json"})
        entry = json.loads(result["catalog-nightly.json"])["devices"]["art"]
        self.assertEqual(entry["ota_url"], "old")
        self.assertEqual(entry["signature_url"], "old")
        self.assertEqual(entry["ota_parts"], ["old"])

    def test_ota_validation_cannot_promote_the_stable_channel(self):
        with self.assertRaises(ValueError):
            self.check_mode(True, "both")

    def test_formal_release_updates_both_channels(self):
        self.assertEqual(set(self.check_mode(False, "both")), set(catalog_tool.NAMES))

    def test_new_stable_release_preserves_the_existing_nightly_channel(self):
        selected = {"catalog.json": b"new stable"}
        previous = {"catalog.json": b"old stable", "catalog-nightly.json": b"old nightly"}
        self.assertEqual(catalog_tool.channel_files(selected, previous),
                         {"catalog.json": b"new stable", "catalog-nightly.json": b"old nightly"})

    def test_nightly_release_preserves_the_stable_channel(self):
        selected = {"catalog-nightly.json": b"new nightly"}
        previous = {"catalog.json": b"old stable", "catalog-nightly.json": b"old nightly"}
        self.assertEqual(catalog_tool.channel_files(selected, previous),
                         {"catalog.json": b"old stable", "catalog-nightly.json": b"new nightly"})


if __name__ == "__main__":
    unittest.main()
