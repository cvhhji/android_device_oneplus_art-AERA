import copy
import hashlib
import json

PATH = "vendor/etc/aera-runtime.json"
ROOTS = {
    "libagm_mixer_plugin.so", "libagm_pcm_plugin.so", "libstream_pcm.so",
    "libsession_pcm.so", "libsession_pcm_config.so", "libdev_handset.so",
    "libtinycompress_module_agm.so", "libopluspal.so",
}
CONFIGS = {"mixer_paths.xml", "resourcemanager.xml", "usecaseKvManager.xml"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(before, after):
    if not 0 < len(before) <= 1024 * 1024 or not 0 < len(after) <= 1024 * 1024:
        raise ValueError("The audio runtime configuration size differs")
    original, updated = json.loads(before), json.loads(after)
    if original.get("version") != 1 or original.get("name") != "art":
        raise ValueError("The native runtime configuration is not the art schema")
    left, right = copy.deepcopy(original), copy.deepcopy(updated)
    expected = {
        "elf_roots": [{"source": "vendor", "path": "lib64/" + name} for name in sorted(ROOTS)],
        "allowed_targets": ["/odm/etc/" + name for name in sorted(CONFIGS)],
        "bindings": [{"from": "odm/etc/" + name, "to": "/odm/etc/" + name} for name in sorted(CONFIGS)],
    }
    encode = lambda item: json.dumps(item, sort_keys=True, separators=(",", ":"))
    for name, additions in expected.items():
        old = left["phases"]["post-decrypt"].pop(name)
        new = right["phases"]["post-decrypt"].pop(name)
        old_keys, new_keys = [encode(item) for item in old], [encode(item) for item in new]
        added = {encode(item) for item in additions}
        if (len(old_keys) != len(set(old_keys)) or len(new_keys) != len(set(new_keys))
                or added & set(old_keys) or set(new_keys) - set(old_keys) != added
                or [item for item in new_keys if item not in added] != old_keys):
            raise ValueError("The audio configuration changes exceed the validated " + name)
    if left != right:
        raise ValueError("An unrelated runtime setting changed during audio assembly")
    return {"path": PATH, "before_sha256": digest(before), "after_sha256": digest(after),
            "scope": "validated audio plugin roots and original ODM route paths",
            "added_plugin_roots": sorted(ROOTS), "added_odm_configs": sorted(CONFIGS)}
