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
\t[ -f recovery.cpio ] && [ -f recovery.cpio.sig ] || abort "The signed recovery.cpio payload is missing."
\thelper="$EX_DIR/META-INF/com/google/android/aera-vendorboot-update"
\t[ -f "$helper" ] || abort "The native vendor_boot updater is missing."
\tchmod 0755 "$helper" || abort "Cannot prepare the native vendor_boot updater."
\tui_print "- Updating recovery in the current vendor_boot slot..."
\t"$helper" --install "$EX_DIR/recovery.cpio" "$EX_DIR/recovery.cpio.sig" >"$EX_DIR/vendor_boot-update.log" 2>&1 || {
\t    cat "$EX_DIR/vendor_boot-update.log" >&2
\t    abort "The current-slot vendor_boot update did not complete. Check the update log."
\t}
\tui_print "- The current vendor_boot was backed up and its updated recovery verified."
\treturn
}
'''
    text = text[:begin] + replacement.rstrip("\n") + text[end:]
    match = re.search(r'^Install_Recovery\(\) \{\n.*?^\}', text, re.MULTILINE | re.DOTALL)
    if match is None:
        raise ValueError("The native recovery installer dispatch changed")
    text = text[:match.start()] + 'Install_Recovery() {\n\tAB_Install_Recovery\n}' + text[match.end():]
    text = re.sub(r'^AERA_RESET_SETTINGS="[^"]*"$', 'AERA_RESET_SETTINGS="disabled"', text, flags=re.MULTILINE)
    source.write_text(text, encoding="utf-8", newline="\n")


def main():
    directory = Path(sys.argv[1]) / "META-INF/com/google/android"
    for name in ("update-binary", "aera-installer"):
        path = directory / name
        if not path.is_file():
            raise ValueError("Missing installer entry: " + name)
        patch(path)


if __name__ == "__main__":
    main()
