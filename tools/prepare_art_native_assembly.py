import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import time
import zipfile

from art_audio_runtime_config import validate as validate_audio_config
from art_cpu_governor_config import validate as validate_governor_config
from art_backup_flags_config import validate as validate_backup_flags


def api(path):
    for attempt in range(3):
        result = subprocess.run(["gh", "api", "-H", "Cache-Control: no-cache", path],
                                capture_output=True, text=True, timeout=45)
        if result.returncode == 0:
            return json.loads(result.stdout)
        if attempt < 2:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("Cannot read the exact native build metadata")


def download(repository, artifact, destination):
    archive_path = destination.parent / (str(artifact["id"]) + ".zip")
    for attempt in range(3):
        with archive_path.open("wb") as stream:
            result = subprocess.run(["gh", "api",
                                     f"repos/{repository}/actions/artifacts/{artifact['id']}/zip"],
                                    stdout=stream, stderr=subprocess.PIPE, timeout=300)
        actual = hashlib.sha256(archive_path.read_bytes()).hexdigest()
        if result.returncode == 0 and artifact.get("digest") == "sha256:" + actual:
            break
        if attempt == 2:
            raise ValueError("The native artifact failed its GitHub digest check")
    with zipfile.ZipFile(archive_path) as archive:
        if sum(item.file_size for item in archive.infolist()) > 2 * 1024 ** 3:
            raise ValueError("Unexpected native artifact expansion")
        for item in archive.infolist():
            path = PurePosixPath(item.filename)
            if path.is_absolute() or ".." in path.parts or ":" in item.filename or "\\" in item.filename:
                raise ValueError("Unsafe native artifact entry")
            if stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError("Unexpected native artifact symlink")
            output = destination.joinpath(*path.parts)
            if destination.resolve() not in output.resolve().parents:
                raise ValueError("Native artifact extraction escaped its directory")
            if item.is_dir():
                output.mkdir(parents=True, exist_ok=True)
            else:
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(archive.read(item))
    return {"id": artifact["id"], "name": artifact["name"], "github_digest": artifact["digest"],
            "verified_download_sha256": actual}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=int)
    parser.add_argument("source")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--audio-runtime-config", action="store_true")
    parser.add_argument("--walt-governor", action="store_true")
    parser.add_argument("--backup-flags", action="store_true")
    options = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", options.source):
        raise ValueError("An exact native source commit is required")
    repository = os.environ["GITHUB_REPOSITORY"]
    if repository != "cvhhji/android_device_oneplus_art-AERA":
        raise ValueError("The native checkpoint must belong to the art repository")
    run = api(f"repos/{repository}/actions/runs/{options.run}")
    if (run["head_sha"] != options.source or run["status"] != "completed"
            or run["path"] != ".github/workflows/build-aera.yml" or run["head_branch"] != "aera-art-17.0"):
        raise ValueError("The requested native build does not match the reviewed source")
    jobs = api(f"repos/{repository}/actions/runs/{options.run}/jobs?filter=latest")["jobs"]
    if len(jobs) != 1:
        raise ValueError("Unexpected native build job topology")
    steps = {item["name"]: item for item in jobs[0]["steps"]}
    required = ("Build AERA recovery image and installer ZIP", "Retain the native art build before final assembly")
    if any(steps.get(name, {}).get("conclusion") != "success" for name in required):
        raise ValueError("The native compile and checkpoint upload must both have succeeded")
    artifacts = api(f"repos/{repository}/actions/runs/{options.run}/artifacts?per_page=100")["artifacts"]
    expected = ("AERA-native-art-" + options.source, "AERA-upstream-" + options.source)
    selected = []
    for name in expected:
        matches = [item for item in artifacts if item["name"] == name and not item["expired"]]
        if len(matches) != 1:
            raise ValueError("The exact native build checkpoint is missing or ambiguous")
        selected.append(matches[0])
    if options.directory.exists():
        raise ValueError("Native assembly staging must be new")
    options.directory.mkdir(parents=True)
    downloads = [download(repository, item, options.directory / ("native" if index == 0 else "source"))
                 for index, item in enumerate(selected)]
    report = {"schema": 1, "repository": repository, "native_run_id": options.run,
              "native_run_attempt": run["run_attempt"], "native_run_number": run["run_number"],
              "native_job_id": jobs[0]["id"], "native_source_commit": options.source,
              "native_compile_step_succeeded": True, "native_checkpoint_step_succeeded": True,
              "native_workflow_conclusion": run["conclusion"], "native_artifacts": downloads,
              "assembly_commit": os.environ["GITHUB_SHA"], "assembly_run_id": int(os.environ["GITHUB_RUN_ID"])}
    if options.audio_runtime_config:
        path = "recovery/root/vendor/etc/aera-runtime.json"
        before = subprocess.check_output(["git", "show", options.source + ":" + path])
        after = Path(path).read_bytes()
        overlay = validate_audio_config(before, after)
        overlay.update(native_source_commit=options.source, configuration_source_commit=os.environ["GITHUB_SHA"])
        report["runtime_configuration_overlay"] = overlay
        (options.directory / "AUDIO_RUNTIME_CONFIG.json").write_text(json.dumps(overlay, indent=2) + "\n")
    if options.walt_governor:
        path = "recovery/root/init.recovery.qcom.rc"
        before = subprocess.check_output(["git", "show", options.source + ":" + path])
        overlay = validate_governor_config(before, Path(path).read_bytes())
        overlay.update(native_source_commit=options.source, configuration_source_commit=os.environ["GITHUB_SHA"])
        report["cpu_governor_overlay"] = overlay
        (options.directory / "CPU_GOVERNOR_CONFIG.json").write_text(json.dumps(overlay, indent=2) + "\n")
    if options.backup_flags:
        path = "recovery/root/system/etc/twrp.flags"
        before = subprocess.check_output(["git", "show", options.source + ":" + path])
        overlay = validate_backup_flags(before, Path(path).read_bytes())
        overlay.update(native_source_commit=options.source, configuration_source_commit=os.environ["GITHUB_SHA"])
        report["backup_flags_overlay"] = overlay
        (options.directory / "BACKUP_FLAGS_CONFIG.json").write_text(json.dumps(overlay, indent=2) + "\n")
    (options.directory / "BUILD_CHAIN.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
