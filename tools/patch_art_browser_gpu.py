import hashlib
import json
import lzma
from pathlib import Path
import shutil


def replace(path, before, after):
    source = path.read_text()
    if after in source:
        return
    if source.count(before) != 1:
        raise ValueError("The pinned browser GPU integration changed: " + str(path))
    path.write_text(source.replace(before, after, 1), newline="\n")


def prepare(android):
    product = Path(__file__).resolve().parent.parent
    source = product / "prebuilt/art-browser-gpu"
    config = json.loads((source / "metadata.json").read_text())
    compressed = (source / "libvulkan_freedreno.so.xz").read_bytes()
    if len(compressed) != config["compressed_size"] or hashlib.sha256(compressed).hexdigest() != config["compressed_sha256"]:
        raise ValueError("The cloud GPU archive differs")
    library = lzma.decompress(compressed, memlimit=256 * 1024 * 1024)
    if len(library) != config["library_size"] or hashlib.sha256(library).hexdigest() != config["library_sha256"]:
        raise ValueError("The pinned GPU library differs")
    if library[:6] != b"\x7fELF\x02\x01" or library[18:20] != b"\xb7\x00":
        raise ValueError("The GPU library is not ARM64")
    staged = android / "device/oneplus/art/prebuilt/art-browser-gpu/turnip.bin"
    staged.parent.mkdir(parents=True, exist_ok=True)
    staged.write_bytes(library)
    staged.chmod(0o644)
    root = android / "bootable/recovery/aeraui/features/browser"
    digest = ", ".join("0x" + config["library_sha256"][index:index + 2] for index in range(0, 64, 2))
    header = ("#pragma once\n#include <cstdint>\n"
              'constexpr char kArtGpuPath[] = "/system/etc/aera-browser-gpu/turnip.bin";\n'
              f"constexpr uint64_t kArtGpuBytes = {len(library)}ULL;\n"
              f'constexpr char kArtGpuHashHex[] = "{config["library_sha256"]}";\n'
              f"constexpr unsigned char kArtGpuHash[32] = {{{digest}}};\n")
    (root / "art_gpu.hpp").write_text(header, newline="\n")
    shutil.copyfile(product / "tools/art_browser_gpu_verify.hpp", root / "art_gpu_verify.hpp")
    path = root / "jail_main.cpp"
    replace(path, '#include "jail_policy.hpp"\n',
            '#include "jail_policy.hpp"\n#include "art_gpu.hpp"\n#include "art_gpu_verify.hpp"\n')
    replace(path, '    const_cast<char *>("ZINK_DEBUG=sync,flushsync"),\n',
            '    const_cast<char *>("ZINK_DEBUG=sync,flushsync"),\n'
            '    const_cast<char *>("FD_DEV_FEATURES=sysmem_vpc_pos_buf_size=65536:sysmem_vpc_bv_pos_buf_size=32768"),\n')
    replace(path, '  Check(minijail_bind(jail, root.c_str(), "/", 0), "read-only runtime");\n',
            '  Check(minijail_bind(jail, root.c_str(), "/", 0), "read-only runtime");\n'
            '  if (browser) {\n'
            '    if (!art_gpu::Verify(kArtGpuPath, kArtGpuBytes, kArtGpuHash)) Die("verified art GPU driver");\n'
            '    Check(minijail_bind(jail, kArtGpuPath, "/usr/lib/libvulkan_freedreno.so", 0), "read-only art GPU driver");\n'
            '    fprintf(stderr, "AERA art: verified device GPU %s; read-only browser binding prepared\\n", kArtGpuHashHex);\n'
            '  }\n')
    replace(android / "bootable/recovery/aeraui/Android.bp",
            '    static_libs: ["libminijail", "libcap"],',
            '    static_libs: ["libminijail", "libcap", "libcrypto_static"],')
