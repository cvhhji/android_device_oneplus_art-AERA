from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class VendorRamdiskCompressionTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("make"), "GNU Make is required")
    def test_fragment_recipe_uses_the_target_specific_packer(self):
        build = Path(__file__).resolve().parents[2] / "tools/patch_art_core.py"
        source = build.read_text(encoding="utf-8")
        self.assertIn("$$(MKBOOTFS) -d $(TARGET_OUT) $(2)", source)
        makefile = """MKBOOTFS := native
TARGET_OUT := system
COMPRESSION_COMMAND := cat
define build-vendor-ramdisk-fragment-target
$(1):
	@echo $$(MKBOOTFS) -d $(TARGET_OUT) $(2) | $(COMPRESSION_COMMAND) > $$@
endef
$(eval $(call build-vendor-ramdisk-fragment-target,recovery.out,recovery/root))
recovery.out: MKBOOTFS := compressed
.PHONY: all
all: recovery.out
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "Makefile").write_text(makefile, encoding="utf-8")
            subprocess.run(["make", "--no-print-directory", "all"], cwd=path, check=True, capture_output=True)
            self.assertEqual((path / "recovery.out").read_text().strip(), "compressed -d system recovery/root")


if __name__ == "__main__":
    unittest.main()
