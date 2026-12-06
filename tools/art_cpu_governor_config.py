import hashlib

PATH = "init.recovery.qcom.rc"
WRITES = b"".join(b"    write /sys/devices/system/cpu/cpufreq/policy" + str(policy).encode() + b"/scaling_governor walt\n" for policy in (0, 3, 6))


def validate(before, after):
    if before.count(b"\non init\n") != 1 or b"scaling_governor" in before:
        raise ValueError("The native governor initialization differs from the validated source")
    expected = before.replace(b"\non init\n", b"\non init\n" + WRITES, 1)
    if after != expected:
        raise ValueError("The governor update changes more than the three validated walt writes")
    return {"path": PATH, "before_sha256": hashlib.sha256(before).hexdigest(),
            "after_sha256": hashlib.sha256(after).hexdigest(), "governor": "walt", "policies": [0, 3, 6]}
