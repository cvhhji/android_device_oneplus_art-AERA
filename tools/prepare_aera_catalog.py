import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("target", choices=("infiniti", "art"))
    parser.add_argument("github_repository")
    parser.add_argument("gitee_repository")
    parser.add_argument("tag")
    parser.add_argument("notes", type=Path)
    options = parser.parse_args()
    filename = f"AERA-{options.target}-aera-17.0-recovery.zip"
    package = options.directory / filename
    with zipfile.ZipFile(package) as archive:
        properties = dict(line.split("=", 1) for line in archive.read(
            "META-INF/debug/default.prop").decode().splitlines() if "=" in line and not line.startswith("#"))
        image = (options.directory / "AERA-art-aera-17.0-vendor_boot.img").read_bytes() if options.target == "art" else archive.read("recovery.img")
        expected_size = 100663296 if options.target == "art" else 104857600
        if len(image) != expected_size:
            raise ValueError("The installer does not contain the expected device image size")
    build_time = int(properties.get("ro.build.date.utc_aera", properties.get("ro.build.date.utc", "0")))
    if build_time <= 0:
        raise ValueError("The installer is missing its actual recovery build timestamp")
    changelog = [line[2:] for line in options.notes.read_text(encoding="utf-8").splitlines() if line.startswith("- ")]
    if not changelog:
        raise ValueError("Release notes are missing")
    entry = {"version": "R1.0", "build_type": "Beta", "build_time": build_time,
             "filename": filename, "size": package.stat().st_size,
             "sha256": hashlib.sha256(package.read_bytes()).hexdigest(),
             "ota_url": f"https://gitee.com/{options.gitee_repository}/releases/download/{options.tag}/{filename}",
             "fallback_url": f"https://github.com/{options.github_repository}/releases/download/{options.tag}/{filename}",
             "changelog": changelog}
    if options.target == "art":
        payload = options.directory / "recovery.cpio"
        signature = options.directory / "recovery.cpio.sig"
        metadata = json.loads(signature.read_text())
        if (metadata["device"] != "art" or metadata["target_partition"] != "vendor_boot"
                or metadata["build_time"] != build_time or metadata["size"] != payload.stat().st_size
                or metadata["sha256"] != hashlib.sha256(payload.read_bytes()).hexdigest()):
            raise ValueError("The signed recovery.cpio does not match the compiled art build")
        entry.update(filename="recovery.cpio", size=metadata["size"], sha256=metadata["sha256"],
                     payload_type="vendor_boot_recovery_cpio", target_partition="vendor_boot",
                     ota_url=f"https://github.com/{options.github_repository}/releases/download/{options.tag}/recovery.cpio",
                     fallback_url=f"https://github.com/{options.github_repository}/releases/download/{options.tag}/recovery.cpio",
                     signature_url=f"https://gitee.com/{options.gitee_repository}/raw/aera-recovery-assets/recovery.cpio.sig?build={options.tag}",
                     signature_fallback_url=f"https://github.com/{options.github_repository}/releases/download/{options.tag}/recovery.cpio.sig")
    encoded = json.dumps({"schema": 1, "devices": {options.target: entry}}, ensure_ascii=False, indent=2) + "\n"
    for name in ("catalog.json", "catalog-nightly.json"):
        (options.directory / name).write_text(encoded, encoding="utf-8", newline="\n")
    print(json.dumps({"target": options.target, "build_time": build_time,
                      "package_sha256": entry["sha256"], "changelog_entries": len(changelog)}))


if __name__ == "__main__":
    main()
