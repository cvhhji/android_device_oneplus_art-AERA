from pathlib import Path
import sys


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
            'if name.endswith(".so"):\n            by_basename.setdefault',
            'if name.endswith(".so") and not name.startswith("vendor/art-abi/"):\n            by_basename.setdefault')
    if sys.argv[2:] == ["--runtime-only"]:
        return
    replace(android / "build/make/core/Makefile",
            '\t$(MKBOOTFS) -d $(TARGET_OUT) $(2) | $(COMPRESSION_COMMAND) > $$@',
            '\t$$(MKBOOTFS) -d $(TARGET_OUT) $(2) | $(COMPRESSION_COMMAND) > $$@')
    replace(root / "aera_abl.cpp", '{"abl_a", "abl_b", "abl"}',
            '{"uefi_a", "uefi_b", "uefi"}')
    print("art runtime compression isolates its post-extraction OEM ABI; bootloader inspection uses UEFI partitions")


if __name__ == "__main__":
    main()
