from pathlib import Path


def replace_exact(text: str, old: str, new: str, path: Path) -> str:
    if text.count(new) == 1 and old not in text.replace(new, "", 1):
        return text
    if text.count(old) != 1:
        raise ValueError(f"PYB110 renderer anchor changed: {path}")
    return text.replace(old, new, 1)


def patch(root: Path) -> None:
    renderer = root / "aeraui/core/gpu_renderer.cpp"
    paths = (renderer, root / "Android.mk", root / "etc/init.rc", root / "twrp.cpp")
    original = {path: path.read_text(encoding="utf-8") for path in paths}
    pending = original.copy()

    def replace(path, old, new):
        pending[path] = replace_exact(pending[path], old, new, path)

    includes = '#include <android/log.h>\n'
    replace(renderer, includes,
                  includes + '#include <android/dlext.h>\n#include <cstdlib>\n')
    bridge = Path(__file__).with_name("art_gpu_hash_bridge.inc").read_text(encoding="utf-8")
    anchor = "namespace aeraui {\n"
    replace(renderer, anchor, bridge + "\n" + anchor)
    replace(renderer,
                  'constexpr char kNativeWindowLibrary[] = "/vendor/lib64/libnativewindow.so";',
                  'constexpr char kNativeWindowLibrary[] = "/vendor/art-abi/lib64/libnativewindow.so";')
    anchor = "  egl_library_ = dlopen(kEglDriver, RTLD_NOW | RTLD_GLOBAL);"
    replace(renderer, anchor, """  if (access("/vendor/etc/display/formats.json", R_OK) != 0 ||
      access("/vendor/aera-art-gpu/lib64/libllvm-qgl.so", R_OK) != 0 ||
      !PrepareArtGpuHash()) {
    __android_log_print(ANDROID_LOG_WARN, kLogTag,
                        "PYB110 graphics prerequisites unavailable; using software");
    return false;
  }
""" + anchor)
    anchor = "  auto allocate_buffer = reinterpret_cast<AllocateHardwareBuffer>(\n"
    replace(renderer, anchor, """  if (!PrepareArtGpuCompiler()) {
    Shutdown();
    return false;
  }

""" + anchor)
    fallback = '''  // Some recovery device trees package the matching native-window runtime in
  // /system as well: inspecting Android's vendor partition temporarily hides
  // the ramdisk copy. Keep the existing vendor runtime as the first choice.
  if (nativewindow_library_ == nullptr) {
    nativewindow_library_ = dlopen("/system/lib64/libnativewindow.so",
                                 RTLD_NOW | RTLD_GLOBAL);
  }
'''
    text = pending[renderer]
    if fallback in text:
        pending[renderer] = text.replace(fallback, "", 1)
    elif '/system/lib64/libnativewindow.so' in text:
        raise ValueError("The pinned native-window fallback changed")
    anchor = "LOCAL_MODULE := recovery\n"
    replace(root / "Android.mk", anchor, anchor +
                  "LOCAL_LDFLAGS += -Wl,--export-dynamic-symbol=_ZNSt3__113__hash_memoryEPKvm\n")
    anchor = "service recovery /system/bin/recovery\n"
    replace(root / "etc/init.rc", anchor, anchor +
                  "    setenv LD_LIBRARY_PATH /system/lib64:/vendor/lib64:/vendor/lib64/egl:"
                  "/vendor/lib64/hw:/vendor/aera-art-gpu/lib64\n")
    anchor = "\tgui_init();\n"
    replace(root / "twrp.cpp", anchor, """\tif (TWFunc::Exec_Cmd("/system/bin/sh /system/bin/aera-art-graphics") != 0) {
\t\tLOGINFO("ART graphics runtime unavailable; using software rendering.\\n");
\t}
""" + anchor)

    anchor = "  next_buffer_ = 1U - index;\n"
    replace(renderer, anchor, """  static bool first_panel_frame = true;
  if (first_panel_frame) {
    const auto* gpu = reinterpret_cast<const char*>(glGetString(GL_RENDERER));
    __android_log_print(ANDROID_LOG_INFO, kLogTag,
                        "PYB110 native GPU panel frame: %s, %dx%d",
                        gpu ? gpu : "unknown", width_, height_);
    first_panel_frame = false;
  }
""" + anchor)
    for path in paths:
        if pending[path] != original[path]:
            path.write_text(pending[path], encoding="utf-8", newline="\n")
