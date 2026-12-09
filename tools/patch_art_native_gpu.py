"""Apply the PYB110 renderer's narrowly scoped vendor ABI wiring."""
from pathlib import Path


def replace_exact(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text:
        return
    if text.count(old) != 1:
        raise ValueError(f"PYB110 renderer anchor changed: {path}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def patch(root: Path) -> None:
    renderer = root / "aeraui/core/gpu_renderer.cpp"
    includes = '#include <android/log.h>\n'
    replace_exact(renderer, includes,
                  includes + '#include <android/dlext.h>\n#include <cstdlib>\n')
    bridge = Path(__file__).with_name("art_gpu_hash_bridge.inc").read_text(encoding="utf-8")
    anchor = "namespace aeraui {\n"
    replace_exact(renderer, anchor, bridge + "\n" + anchor)
    replace_exact(renderer,
                  'constexpr char kNativeWindowLibrary[] = "/vendor/lib64/libnativewindow.so";',
                  'constexpr char kNativeWindowLibrary[] = "/vendor/art-abi/lib64/libnativewindow.so";')
    anchor = "  egl_library_ = dlopen(kEglDriver, RTLD_NOW | RTLD_GLOBAL);"
    replace_exact(renderer, anchor, """  if (access("/vendor/etc/display/formats.json", R_OK) != 0 ||
      !PrepareArtGpuHash()) {
    __android_log_print(ANDROID_LOG_WARN, kLogTag,
                        "PYB110 graphics prerequisites unavailable; using software");
    return false;
  }
""" + anchor)
    anchor = "LOCAL_MODULE := recovery\n"
    replace_exact(root / "Android.mk", anchor, anchor +
                  "LOCAL_LDFLAGS += -Wl,--export-dynamic-symbol=_ZNSt3__113__hash_memoryEPKvm\n")
    anchor = "service recovery /system/bin/recovery\n"
    replace_exact(root / "etc/init.rc", anchor, anchor +
                  "    setenv LD_LIBRARY_PATH /system/lib64:/vendor/lib64:/vendor/lib64/egl:"
                  "/vendor/lib64/hw:/vendor/aera-art-gpu/lib64\n")

    anchor = "  next_buffer_ = 1U - index;\n"
    replace_exact(renderer, anchor, """  static bool first_panel_frame = true;
  if (first_panel_frame) {
    const auto* gpu = reinterpret_cast<const char*>(glGetString(GL_RENDERER));
    __android_log_print(ANDROID_LOG_INFO, kLogTag,
                        "PYB110 native GPU panel frame: %s, %dx%d",
                        gpu ? gpu : "unknown", width_, height_);
    first_panel_frame = false;
  }
""" + anchor)
