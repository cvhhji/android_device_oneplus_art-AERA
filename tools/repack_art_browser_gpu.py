import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess


ORIGINAL_COMPRESSED = "4e3941bd2bcbcc53e4d1bdc7641e7d7c7b16b848b8ba21bb934119118b37f197"
ORIGINAL_EXPANDED = "dd9dce87850cd6ede704ca57b92d1ef0b76b28ceefc913a654278bb7bcc5b2db"
ORIGINAL_DRIVER = "c41623c3f29648ce54e7f9e8cbfb7797cc1a5c9f9a6466c5f3e626f95b07dbd1"
DRIVER_PATH = "usr/lib/libvulkan_freedreno.so"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unpack(raw):
    if raw[:8] != b"AERAWEB1" or len(raw) < 12:
        raise ValueError("Unexpected browser runtime format")
    count, = struct.unpack_from("<I", raw, 8)
    if not 0 < count <= 4096:
        raise ValueError("Unexpected runtime member count")
    offset = 12
    members = {}
    for _ in range(count):
        if offset + 12 > len(raw):
            raise ValueError("Truncated browser member")
        length, mode, size = struct.unpack_from("<HHQ", raw, offset)
        offset += 12
        if not 0 < length < 240 or size > 100 * 1024 * 1024:
            raise ValueError("Browser member exceeds its bounds")
        name = raw[offset:offset + length].decode("utf-8")
        offset += length
        padding = -offset % 4
        if raw[offset:offset + padding] != bytes(padding):
            raise ValueError("Unexpected member alignment data")
        offset += padding
        if (name.startswith("/") or any(part in ("", ".", "..") for part in name.split("/"))
                or name in members or mode not in (0, 0o644, 0o755) or offset + size > len(raw)):
            raise ValueError("Unsafe or duplicate browser member")
        members[name] = mode, raw[offset:offset + size]
        offset += size
    if offset != len(raw):
        raise ValueError("Unexpected trailing browser data")
    return members


def repack(payload, library, library_sha256, output, xz, readelf):
    import lzma
    original = payload.read_bytes()
    if digest(original) != ORIGINAL_COMPRESSED:
        raise ValueError("The pinned AERA browser payload changed")
    expanded = lzma.decompress(original)
    if digest(expanded) != ORIGINAL_EXPANDED:
        raise ValueError("The original expanded runtime hash differs")
    members = unpack(expanded)
    if len(members) != 445 or digest(members[DRIVER_PATH][1]) != ORIGINAL_DRIVER:
        raise ValueError("The original Mesa runtime differs")
    driver = library.read_bytes()
    if not re.fullmatch(r"[0-9a-f]{64}", library_sha256) or digest(driver) != library_sha256:
        raise ValueError("The cloud-built GPU library digest differs")
    if (driver[:6] != b"\x7fELF\x02\x01" or len(driver) < 64
            or struct.unpack_from("<HH", driver, 16) != (3, 183)):
        raise ValueError("The GPU driver is not an ARM64 shared library")
    dynamic = subprocess.check_output([readelf, "-d", str(library)], text=True)
    needed = re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", dynamic)
    if not needed or not set(needed) <= {"libz.so.1", "libdrm.so.2", "libexpat.so.1", "libc.musl-aarch64.so.1"}:
        raise ValueError("The GPU driver needs libraries outside the existing browser ABI: " + repr(needed))
    members[DRIVER_PATH] = members[DRIVER_PATH][0], driver
    stream = io.BytesIO()
    stream.write(b"AERAWEB1" + struct.pack("<I", len(members)))
    manifest = []
    for name, (mode, data) in members.items():
        encoded = name.encode("utf-8")
        stream.write(struct.pack("<HHQ", len(encoded), mode, len(data)))
        stream.write(encoded)
        stream.write(bytes(-stream.tell() % 4))
        stream.write(data)
        manifest.append({"path": name, "mode": mode, "size": len(data), "sha256": digest(data)})
    rebuilt = stream.getvalue()
    if len(rebuilt) > 256 * 1024 * 1024 or unpack(rebuilt) != members:
        raise ValueError("The rebuilt runtime failed member validation")
    output.mkdir(parents=True, exist_ok=True)
    pending = output / "runtime.xz.pending"
    with pending.open("wb") as target:
        subprocess.run([xz, "-c", "--threads=1", "--check=crc32", "--arm64", "--lzma2=preset=9e,lc=2,lp=2"], input=rebuilt, stdout=target, check=True)
    compressed = pending.read_bytes()
    if lzma.decompress(compressed) != rebuilt:
        raise ValueError("The rebuilt compressed runtime failed verification")
    pending.replace(output / "runtime.xz")
    header = ("#pragma once\n#include <cstdint>\nnamespace aeraui::web {\n"
              f"constexpr uint64_t kCompressedBytes = {len(compressed)}ULL;\n"
              f"constexpr uint64_t kExpandedBytes = {len(rebuilt)}ULL;\n"
              f'constexpr char kCompressedHash[] = "{digest(compressed)}";\n'
              f'constexpr char kExpandedHash[] = "{digest(rebuilt)}";\n'
              f"constexpr uint32_t kMemberCount = {len(members)};\n}}\n")
    (output / "aera_browser_payload.hpp").write_text(header, newline="\n")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    report = {"original_payload_sha256": ORIGINAL_COMPRESSED, "library_sha256": library_sha256,
              "compressed_sha256": digest(compressed), "expanded_sha256": digest(rebuilt),
              "compressed_size": len(compressed), "expanded_size": len(rebuilt), "members": len(members),
              "unchanged_members": len(members) - 1, "needed": needed}
    (output / "gpu-runtime-repack.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def integrate(android):
    import lzma
    source = Path(__file__).resolve().parent.parent / "prebuilt/art-browser-gpu"
    config = json.loads((source / "metadata.json").read_text())
    compressed = (source / "libvulkan_freedreno.so.xz").read_bytes()
    if digest(compressed) != config["compressed_sha256"] or len(compressed) != config["compressed_size"]:
        raise ValueError("The checked-in cloud GPU archive differs")
    library = lzma.decompress(compressed, memlimit=256 * 1024 * 1024)
    if digest(library) != config["library_sha256"] or len(library) != config["library_size"]:
        raise ValueError("The cloud GPU archive expanded unexpectedly")
    cache = android / "out/aera-art-browser-gpu"
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / "libvulkan_freedreno.so"
    path.write_bytes(library)
    output = android / "bootable/recovery/aeraui/features/browser/prebuilt"
    saved = output / "gpu-runtime-repack.json"
    if saved.exists():
        report = json.loads(saved.read_text())
        if (report["library_sha256"] == config["library_sha256"]
                and report["expanded_sha256"] == config["runtime_expanded_sha256"]
                and digest((output / "runtime.xz").read_bytes()) == report["compressed_sha256"]):
            return report
    report = repack(output / "runtime.xz", path, config["library_sha256"], output,
                    os.environ.get("AERA_BROWSER_XZ", "xz"), os.environ.get("AERA_BROWSER_READELF", "readelf"))
    if (report["expanded_sha256"] != config["runtime_expanded_sha256"]
            or report["expanded_size"] != config["runtime_expanded_size"] or report["unchanged_members"] != 444):
        raise ValueError("The GPU-only runtime repack differs from its reviewed content")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("payload", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("library_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--xz", default="xz")
    parser.add_argument("--readelf", default="readelf")
    args = parser.parse_args()
    print(json.dumps(repack(args.payload, args.library, args.library_sha256, args.output, args.xz, args.readelf), indent=2))
