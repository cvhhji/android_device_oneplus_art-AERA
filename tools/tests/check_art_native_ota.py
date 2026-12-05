import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import art_vendor_boot
from art_ota_metadata import sign


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("signing_directory", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[2]
    cases = []
    with tempfile.TemporaryDirectory(prefix="aera-native-ota-") as work:
        root = Path(work)
        def compress(data):
            return subprocess.run(["lz4", "-l", "-c"], input=data, capture_output=True, check=True).stdout
        old_payload = compress(b"070701" + b"old-test-recovery" * 64)
        payload = compress(b"070701" + b"new-test-recovery" * 97)
        current, _ = art_vendor_boot.pack(repo / "prebuilt/vendor_boot", old_payload)
        source = root / "current.img"
        source.write_bytes(current)
        cpio = root / "recovery.cpio"
        sidecar = root / "recovery.cpio.sig"
        cpio.write_bytes(payload)
        metadata = sign(payload, 1796500000, args.signing_directory)
        sidecar.write_text(json.dumps(metadata))
        def run(name, parameters, success):
            result = subprocess.run([str(args.binary), *map(str, parameters)], capture_output=True, text=True)
            if (result.returncode == 0) != success:
                raise AssertionError(name + ": " + result.stdout + result.stderr)
            cases.append({"name": name, "passed": True})
            return result
        run("authenticated payload", ["--verify", cpio, sidecar, "1796500000"], True)
        run("wrong expected build", ["--verify", cpio, sidecar, "1796500001"], False)
        for variant in range(2):
            original = bytearray(current)
            if variant:
                disk_size = struct.unpack_from("<I", original, 24)[0]
                dtb_start = art_vendor_boot.align(4096 + disk_size, 4096)
                original[dtb_start] ^= 0x55
                parsed = art_vendor_boot.parse(original)
                first = next(entry for entry in parsed["fragments"] if entry["type"] != 2)
                offset = struct.unpack_from("<I", first["entry"], 4)[0]
                original[4096 + offset] ^= 0x66
                table_start = art_vendor_boot.align(dtb_start + len(parsed["dtb"]), 4096)
                table_size = struct.unpack_from("<I", original, 2112)[0]
                bootconfig_start = art_vendor_boot.align(table_start + table_size, 4096)
                assert parsed["bootconfig"]
                original[bootconfig_start] ^= 0x20
                metadata_start = struct.unpack_from(">Q", original, len(original) - 44)[0]
                original[metadata_start + 128] ^= 0x33
            source.write_bytes(original)
            output = root / f"repacked-{variant}.img"
            run(f"current firmware layout {variant}", ["--repack", source, cpio, sidecar, output], True)
            before = art_vendor_boot.parse(bytes(original))
            after = art_vendor_boot.parse(output.read_bytes())
            assert all(before[field] == after[field] for field in ("dtb", "bootconfig", "vbmeta"))
            for previous, updated in zip(before["fragments"], after["fragments"], strict=True):
                assert previous["entry"][8:] == updated["entry"][8:]
                assert updated["data"] == (payload if previous["type"] == 2 else previous["data"])
            run("existing output is preserved", ["--repack", source, cpio, sidecar, output], False)
        for field, value in [("device", "infiniti"), ("target_partition", "boot"), ("build_time", 1796500001),
                             ("sha256", "0" * 64), ("signature", "0" * len(metadata["signature"]))]:
            changed = copy.deepcopy(metadata)
            changed[field] = value
            sidecar.write_text(json.dumps(changed))
            run("reject altered " + field, ["--verify", cpio, sidecar], False)
        sidecar.write_text(json.dumps(metadata))
        cpio.write_bytes(payload[:-1] + bytes([payload[-1] ^ 1]))
        run("reject altered payload", ["--verify", cpio, sidecar], False)
        cpio.write_bytes(payload)
        for name, offset, value in [("header version", 8, 3), ("page size", 12, 16384), ("fragment extent", 4096, None)]:
            damaged = bytearray(current)
            if value is not None: struct.pack_into("<I", damaged, offset, value)
            else:
                parsed = art_vendor_boot.parse(damaged)
                dtb_start = art_vendor_boot.align(4096 + struct.unpack_from("<I", damaged, 24)[0], 4096)
                table_start = art_vendor_boot.align(dtb_start + len(parsed["dtb"]), 4096)
                struct.pack_into("<I", damaged, table_start + 4, 0xffffffff)
            source.write_bytes(damaged)
            output = root / (name.replace(" ", "-") + ".img")
            run("reject invalid " + name, ["--repack", source, cpio, sidecar, output], False)
            assert not output.exists()
        source.write_bytes(current)
        oversize = b"\x02\x21\x4c\x18" + b"\0" * (art_vendor_boot.PARTITION_SIZE - 5)
        cpio.write_bytes(oversize)
        sidecar.write_text(json.dumps(sign(oversize, 1796500000, args.signing_directory)))
        output = root / "oversize.img"
        run("reject signed fragment exceeding current layout", ["--repack", source, cpio, sidecar, output], False)
        assert not output.exists()
        cpio.write_bytes(payload)
        sidecar.write_text(json.dumps(metadata))
        run("host cannot select or write a device slot", ["--install", cpio, sidecar], False)
        assert hashlib.sha256(source.read_bytes()).digest() == hashlib.sha256(current).digest()
        release = root / "release"
        release.mkdir()
        (release / "AERA-art-aera-17.0-vendor_boot.img").write_bytes(current)
        properties = "ro.build.date.utc_aera=1796500000\n"
        (release / "recovery-build.properties").write_text(properties)
        with zipfile.ZipFile(release / "AERA-art-aera-17.0-recovery.zip", "w") as package:
            package.writestr("META-INF/debug/default.prop", properties)
        for script, parameters in [
            ("prepare_art_ota.py", [release, args.signing_directory]),
            ("prepare_aera_catalog.py", [release, "art", "cvhhji/android_device_oneplus_art-AERA", "zaomi/android_device_oneplus_art-AERA", "AERA-test", repo / "RELEASE_NOTES.md"]),
            ("prepare_aera_gitee_recovery_assets.py", [release, root / "mirror", "zaomi/android_device_oneplus_art-AERA", "cvhhji/android_device_oneplus_art-AERA", "AERA-test", "art"]),
        ]:
            subprocess.run([sys.executable, "-B", str(repo / "tools" / script), *map(str, parameters)], check=True, capture_output=True)
        run("published payload signature contract", ["--verify", release / "recovery.cpio", release / "recovery.cpio.sig", "1796500000"], True)
        entry = json.loads((release / "catalog.json").read_text())["devices"]["art"]
        assert entry["filename"] == "recovery.cpio" and entry["target_partition"] == "vendor_boot"
        assert entry["payload_type"] == "vendor_boot_recovery_cpio" and entry["fallback_url"].endswith("/recovery.cpio")
        joined = b"".join((root / "mirror" / part["url"].split("/")[-1].split("?")[0]).read_bytes() for part in entry["ota_parts"])
        assert joined == (release / "recovery.cpio").read_bytes()
        assert (root / "mirror/recovery.cpio.sig").read_bytes() == (release / "recovery.cpio.sig").read_bytes()
        assert (release / "catalog.json").read_bytes() == (release / "catalog-nightly.json").read_bytes()
        cases.append({"name": "stable/nightly URLs and Gitee payload reconstruction", "passed": True})
    args.report.write_text(json.dumps({"passed": True, "cases": cases, "device_flash_executed": False}, indent=2) + "\n")
    print(json.dumps({"native_cases_passed": len(cases), "device_flash_executed": False}))


if __name__ == "__main__":
    main()
