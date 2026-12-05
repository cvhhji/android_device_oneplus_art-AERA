import argparse
import hashlib
import json
from pathlib import Path
import art_vendor_boot
from art_ota_metadata import sign


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("signing_directory", type=Path)
    args = parser.parse_args()
    image = args.directory / "AERA-art-aera-17.0-vendor_boot.img"
    parsed = art_vendor_boot.parse(image.read_bytes())
    fragments = [entry for entry in parsed["fragments"] if entry["type"] == 2 and entry["name"] == "recovery"]
    if len(fragments) != 1:
        raise ValueError("Expected the single vendor_ramdisk/recovery.cpio fragment")
    payload = fragments[0]["data"]
    properties = dict(line.split("=", 1) for line in (args.directory / "recovery-build.properties").read_text().splitlines()
                      if "=" in line and not line.startswith("#"))
    build = int(properties.get("ro.build.date.utc_aera", properties.get("ro.build.date.utc", "0")))
    if build <= 0 or len(payload) >= art_vendor_boot.PARTITION_SIZE:
        raise ValueError("The art recovery payload identity is missing")
    metadata = sign(payload, build, args.signing_directory)
    for name, data in (("recovery.cpio", payload),
                       ("recovery.cpio.sig", (json.dumps(metadata, indent=2) + "\n").encode())):
        destination = args.directory / name
        if destination.exists() and destination.read_bytes() != data:
            raise ValueError("Refusing to replace a different prepared OTA asset")
        destination.write_bytes(data)
    print(json.dumps({"target_partition": "vendor_boot", "payload": "recovery.cpio", "build_time": build,
                      "payload_bytes": len(payload), "payload_sha256": hashlib.sha256(payload).hexdigest()}))


if __name__ == "__main__":
    main()
