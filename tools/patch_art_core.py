from pathlib import Path
import sys
from patch_art_tftp import patch as patch_tftp
from patch_art_browser_cgroups import patch as patch_browser_cgroups
from patch_art_browser_gpu import prepare as prepare_browser_gpu
from patch_art_draw_bounds import patch as patch_draw_bounds
from patch_ui_interaction_policy import patch as patch_cpu_policy
from patch_art_browser_input import patch as patch_browser_input
from patch_art_native_gpu import patch as patch_native_gpu
from patch_gpu_present_pipeline import patch as patch_gpu_present_pipeline


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    if new in text:
        return
    if text.count(old) != 1:
        raise ValueError("art source integration changed: " + str(path))
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def main():
    android = Path(sys.argv[1])
    root = android / "bootable/recovery"
    replace(root / "runtime_compression/pack_ramdisk.py",
            '"aera-device-runtime/", "vendor/aera-stock-lib64/",',
            '"aera-device-runtime/", "vendor/art-abi/", "sbin/", "vendor/aera-stock-lib64/",')
    replace(root / "runtime_compression/pack_ramdisk.py",
            '"system/etc/terminfo/",',
            '"system/etc/terminfo/", "system/etc/aera-browser-gpu/", "system/etc/aera/",')
    replace(root / "runtime_compression/pack_ramdisk.py",
            '"system/bin/sh", "system/bin/adbd", "system/bin/logd",\n',
            '"system/bin/sh", "system/bin/adbd",\n')
    replace(root / "runtime_compression/pack_ramdisk.py",
            '"system/bin/ueventd", "system/bin/servicemanager",\n'
            '              "system/bin/hwservicemanager", "system/bin/vndservicemanager"}',
            '"system/bin/ueventd"}')
    replace(root / "runtime_compression/pack_ramdisk.py",
            '[str(xz), "-9", "--threads=1", "--check=crc64", "-c"]',
            '[str(xz), "--threads=1", "--check=crc64", "--lzma2=preset=9e,lc=2,lp=2,dict=64MiB", "-c"]')
    replace(root / "runtime_compression/pack_ramdisk.py", 'import io\n', 'import io\nimport os\n')
    replace(root / "runtime_compression/pack_ramdisk.py", '    xz = next((parent / ',
            '    xz = pathlib.Path(os.environ["AERA_PACKAGING_XZ"]) if os.environ.get("AERA_PACKAGING_XZ") else next((parent / ')
    replace(root / "runtime_compression/pack_ramdisk.py",
            'if name.endswith(".so"):\n            by_basename.setdefault',
            'if name.endswith(".so") and not name.startswith("vendor/art-abi/"):\n            by_basename.setdefault')
    replace(root / "runtime_compression/pack_ramdisk.py",
            '    entries = parse_cpio(data)\n    files = prepare_bootstrap(entries)',
            '    entries = [entry for entry in parse_cpio(data) if entry.name not in {\n'
            '        "vendor/etc/vintf/manifest/se_omapi.xml",\n'
            '        "vendor/etc/vintf/manifest/android.hardware.wifi.supplicant.xml",\n'
            '    }]\n'
            '    for entry in entries:\n'
            '        if entry.name.startswith("vendor/art-abi/bin/") and stat.S_ISREG(entry.fields[1]):\n'
            '            entry.fields[1] = stat.S_IFREG | 0o755\n'
            '    files = prepare_bootstrap(entries)')
    if sys.argv[2:] == ["--runtime-only"]:
        return
    patch_native_gpu(root)
    patch_gpu_present_pipeline(android)
    prepare_browser_gpu(android)
    patch_browser_input(android)
    patch_draw_bounds(android)
    patch_cpu_policy(android)
    replace(android / "vendor/recovery/aera_soong_config.mk",
            "    AERA_UI_ADAPTIVE_RESOLUTION \\\n",
            "    AERA_UI_ADAPTIVE_RESOLUTION \\\n    AERA_DRM_FIXED_REFRESH_RATE \\\n")
    patch_tftp(android / "external/aera_tqftpserv/tqftpserv.c")
    patch_browser_cgroups(root / "aeraui/features/browser/jail_main.cpp")
    replace(android / "external/boringssl/Android.bp",
            '    name: "libcrypto_static",\n    visibility: [',
            '    name: "libcrypto_static",\n    recovery_available: true,\n    visibility: [\n'
            '        "//device/oneplus/art/vendor_boot_update",\n'
            '        "//bootable/recovery/aeraui",')
    for service, arguments in (("keystore2", " /tmp/misc/keystore"), ("se_omapi", "")):
        command = f"service {service} /system/bin/{service}{arguments}\n"
        replace(root / f"etc/init/{service}.rc",
                f"on late-init\n    start {service}\n\n{command}",
                command + "    disabled\n")
    replace(android / "system/sepolicy/private/access_vectors",
            "\tmodule_load\n}", "\tmodule_load\n\tfirmware_load\n}")
    replace(android / "system/sepolicy/private/kernel.te",
            "typeattribute kernel coredomain;\n",
            "typeattribute kernel coredomain;\nallow kernel self:system firmware_load;\n")
    replace(android / "build/make/core/Makefile",
            '\t$(MKBOOTFS) -d $(TARGET_OUT) $(2) | $(COMPRESSION_COMMAND) > $$@',
            '\t$$(MKBOOTFS) -d $(TARGET_OUT) $(2) | $(COMPRESSION_COMMAND) > $$@')
    replace(root / "aera_abl.cpp", '{"abl_a", "abl_b", "abl"}',
            '{"uefi_a", "uefi_b", "uefi"}')
    replace(android / "system/security/keystore2/src/globals.rs",
            'Some(400) | Some(300) | Some(200) => {',
            'Some(500) | Some(400) | Some(300) | Some(200) => {')
    replace(android / "system/security/keystore2/src/shared_secret_negotiation.rs",
            'pub fn perform_shared_secret_negotiation() {\n    std::thread::spawn(|| {',
            'pub fn perform_shared_secret_negotiation() {\n'
            '    let _ = rustutils::system_properties::write("vendor.aera.art.shared_secret_ready", "0");\n'
            '    std::thread::spawn(|| {')
    replace(android / "system/security/keystore2/src/shared_secret_negotiation.rs",
            '    if let Err(e) = negotiation_result {',
            '    let readiness = if negotiation_result.is_ok() { "1" } else { "failed" };\n'
            '    if let Err(error) = rustutils::system_properties::write("vendor.aera.art.shared_secret_ready", readiness) {\n'
            '        log::error!("Cannot report art shared secret readiness: {:?}", error);\n'
            '    }\n'
            '    if let Err(e) = negotiation_result {')
    replace(root / "partitionmanager.cpp",
            '\tif (Decrypt_Data && Decrypt_Data->Is_Encrypted && !Decrypt_Data->Is_Decrypted) {\n\t\tSet_Crypto_State();',
            '\tif (Decrypt_Data && Decrypt_Data->Is_Encrypted && !Decrypt_Data->Is_Decrypted) {\n'
            '\t\tproperty_set("ctl.start", "prepdecrypt.vendor");\n'
            '\t\tif (!android::base::WaitForProperty("vendor.aera.art.crypto_ready", "true", std::chrono::seconds(45))) {\n'
            '\t\t\tLOGERR("art hardware encryption services did not become ready; data remains encrypted.\\n");\n'
            '\t\t\treturn;\n'
            '\t\t}\n'
            '\t\tTWFunc::Fixup_Time_On_Boot("/mnt/vendor/persist/time/");\n'
            '\t\tSet_Crypto_State();')
    replace(root / "twrp.cpp",
            '  \tTWFunc::Reset_Clock();\n',
            '  \tif (time(nullptr) < 1577836800) TWFunc::Reset_Clock();\n')
    replace(root / "twrp-functions.cpp",
            'std::vector<string> governors = {"schedutil", "interactive", "ondemand", "conservative"};',
            'std::vector<string> governors = {"walt", "schedutil", "interactive", "ondemand", "conservative"};')
    replace(root / "twrp.cpp",
            '  \tTWFunc::OrangeFox_Startup();\n',
            '  \tTWFunc::OrangeFox_Startup();\n'
            '\tDataManager::SetValue("tw_mtp_enabled", 1);\n'
            '\tLOGINFO("art USB: MTP is enabled by default.\\n");\n')
    print("art runtime compression isolates its post-extraction OEM ABI; bootloader inspection uses UEFI partitions")


if __name__ == "__main__":
    main()
