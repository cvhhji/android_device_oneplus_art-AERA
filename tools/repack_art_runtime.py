import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
import tarfile

import art_vendor_boot
from art_audio_runtime_config import PATH as AUDIO_PATH, validate as validate_audio_config
from art_cpu_governor_config import PATH as GOVERNOR_PATH, validate as validate_governor_config
from art_backup_flags_config import PATHS as BACKUP_PATHS, validate as validate_backup_flags


def digest(data):
    return hashlib.sha256(data).hexdigest()


def contents(packer, raw):
    entries = packer.parse_cpio(raw)
    records = {}
    for entry in entries:
        if entry.name in ("TRAILER!!!", packer.PAYLOAD):
            continue
        records[entry.name] = {"mode": entry.fields[1], "uid": entry.fields[2], "gid": entry.fields[3],
                               "mtime": entry.fields[5], "sha256": digest(entry.data)}
    payload = next(entry.data for entry in entries if entry.name == packer.PAYLOAD)
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:xz") as archive:
        for member in archive:
            if (not member.isfile() or member.name.startswith("/") or ".." in Path(member.name).parts
                    or member.name in records):
                raise ValueError("Unsafe or duplicate packed runtime member")
            records[member.name] = {"mode": stat.S_IFREG | member.mode, "uid": member.uid, "gid": member.gid,
                                    "mtime": member.mtime, "sha256": digest(archive.extractfile(member).read())}
    return records


def repack(image, packer, lz4, audio_config=None, audio_manifest=None, governor_config=None, governor_manifest=None, backup_config=None, backup_manifest=None):
    parsed = art_vendor_boot.parse(image)
    fragments = [entry for entry in parsed["fragments"] if entry["type"] == 2 and entry["name"] == "recovery"]
    if len(fragments) != 1:
        raise ValueError("Expected the single vendor_ramdisk/recovery.cpio entry")
    old_fragment = fragments[0]["data"]
    raw = subprocess.run([lz4, "-dc"], input=old_fragment, capture_output=True, check=True).stdout
    before = contents(packer, raw)
    entries = packer.parse_cpio(raw)
    files = {entry.name: entry for entry in entries}
    payload = files[packer.PAYLOAD].data
    removed = {packer.PAYLOAD, packer.BOOTSTRAP, "init.recovery.aera-runtime.rc", "TRAILER!!!"}
    expanded = [entry for entry in entries if entry.name not in removed]
    init = files["system/etc/init/hw/init.rc"]
    directive = b"import /init.recovery.aera-runtime.rc\n"
    if not init.data.startswith(directive) or init.data.count(directive) != 1:
        raise ValueError("The native runtime extraction ordering changed")
    init.data = init.data[len(directive):]
    inode = max(entry.fields[0] for entry in entries) + 1
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:xz") as archive:
        for member in archive:
            if member.name in files or not member.isfile() or member.name.startswith("/") or ".." in Path(member.name).parts:
                raise ValueError("The runtime archive shadows the bootstrap")
            data = archive.extractfile(member).read()
            fields = [inode, stat.S_IFREG | member.mode, member.uid, member.gid, 1, member.mtime,
                      len(data), 0, 0, 0, 0, 0, 0]
            expanded.append(packer.Entry(member.name, fields, data))
            inode += 1
    expanded.append(entries[-1])
    overlay = None
    if audio_config is not None:
        candidates = [entry for entry in expanded if entry.name == AUDIO_PATH]
        if len(candidates) != 1 or not stat.S_ISREG(candidates[0].fields[1]):
            raise ValueError("The native checkpoint lacks its single audio runtime configuration")
        entry = candidates[0]
        overlay = validate_audio_config(entry.data, audio_config)
        if audio_manifest is None or any(audio_manifest.get(key) != value for key, value in overlay.items()):
            raise ValueError("The audio configuration differs from the pinned assembly manifest")
        overlay = audio_manifest
        entry.data = audio_config
        entry.fields[6] = len(audio_config)
    governor_overlay = None
    if governor_config is not None:
        candidates = [entry for entry in expanded if entry.name == GOVERNOR_PATH]
        if len(candidates) != 1 or not stat.S_ISREG(candidates[0].fields[1]):
            raise ValueError("The native checkpoint lacks its governor initialization file")
        entry = candidates[0]
        checked = validate_governor_config(entry.data, governor_config)
        if governor_manifest is None or any(governor_manifest.get(key) != value for key, value in checked.items()):
            raise ValueError("The governor configuration differs from the pinned assembly manifest")
        governor_overlay = governor_manifest
        entry.data = governor_config
        entry.fields[6] = len(governor_config)
    backup_overlay = None
    if backup_config is not None:
        aliases = [entry for entry in expanded if entry.name == "etc"]
        if len(aliases) != 1 or not stat.S_ISLNK(aliases[0].fields[1]) or aliases[0].data != b"/system/etc":
            raise ValueError("The native /etc directory no longer aliases /system/etc")
        for path in BACKUP_PATHS:
            candidates = [entry for entry in expanded if entry.name == path]
            if len(candidates) != 1 or not stat.S_ISREG(candidates[0].fields[1]):
                raise ValueError("The native checkpoint lacks its backup flags file: " + path)
            entry = candidates[0]
            checked = validate_backup_flags(entry.data, backup_config)
            if backup_manifest is None or any(backup_manifest.get(key) != value for key, value in checked.items()):
                raise ValueError("The backup flags differ from the pinned assembly manifest")
            entry.data = backup_config
            entry.fields[6] = len(backup_config)
        backup_overlay = backup_manifest
    transformed, summary = packer.transform(packer.encode_cpio(expanded))
    after = contents(packer, transformed)
    generated = {"ramdisk-files.txt", "ramdisk-files.sha256sum"}
    expected = {name: value for name, value in before.items() if name not in generated}
    if overlay is not None:
        expected[AUDIO_PATH] = dict(expected[AUDIO_PATH], sha256=overlay["after_sha256"])
    if governor_overlay is not None:
        expected[GOVERNOR_PATH] = dict(expected[GOVERNOR_PATH], sha256=governor_overlay["after_sha256"])
    if backup_overlay is not None:
        for path in BACKUP_PATHS:
            expected[path] = dict(expected[path], sha256=backup_overlay["after_sha256"])
    actual = {name: value for name, value in after.items() if name not in generated}
    if expected != actual:
        changed = sorted(name for name in set(expected) | set(actual) if expected.get(name) != actual.get(name))
        raise ValueError("Repacking changed runtime file bytes or metadata: " + ", ".join(changed[:12]))
    fragment = subprocess.run([lz4, "-l", "-12", "--favor-decSpeed", "-c"], input=transformed,
                              capture_output=True, check=True).stdout
    unchanged = overlay is None and governor_overlay is None and backup_overlay is None
    if unchanged and len(fragment) >= len(old_fragment):
        raise ValueError("The repacked recovery fragment did not get smaller")
    report = {"native_runtime_files_and_metadata_unchanged": unchanged, "verified_files": len(actual),
                      "original_recovery_fragment_bytes": len(old_fragment), "recovery_fragment_bytes": len(fragment),
                      "bytes_saved": len(old_fragment) - len(fragment),
                      "recovery_cpio_sha256": digest(transformed), "runtime_compression": summary,
                      "compiled_native_binaries_rebuilt": False}
    if overlay is not None:
        report["runtime_configuration_overlay"] = overlay
    if governor_overlay is not None:
        report["cpu_governor_overlay"] = governor_overlay
    if backup_overlay is not None:
        report["backup_flags_overlay"] = backup_overlay
    report["unchanged_native_runtime_files"] = len(actual) - int(overlay is not None) - int(governor_overlay is not None) - len(BACKUP_PATHS) * int(backup_overlay is not None)
    return fragment, report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--native-image", type=Path, required=True)
    parser.add_argument("--packer", type=Path, required=True)
    parser.add_argument("--components", type=Path, required=True)
    parser.add_argument("--lz4", default="lz4")
    parser.add_argument("--output-image", type=Path, required=True)
    parser.add_argument("--output-fragment", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--audio-runtime-config", type=Path)
    parser.add_argument("--audio-config-manifest", type=Path)
    parser.add_argument("--walt-init-config", type=Path)
    parser.add_argument("--walt-config-manifest", type=Path)
    parser.add_argument("--backup-flags-config", type=Path)
    parser.add_argument("--backup-flags-manifest", type=Path)
    args = parser.parse_args()
    if any(path.exists() for path in (args.output_image, args.output_fragment, args.report)):
        raise ValueError("Refusing to overwrite an existing recovery delivery")
    spec = importlib.util.spec_from_file_location("aera_runtime_packer", args.packer)
    packer = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = packer
    spec.loader.exec_module(packer)
    if "sbin/" not in packer.PREFIXES:
        raise ValueError("The reviewed art compression prefixes were not applied")
    if bool(args.audio_runtime_config) != bool(args.audio_config_manifest):
        raise ValueError("Audio assembly needs both the configuration and its provenance manifest")
    config = args.audio_runtime_config.read_bytes() if args.audio_runtime_config else None
    manifest = json.loads(args.audio_config_manifest.read_text()) if args.audio_config_manifest else None
    if bool(args.walt_init_config) != bool(args.walt_config_manifest):
        raise ValueError("Governor assembly needs both the configuration and its provenance manifest")
    governor = args.walt_init_config.read_bytes() if args.walt_init_config else None
    governor_manifest = json.loads(args.walt_config_manifest.read_text()) if args.walt_config_manifest else None
    if bool(args.backup_flags_config) != bool(args.backup_flags_manifest):
        raise ValueError("Backup assembly needs both the configuration and its provenance manifest")
    backup = args.backup_flags_config.read_bytes() if args.backup_flags_config else None
    backup_manifest = json.loads(args.backup_flags_manifest.read_text()) if args.backup_flags_manifest else None
    fragment, runtime_report = repack(args.native_image.read_bytes(), packer, args.lz4, config, manifest, governor, governor_manifest, backup, backup_manifest)
    output, report = art_vendor_boot.pack(args.components, fragment)
    report["runtime_repacking"] = runtime_report
    for path, data in ((args.output_image, output), (args.output_fragment, fragment)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(runtime_report, indent=2))


if __name__ == "__main__":
    main()
