import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import urllib.request

REPOSITORY = "cvhhji/android_device_oneplus_art-AERA"
BRANCH = "aera-recovery-assets"
ROOT = Path(__file__).resolve().parents[1]
GIT = shutil.which("git")
GH = shutil.which("gh")
NAMES = ("catalog.json", "catalog-nightly.json")


def git(*args, data=None):
    result = subprocess.run([GIT, "-C", str(ROOT), *args], input=data, capture_output=True, check=True)
    return result.stdout.decode("utf-8").strip()


def gh_api(path):
    result = subprocess.run([GH, "api", "-H", "Cache-Control: no-cache", path + "?aera_check=" + str(time.time_ns())], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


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
        catalog = json.loads(raw)
        entry = catalog["devices"]["art"]
        entry["ota_url"] = entry["fallback_url"]
        entry["signature_url"] = entry["signature_fallback_url"]
        entry.pop("parts", None)
        entry.pop("ota_parts", None)
        published_files[name] = (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return published_files


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--initialize", action="store_true")
    group.add_argument("--directory", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--channel", choices=("stable", "nightly", "both"), default="both")
    options = parser.parse_args()
    if not GIT or not GH or git("remote", "get-url", "origin").rstrip("/").removesuffix(".git") != "https://github.com/" + REPOSITORY:
        raise ValueError("The authorized art repository tools or origin differ")
    remote = git("ls-remote", "--heads", "origin", "refs/heads/" + BRANCH)
    previous = remote.split()[0] if remote else None
    if options.initialize:
        if previous:
            raise ValueError("An existing update branch must not be reinitialized")
        files = {name: b'{\n  "schema": 1,\n  "devices": {}\n}\n' for name in NAMES}
    else:
        files = prepare(options.directory.resolve(), options.channel)
    if previous:
        git("fetch", "--no-tags", "origin", "refs/heads/" + BRANCH)
        if git("rev-parse", "FETCH_HEAD") != previous:
            raise ValueError("The update branch changed during preparation")
        entries = set(git("ls-tree", "--name-only", previous).splitlines())
        if entries != set(NAMES):
            raise ValueError("The update branch contains unreviewed files")
        for name in set(NAMES) - set(files):
            files[name] = subprocess.check_output([GIT, "-C", str(ROOT), "show", previous + ":" + name])
    if set(files) != set(NAMES):
        raise ValueError("Both catalog files must be preserved when preparing a channel update")
    parent = previous or git("rev-parse", "HEAD")
    entries = []
    for name, raw in sorted(files.items()):
        blob = git("hash-object", "-w", "--stdin", data=raw)
        entries.append(f"100644 blob {blob}\t{name}\n")
    tree = git("mktree", data="".join(entries).encode("utf-8"))
    if previous and git("rev-parse", previous + "^{tree}") == tree:
        commit = previous
    else:
        commit = git("commit-tree", tree, "-p", parent, data=b"Publish art recovery update catalogs [skip ci]\n")
        git("push", "origin", commit + ":refs/heads/" + BRANCH)
    if git("ls-remote", "--heads", "origin", "refs/heads/" + BRANCH).split()[0] != commit:
        raise ValueError("The published catalog branch differs")
    verified = []
    for name, expected in files.items():
        url = f"https://raw.githubusercontent.com/{REPOSITORY}/{BRANCH}/{name}"
        for attempt in range(4):
            try:
                request = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "AERA-update-channel-verification"})
                with urllib.request.urlopen(request, timeout=20) as response:
                    actual = response.read(1048577)
                if actual == expected:
                    break
            except Exception:
                actual = b""
            if attempt == 3:
                raise ValueError("The anonymous bare catalog does not match the published bytes")
            time.sleep(2)
        verified.append({"url": url, "sha256": hashlib.sha256(actual).hexdigest(), "bytes": len(actual)})
    report = {"repository": REPOSITORY, "branch": BRANCH, "parent": parent, "commit": commit,
              "initialized_without_installable_release": options.initialize, "ordinary_fast_forward": True,
              "updated_channel": options.channel,
              "anonymous_bare_catalogs_verified": verified}
    options.report.parent.mkdir(parents=True, exist_ok=True)
    options.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
