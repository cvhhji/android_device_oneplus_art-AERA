from pathlib import Path
import shutil


def patch(android):
    root = Path(android) / "bootable/recovery/aeraui/core"
    shutil.copyfile(Path(__file__).with_name("art_interaction_baseline.hpp"), root / "art_interaction_baseline.hpp")
    path = root / "runner.cpp"
    text = path.read_text(encoding="utf-8")
    replacements = (
        ('#include "operation_affinity.hpp"\n', '#include "operation_affinity.hpp"\n#include "art_interaction_baseline.hpp"\n'),
        ('    InteractionBoost performance;\n    performance.Boost();',
         '    InteractionBoost performance;\n    performance.Boost();\n'
         '    const uint64_t startup_boost_deadline_ms = MonotonicMilliseconds() + 10000;'),
        ('        if (!backend_ready_sent)\n            performance.Boost();',
         '        if (!backend_ready_sent && MonotonicMilliseconds() < startup_boost_deadline_ms)\n'
         '            performance.Boost();'),
        ('ReadControl(kPrimeMaxFrequency, &boost_cpu_min_);',
         'ReadControl(kPrimeMaxFrequency, &boost_cpu_min_) &&\n'
         '                art_boost::RememberBaseline("/tmp/aera-ui-cpu-min-baseline", &original_cpu_min_);'),
        ('ReadControl(kGpuPowerLevelCount, &levels);',
         'ReadControl(kGpuPowerLevelCount, &levels) &&\n'
         '                art_boost::RememberBaseline("/tmp/aera-ui-gpu-min-baseline", &original_gpu_level_);'),
    )
    for before, after in replacements:
        if after in text:
            continue
        if text.count(before) != 1:
            raise ValueError("The pinned interaction boost integration changed")
        text = text.replace(before, after, 1)
    marker = "        /* Boot and decryption have no continuous touch stream"
    if marker in text:
        start = text.index(marker)
        end = text.index("        if (!backend_ready_sent", start)
        text = text[:start] + text[end:]
    path.write_text(text, encoding="utf-8", newline="\n")
