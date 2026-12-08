from pathlib import Path
import re


def patch(android):
    path = Path(android) / "bootable/recovery/aeraui/core/runner.cpp"
    text = path.read_text(encoding="utf-8")
    marker = "    cpu_set_t art_original_affinity{};"
    if marker in text:
        if "InteractionBoost" in text or "scaling_min_freq" in text or "min_pwrlevel" in text:
            raise ValueError("Partially applied art governor integration")
        return
    start = text.index("constexpr char kPrimeMinFrequency[] =")
    end = text.index("uint64_t MonotonicMilliseconds()", start)
    text = text[:start] + text[end:]
    start = text.index("bool ReadControl(")
    end = text.index("std::atomic<bool> gBackendReady", start)
    text = text[:start] + text[end:]
    before = "    InteractionBoost performance;\n    performance.Boost();"
    after = (marker + "\n"
        "    if (sched_getaffinity(0, sizeof(art_original_affinity), &art_original_affinity) == 0)\n"
        "        operation_affinity::Remember(art_original_affinity);")
    if text.count(before) != 1:
        raise ValueError("The pinned art UI affinity initialization changed")
    text = text.replace(before, after, 1)
    gate = "        if (!backend_ready_sent)\n            performance.Boost();"
    if text.count(gate) != 1:
        raise ValueError("The pinned startup boost gate changed")
    text = text.replace(gate, "", 1)
    marker_start = "        /* Boot and decryption have no continuous touch stream"
    if marker_start in text:
        start = text.index(marker_start)
        end = text.index("        if (hardware.power_down", start)
        text = text[:start] + text[end:]
    text = text.replace("InteractionBoost& performance,\n                 ", "")
    text = text.replace("InteractionBoost& performance,\n                  ", "")
    text = text.replace("engine, performance, hardware", "engine, hardware")
    text = re.sub(r"performance\.(?:Boost|BoostFor|Update)\([^;]*\);", "", text)
    if "performance" in text or "InteractionBoost" in text or "scaling_min_freq" in text or "min_pwrlevel" in text:
        raise ValueError("An art manual frequency boost remains")
    text = "\n".join(line.rstrip() for line in text.splitlines()) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
