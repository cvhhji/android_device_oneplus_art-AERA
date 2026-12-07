import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request

from patch_art_browser_cgroups import patch as patch_cgroups
from patch_art_browser_gpu import prepare as prepare_gpu


def run(arguments, cwd=None, output=None):
    subprocess.run([str(value) for value in arguments], cwd=cwd, check=True, stdout=output)


root = Path.cwd()
out = root / "browser-vpc-test"
out.mkdir()
work = out / "sources"
work.mkdir()
android = work / "android"
browser = android / "bootable/recovery/aeraui/features/browser"
browser.mkdir(parents=True)
recovery = "1cabc50919d2587ba986f679f946f52963130fc1"
source_hashes = {}
for name in ("jail_main.cpp", "jail_policy.hpp", "web_scene.cpp", "session.hpp", "session.cpp", "../Android.bp"):
    relative = "aeraui/Android.bp" if name == "../Android.bp" else "aeraui/features/browser/" + name
    request = urllib.request.Request("https://raw.githubusercontent.com/AERA-Recovery/android_bootable_recovery/"
        + recovery + "/" + relative, headers={"User-Agent": "AERA-cloud-diagnostic"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read()
    target = android / "bootable/recovery" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    source_hashes[relative] = hashlib.sha256(data).hexdigest()
prepare_gpu(android)
patch_cgroups(browser / "jail_main.cpp")
for script in ("patch_aera_browser_fonts.py", "patch_aera_network_fallback.py"):
    run([sys.executable, root / "tools" / script, android])
original = (browser / "jail_main.cpp").read_text()
anchor = '    const_cast<char *>("ZINK_DEBUG=sync,flushsync"),\n'
addition = '    const_cast<char *>("FD_DEV_FEATURES=sysmem_vpc_pos_buf_size=65536:sysmem_vpc_bv_pos_buf_size=32768"),\n'
assert original.count(anchor) == 1
updated = original.replace(anchor, anchor + addition, 1)
(out / "jail_main.before.cpp").write_text(original)
(browser / "jail_main.cpp").write_text(updated)
(out / "launcher.diff").write_text("".join(difflib.unified_diff(original.splitlines(True), updated.splitlines(True),
    fromfile="jail_main.before.cpp", tofile="jail_main.after.cpp")))

dependencies = {
    "minijail": ("https://android.googlesource.com/platform/external/minijail", "c6fe710936b84753b99e6d0e9ea634109272f307"),
    "libcap": ("https://android.googlesource.com/platform/external/libcap", "07f005558ad4ba9a3c1271a5458e09878e6d81a7"),
    "boringssl": ("https://android.googlesource.com/platform/external/boringssl", "ecc1358826150d6a1851c517c325b0e6c0e1b8be"),
}
for name, (url, revision) in dependencies.items():
    target = work / name
    run(["git", "init", target])
    run(["git", "-C", target, "fetch", "--depth=1", url, revision])
    run(["git", "-C", target, "checkout", "--detach", "FETCH_HEAD"])
    assert subprocess.check_output(["git", "-C", str(target), "rev-parse", "HEAD"], text=True).strip() == revision

ndk = Path(os.environ.get("ANDROID_NDK_LATEST_HOME") or os.environ["ANDROID_NDK_HOME"])
toolchain = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
cc = toolchain / "aarch64-linux-android35-clang"
cxx = toolchain / "aarch64-linux-android35-clang++"
crypto = work / "boringssl"
crypto_build = work / "boringssl-build"
crypto_cmake = crypto / "CMakeLists.txt"
crypto_cmake_source = crypto_cmake.read_text()
assert crypto_cmake_source.count("set(CMAKE_CXX_STANDARD 14)") == 1
crypto_cmake.write_text(crypto_cmake_source.replace("set(CMAKE_CXX_STANDARD 14)", "set(CMAKE_CXX_STANDARD 17)", 1))
run(["cmake", "-S", crypto, "-B", crypto_build, "-GNinja", "-DCMAKE_BUILD_TYPE=Release",
     "-DCMAKE_TOOLCHAIN_FILE=" + str(ndk / "build/cmake/android.toolchain.cmake"),
     "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-35", "-DBUILD_SHARED_LIBS=OFF", "-DBUILD_TESTING=OFF"])
run(["cmake", "--build", crypto_build, "--target", "crypto", "--parallel", "4"])
cap = work / "libcap"
mini = work / "minijail"
generated = work / "generated"
generated.mkdir()
securebits_url = ("https://raw.githubusercontent.com/AERA-Recovery/android_bionic/"
    "33fcbd9974be3b3b2899a484f8c0cb8dfa2d5e82/libc/kernel/uapi/linux/securebits.h")
with urllib.request.urlopen(securebits_url, timeout=30) as response:
    securebits_header = response.read()
(generated / "linux").mkdir()
(generated / "linux/securebits.h").write_bytes(securebits_header)
with (generated / "cap_names.list.h").open("w") as output:
    run(["awk", "-f", cap / "generate_cap_names_list.awk", cap / "libcap/include/uapi/linux/capability.h"], output=output)
run(["cc", "-I" + str(generated), cap / "libcap/_makenames.c", "-o", generated / "makenames"])
with (generated / "cap_names.h").open("w") as output:
    run([generated / "makenames"], output=output)
for item in ("syscalls", "constants"):
    preprocessed = generated / (item + ".i")
    with preprocessed.open("w") as output:
        run([cc, "-I" + str(generated), "-dD", "-E", mini / ("gen_" + item + ".c")], output=output)
    run(["sh", mini / ("gen_" + item + ".sh"), preprocessed, generated / ("lib" + item + ".c")])
objects = []
flags = ["-O2", "-D_GNU_SOURCE", "-D_FILE_OFFSET_BITS=64", "-DALLOW_DEBUG_LOGGING", "-DALLOW_DUPLICATE_SYSCALLS",
         '-DDEFAULT_PIVOT_ROOT="/var/empty"', '-DBINDMOUNT_ALLOWED_PREFIXES=""',
         "-I" + str(mini), "-I" + str(cap / "libcap/include"), "-I" + str(generated)]
sources = [mini / name for name in ("bpf.c", "landlock_util.c", "libminijail.c", "signal_handler.c", "syscall_filter.c",
    "syscall_wrapper.c", "system.c", "util.c")]
sources += [cap / "libcap" / name for name in ("cap_alloc.c", "cap_extint.c", "cap_file.c", "cap_flag.c", "cap_proc.c", "cap_text.c")]
sources += [generated / "libsyscalls.c", generated / "libconstants.c"]
for source in sources:
    target = generated / (source.stem + ".o")
    run([cc, *flags, "-c", source, "-o", target])
    objects.append(target)
binary = out / "aera-browser-jail"
run([cxx, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-static", "-static-libstdc++",
     "-I" + str(mini), "-I" + str(crypto / "src/include"), browser / "jail_main.cpp", *objects,
     crypto_build / "libcrypto.a", "-llog", "-o", binary])
run([toolchain / "llvm-strip", "--strip-unneeded", binary])
with (out / "elf.txt").open("w") as output:
    run([toolchain / "llvm-readelf", "-h", "-l", "-d", binary], output=output)
elf = (out / "elf.txt").read_text()
assert "AArch64" in elf and "INTERP" not in elf and "(NEEDED)" not in elf
policy = (browser / "jail_policy.hpp").read_bytes()
report = {"source_commit": os.environ["GITHUB_SHA"], "recovery_commit": recovery, "upstream_files": source_hashes,
    "dependencies": dependencies, "before_sha256": hashlib.sha256(original.encode()).hexdigest(),
    "after_sha256": hashlib.sha256(updated.encode()).hexdigest(), "policy_sha256": hashlib.sha256(policy).hexdigest(),
    "driver_sha256": json.loads((root / "prebuilt/art-browser-gpu/metadata.json").read_text())["library_sha256"],
    "library_guard_preserved": True, "signed_runtime_modified": False, "full_recovery_build": False,
    "added_environment": addition.strip(), "ndk_revision": (ndk / "source.properties").read_text(),
    "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest()}
report["boringssl_build_standard"] = "C++17, matching the pinned headers"
report["securebits_header"] = {"url": securebits_url, "sha256": hashlib.sha256(securebits_header).hexdigest()}
(out / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
(out / "SOURCE_COMMIT").write_text(os.environ["GITHUB_SHA"] + "\n")
(out / "SHA256SUMS").write_text(report["binary_sha256"] + "  aera-browser-jail\n")
for name in ("jail_main.cpp", "jail_policy.hpp", "art_gpu.hpp", "art_gpu_verify.hpp"):
    shutil.copyfile(browser / name, out / name)
for name, filenames in (("minijail", ("LICENSE", "NOTICE")), ("libcap", ("NOTICE",)), ("boringssl", ("NOTICE",))):
    for filename in filenames:
        shutil.copyfile(work / name / filename, out / (name + "-" + filename))
shutil.rmtree(work)
