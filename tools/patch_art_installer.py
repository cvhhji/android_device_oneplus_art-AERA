from pathlib import Path
import re
import sys


def patch(source):
    text = source.read_text(encoding="utf-8")
    if not re.search(r'^TARGET_DEVICE="art"$', text, re.MULTILINE):
        raise ValueError("Refusing an installer that does not target art")
    match = re.search(r'^AB_Install_Recovery\(\) \{\n.*?^\}', text, re.MULTILINE | re.DOTALL)
    if match is None:
        raise ValueError("Vendor boot installer function changed")
    begin, end = match.span()
    replacement = '''AB_Install_Recovery() {
\tcd "$EX_DIR" || abort "Cannot access the extracted AERA package."
\t[ "$AERA_VENDOR_BOOT_RECOVERY" = 1 ] || abort "This art package requires vendor_boot."
\t[ -f recovery.img ] || abort "The AERA vendor_boot image is missing."
\t[ "$(head -c 8 recovery.img)" = VNDRBOOT ] || abort "Expected an art vendor_boot image."
\ttmp=$($GETPROP ro.boot.slot_suffix)
\tcase "$tmp" in
\t    _a|_b) ;;
\t    *)
\t        tmp=$($GETPROP ro.boot.slot)
\t        case "$tmp" in
\t            a|b) tmp="_$tmp" ;;
\t            *) abort "Cannot determine the booted slot; no partition was written." ;;
\t        esac
\t        ;;
\tesac
\tPART="/dev/block/by-name/vendor_boot$tmp"
\t[ -b "$PART" ] || PART="/dev/block/bootdevice/by-name/vendor_boot$tmp"
\t[ -b "$PART" ] || abort "The booted vendor_boot partition is missing."
\tpart_size=$(blockdev --getsize64 "$PART") || abort "Cannot read vendor_boot size."
\trec_size=$(FileSize recovery.img)
\t[ "$part_size" = 100663296 ] && [ "$rec_size" = 100663296 ] || abort "Unexpected art vendor_boot size."
\tui_print "- Installing AERA into vendor_boot$tmp only..."
\tblockdev --setrw "$PART" || abort "Cannot open the booted vendor_boot partition."
\tpackage_extract_file recovery.img "$PART" || abort "Writing the booted vendor_boot partition failed."
\treturn
}
'''
    source.write_text(text[:begin] + replacement + text[end:], encoding="utf-8", newline="\n")


def main():
    directory = Path(sys.argv[1]) / "META-INF/com/google/android"
    for name in ("update-binary", "aera-installer"):
        path = directory / name
        if not path.is_file():
            raise ValueError("Missing installer entry: " + name)
        patch(path)


if __name__ == "__main__":
    main()
