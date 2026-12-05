import argparse
import hashlib
import json
from pathlib import Path
import tarfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("device_tree", type=Path)
    args = parser.parse_args()
    tree = args.device_tree.resolve()
    manifest = json.loads((tree / "prebuilt/art-hardware.json").read_text(encoding="utf-8"))
    archive = tree / "prebuilt/art-hardware.tar"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != manifest["archive_sha256"]:
        raise SystemExit("Hardware archive digest mismatch")
    destination = tree / "recovery/root"
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as source:
        for entry in source.getmembers():
            target = destination / entry.name
            if not entry.isfile() or not entry.name.startswith("vendor/") or destination.resolve() not in target.resolve().parents:
                raise SystemExit("Unsafe hardware archive member: " + entry.name)
        source.extractall(destination, filter="data")
    for entry in manifest["files"]:
        payload = destination / entry["path"]
        if hashlib.sha256(payload.read_bytes()).hexdigest() != entry["sha256"]:
            raise SystemExit("Hardware payload digest mismatch: " + entry["path"])
    print("Verified art hardware archive and ELF dependency closure")


if __name__ == "__main__":
    main()
