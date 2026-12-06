import hashlib

PATHS = ("system/etc/twrp.flags",)
DEVICES = {
    "/data": ("f2fs", "/dev/block/by-name/userdata"),
    "/vendor_boot": ("emmc", "/dev/block/by-name/vendor_boot"),
    "/boot": ("emmc", "/dev/block/by-name/boot"),
    "/init_boot": ("emmc", "/dev/block/by-name/init_boot"),
}


def validate(before, after):
    rows = before.decode("utf-8").splitlines()
    expected = []
    seen = set()
    for row in rows:
        mount, flags = row.split(" ", 1)
        if mount not in DEVICES or mount in seen or not flags.startswith("flags="):
            raise ValueError("The native backup flags differ from the validated legacy format")
        seen.add(mount)
        filesystem, device = DEVICES[mount]
        expected.append(f"{mount} {filesystem} {device} {flags}\n")
    if seen != set(DEVICES) or after != "".join(expected).encode():
        raise ValueError("The backup flags update changes more than the four validated device fields")
    return {"paths": list(PATHS), "directory_alias": {"etc": "/system/etc"}, "before_sha256": hashlib.sha256(before).hexdigest(),
            "after_sha256": hashlib.sha256(after).hexdigest(), "scope": "explicit filesystem and block device for the four existing backup entries"}
