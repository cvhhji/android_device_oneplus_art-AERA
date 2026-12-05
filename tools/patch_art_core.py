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
    root = Path(sys.argv[1]) / "bootable/recovery"
    replace(root / "runtime_compression/pack_ramdisk.py",
            '"aera-device-runtime/", "vendor/aera-stock-lib64/",',
            '"aera-device-runtime/", "vendor/art-abi/", "vendor/aera-stock-lib64/",')
    replace(root / "aera_abl.cpp", '{"abl_a", "abl_b", "abl"}',
            '{"uefi_a", "uefi_b", "uefi"}')
    print("art runtime compression includes its OEM ABI; bootloader inspection uses UEFI partitions")


if __name__ == "__main__":
    main()
