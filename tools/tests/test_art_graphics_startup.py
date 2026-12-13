import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.name == "posix", "POSIX shell and symlinks are required")
class GraphicsStartupTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="aera-graphics-startup-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.bin = self.root / "system/bin"
        self.bin.mkdir(parents=True)
        self.vendor = self.root / "vendor"
        self.abi = self.vendor / "art-abi/lib64"
        self.gpu = self.vendor / "aera-art-gpu/lib64"
        self.abi.mkdir(parents=True)
        self.gpu.mkdir(parents=True)
        (self.vendor / "etc/display").mkdir(parents=True)
        (self.vendor / "etc/display/formats.json").write_text("{}")
        (self.gpu / "libllvm-qgl.so").write_bytes(b"compiler")
        self.properties = self.root / "properties"
        self.shim("aera-runtime-stage", "exit 0\n")
        self.shim("service", "printf ': found\\n'\n")
        self.shim("sleep", "exit 0\n")
        self.shim("setprop", 'printf "%s=%s\\n" "$1" "$2" >>"$TEST_PROPERTIES"\n')
        source = Path(__file__).resolve().parents[2] / "recovery/root/system/bin/aera-art-graphics"
        script = source.read_text(encoding="utf-8")
        script = script.replace("/system/bin/", self.bin.as_posix() + "/")
        script = script.replace("/vendor/", self.vendor.as_posix() + "/")
        script = script.replace("PATH=/system/bin:/sbin", "PATH=" + self.bin.as_posix() + ":/usr/bin:/bin")
        self.script = self.root / "graphics.sh"
        self.script.write_text(script)

    def shim(self, name, content):
        path = self.bin / name
        path.write_text("#!/bin/sh\nset -eu\n" + content)
        path.chmod(0o755)

    def run_graphics(self):
        environment = os.environ.copy()
        environment["TEST_PROPERTIES"] = str(self.properties)
        return subprocess.run(["/bin/sh", str(self.script)], env=environment, capture_output=True, text=True)

    def install_abi(self):
        for name in ("libnativewindow.so", "libui.so"):
            (self.abi / name).write_bytes(b"ABI")

    def test_abi_expanded_after_platform_is_visible_before_graphics_ready(self):
        self.install_abi()
        self.assertEqual(self.run_graphics().returncode, 0)
        for name in ("libnativewindow.so", "libui.so"):
            self.assertTrue((self.gpu / name).is_symlink())
            self.assertEqual((self.gpu / name).resolve(), self.abi / name)
        self.assertEqual(self.properties.read_text().splitlines(), [
            "vendor.aera.art.graphics_ready=0",
            "vendor.aera.art.graphics_staged=1",
            "vendor.aera.art.graphics_ready=1",
        ])
        self.assertEqual(self.run_graphics().returncode, 0)

    def test_missing_mandatory_abi_cannot_mark_graphics_ready(self):
        self.assertNotEqual(self.run_graphics().returncode, 0)
        self.assertEqual(self.properties.read_text().splitlines(), ["vendor.aera.art.graphics_ready=0"])
        self.install_abi()
        self.assertEqual(self.run_graphics().returncode, 0)

    def test_allocator_failure_cannot_mark_graphics_ready(self):
        self.install_abi()
        self.shim("service", "exit 1\n")
        self.assertNotEqual(self.run_graphics().returncode, 0)
        self.assertNotIn("vendor.aera.art.graphics_ready=1", self.properties.read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
