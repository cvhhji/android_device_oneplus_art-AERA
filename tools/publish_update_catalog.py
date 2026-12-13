import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import urllib.request

REPOSITORY = "cvhhji/android_device_oneplus_art-AERA"
GH = shutil.which("gh")
NAMES = ("catalog.json", "catalog-nightly.json")
PUBLIC_ASSETS = ("AERA-art-aera-17.0-vendor_boot.img", "AERA-art-aera-17.0-recovery.zip",
                 "recovery.cpio", "recovery.cpio.sig", "SHA256SUMS", *NAMES)


def gh_api(path):
    token = os.environ.get("GH_TOKEN") or subprocess.check_output([GH, "auth", "token", "--user", "cvhhji"], text=True).strip()
    url = "https://api.github.com/" + path + "?aera_check=" + str(time.time_ns())
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json", "User-Agent": "AERA-release-catalog-publication", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def prepare(directory, channel):
    publication = json.loads((directory / "github-publication.json").read_text(encoding="utf-8"))
    verification = json.loads((directory / "verification/artifact-verification.json").read_text(encoding="utf-8"))
    if not publication["published"] or publication["repository"] != REPOSITORY or publication["source_commit"] != verification["source_commit"]:
        raise ValueError("The reviewed GitHub publication differs")
    release = gh_api(f"repos/{REPOSITORY}/releases/tags/{publication['tag']}")
    validation = publication.get("publication_mode") == "ota-validation"
    stable_validation = publication.get("publication_mode") == "stable-validation"
    if stable_validation and (channel != "stable" or not publication.get("runtime_acceptance_pending")):
        raise ValueError("A stable validation publication requires the explicit stable channel and pending acceptance")
    if publication.get("publication_mode") not in ("formal", "ota-validation", "stable-validation"):
        raise ValueError("The publication mode is not recognized")
    if validation and (channel != "nightly" or publication.get("validation_round") not in (1, 2)):
        raise ValueError("An OTA validation build may only update the nightly test channel")
    if release["draft"] or release["prerelease"] != validation or release["target_commitish"] != publication["source_commit"]:
        raise ValueError("The complete reviewed release has not been published")
    assets = {item["name"]: item for item in release["assets"]}
    for item in publication["assets"]:
        actual = assets.get(item["name"], {})
        if actual.get("digest") != item["digest"] or actual.get("size") != item["size"]:
            raise ValueError("The published assets changed")
    files = {name: (directory / name).read_bytes() for name in NAMES}
    for raw in files.values():
        catalog = json.loads(raw)
        if catalog.get("schema") != 1 or set(catalog["devices"]) != {"art"}:
            raise ValueError("The art catalog schema differs")
        entry = catalog["devices"]["art"]
        expected = verification["sha256sums"]["recovery.cpio"]
        if (entry["filename"] != "recovery.cpio" or entry["payload_type"] != "vendor_boot_recovery_cpio"
                or entry["target_partition"] != "vendor_boot" or entry["sha256"] != expected["sha256"]
                or entry["size"] != expected["bytes"] or entry["build_time"] != verification["image_zip_and_catalog_build_time"]
                or entry["fallback_url"] != assets["recovery.cpio"]["browser_download_url"]
                or entry["signature_fallback_url"] != assets["recovery.cpio.sig"]["browser_download_url"]):
            raise ValueError("The catalog does not identify the published signed recovery fragment")
    published_files = {}
    for name, raw in files.items():
        if channel == "nightly" and name != "catalog-nightly.json":
            continue
        if channel == "stable" and name != "catalog.json":
            continue
        published_files[name] = raw
    return published_files


def read_asset(asset):
    if asset["name"] not in NAMES or not asset["browser_download_url"].startswith("https://github.com/" + REPOSITORY + "/releases/download/"):
        raise ValueError("The catalog asset is outside the authorized repository")
    request = urllib.request.Request(asset["browser_download_url"], headers={"Cache-Control": "no-cache", "User-Agent": "AERA-release-catalog-verification"})
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read(1048577)
    if len(raw) > 1048576 or len(raw) != asset["size"] or "sha256:" + hashlib.sha256(raw).hexdigest() != asset.get("digest"):
        raise ValueError("The preserved catalog asset failed its digest")
    catalog = json.loads(raw)
    if catalog.get("schema") != 1 or not isinstance(catalog.get("devices"), dict) or set(catalog["devices"]) - {"art"}:
        raise ValueError("The preserved art catalog schema differs")
    return raw


def channel_files(selected, previous):
    return {name: selected.get(name, previous.get(name, b'{"schema":1,"devices":{}}\n')) for name in NAMES}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--channel", choices=("stable", "nightly", "both"), default="both")
    parser.add_argument("--previous-latest-id", type=int)
    options = parser.parse_args()
    if not GH:
        raise ValueError("GitHub CLI is required for reviewed catalog publication")
    directory = options.directory.resolve()
    selected = prepare(directory, options.channel)
    publication = json.loads((directory / "github-publication.json").read_text())
    latest = gh_api(f"repos/{REPOSITORY}/releases/latest")
    if latest["draft"] or latest["prerelease"]:
        raise ValueError("The latest Release must be a published stable anchor")
    if publication["publication_mode"] != "ota-validation" and latest["tag_name"] != publication["tag"]:
        raise ValueError("The stable catalog destination is not the reviewed latest Release")
    previous = latest
    if options.previous_latest_id:
        previous = gh_api(f"repos/{REPOSITORY}/releases/{options.previous_latest_id}")
        if previous["draft"] or previous["prerelease"]:
            raise ValueError("The previous channel anchor was not a stable Release")
    previous_assets = {item["name"]: item for item in previous["assets"]}
    preserved = {name: read_asset(previous_assets[name]) for name in NAMES if name not in selected and name in previous_assets}
    files = channel_files(selected, preserved)
    staging = directory / "github-release-catalogs"
    staging.mkdir(exist_ok=True)
    verified = []
    for name, expected in files.items():
        current = gh_api(f"repos/{REPOSITORY}/releases/latest")
        if current["id"] != latest["id"]:
            raise ValueError("The latest Release changed during catalog publication")
        asset = next((item for item in current["assets"] if item["name"] == name), None)
        digest = "sha256:" + hashlib.sha256(expected).hexdigest()
        if asset is None or asset.get("digest") != digest or asset["size"] != len(expected):
            local = staging / name
            local.write_bytes(expected)
            subprocess.run([GH, "release", "upload", latest["tag_name"], str(local), "--clobber", "--repo", REPOSITORY], check=True, timeout=120)
        current = gh_api(f"repos/{REPOSITORY}/releases/{latest['id']}")
        asset, = [item for item in current["assets"] if item["name"] == name]
        if read_asset(asset) != expected:
            raise ValueError("The uploaded Release catalog differs")
        url = f"https://github.com/{REPOSITORY}/releases/latest/download/{name}"
        request = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "AERA-release-catalog-verification"})
        with urllib.request.urlopen(request, timeout=30) as response:
            actual = response.read(1048577)
        if actual != expected:
            raise ValueError("The anonymous latest Release catalog differs")
        verified.append({"url": url, "sha256": hashlib.sha256(actual).hexdigest(), "bytes": len(actual)})
    if gh_api(f"repos/{REPOSITORY}/releases/latest")["id"] != latest["id"]:
        raise ValueError("The catalog anchor changed before verification completed")
    report = {"repository": REPOSITORY, "release_id": latest["id"], "tag": latest["tag_name"],
              "updated_channel": options.channel, "previous_latest_id": previous["id"],
              "anonymous_bare_catalogs_verified": verified, "uses_asset_branch": False}
    options.report.parent.mkdir(parents=True, exist_ok=True)
    options.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if publication["tag"] == latest["tag_name"]:
        release = gh_api(f"repos/{REPOSITORY}/releases/{latest['id']}")
        publication["assets"] = [{"name": item["name"], "size": item["size"], "digest": item["digest"], "url": item["browser_download_url"]} for item in release["assets"]]
        (directory / "github-publication.json").write_text(json.dumps(publication, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
