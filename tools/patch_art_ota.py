from pathlib import Path
import sys


def once(text, old, new):
    if new in text:
        return text
    if text.count(old) != 1:
        raise ValueError("The pinned art OTA integration changed: " + old[:100])
    return text.replace(old, new, 1)


def main():
    root = Path(sys.argv[1]) / "bootable/recovery"
    update = root / "aeraui/features/update"
    (update / "art_vendorboot_runner.hpp").write_bytes(Path(__file__).with_name("art_vendorboot_runner.hpp").read_bytes())
    header = update / "update_manager.hpp"
    text = header.read_text()
    text = once(text, "  std::string fallback_url;", "  std::string fallback_url;\n  std::string signature_url;\n  std::string signature_fallback_url;")
    header.write_text(text, newline="\n")
    path = update / "update_manager.cpp"
    text = path.read_text()
    for name, filename in (("Stable", "catalog.json"), ("Nightly", "catalog-nightly.json")):
        primary = f"https://gitee.com/zaomi/android_device_oneplus_art-AERA/raw/aera-recovery-assets/{filename}"
        github = f"https://github.com/cvhhji/android_device_oneplus_art-AERA/releases/latest/download/{filename}"
        published = f"https://raw.githubusercontent.com/cvhhji/android_device_oneplus_art-AERA/aera-recovery-assets/{filename}"
        text = once(text, f'constexpr char k{name}CatalogUrl[] =\n    "{primary}";',
                    f'constexpr char k{name}CatalogUrl[] =\n    "{published}";')
        text = once(text, f'constexpr char kGithub{name}CatalogUrl[] =\n    "{github}";',
                    f'constexpr char kMirror{name}CatalogUrl[] =\n    "{primary}";')
        text = text.replace(f"kGithub{name}CatalogUrl", f"kMirror{name}CatalogUrl")
    if '#include "art_vendorboot_runner.hpp"' not in text:
        text = '#include "art_vendorboot_runner.hpp"\n' + text
    start = text.index("bool SafeFilename(")
    end = text.index("\nbool SafeHttps(", start)
    text = text[:start] + 'bool SafeFilename(const std::string &value) {\n  return value == "recovery.cpio";\n}\n' + text[end:]
    text = once(text, "constexpr uint64_t kMaxPackage = 512ULL * 1024 * 1024;", "constexpr uint64_t kMaxPackage = 100663295;")
    text = once(text, '  release->fallback_url = value.get("fallback_url", "").asString();', '''  release->fallback_url = value.get("fallback_url", "").asString();
  release->signature_url = value.get("signature_url", "").asString();
  release->signature_fallback_url = value.get("signature_fallback_url", "").asString();
  if (value.get("payload_type", "").asString() != "vendor_boot_recovery_cpio" ||
      value.get("target_partition", "").asString() != "vendor_boot" ||
      !SafeHttps(release->signature_url) ||
      (!release->signature_fallback_url.empty() && !SafeHttps(release->signature_fallback_url))) return false;''')
    helper = '''bool VerifyRecoveryPayload(const Release &release, const std::string &payload,
                           const std::string &signature) {
  const std::string temporary = signature + ".part";
  const auto attempt = [&](const std::string &url) {
    unlink(temporary.c_str());
    if (!DownloadFile(url, temporary, 16384, 0, 0, 0, 1, 45000) ||
        !art_ota::Run("--verify", payload, temporary, release.build_time,
                      [] { return gCancel.load(); })) {
      unlink(temporary.c_str());
      return false;
    }
    if (rename(temporary.c_str(), signature.c_str())) { unlink(temporary.c_str()); return false; }
    return true;
  };
  return attempt(release.signature_url) ||
      (!gCancel.load() && !release.signature_fallback_url.empty() && attempt(release.signature_fallback_url));
}

'''
    if "bool VerifyRecoveryPayload(" not in text:
        text = once(text, "bool ParseRelease(const Json::Value &value, Release *release) {", helper + "bool ParseRelease(const Json::Value &value, Release *release) {")
    text = once(text, '''  if (HashFile(final_path, snapshot.release.size, snapshot.release.sha256)) {
    std::lock_guard<std::mutex> lock(gMutex);''', '''  if (HashFile(final_path, snapshot.release.size, snapshot.release.sha256)) {
    if (!VerifyRecoveryPayload(snapshot.release, final_path, final_path + ".sig")) {
      SetPhase(Phase::kError, "The recovery.cpio signature is invalid", true);
      return false;
    }
    std::lock_guard<std::mutex> lock(gMutex);''')
    text = once(text, '''  unlink(final_path.c_str());
  if (rename(partial_path.c_str(), final_path.c_str()) != 0) {''', '''  if (!VerifyRecoveryPayload(snapshot.release, partial_path, final_path + ".sig")) {
    unlink(partial_path.c_str());
    SetPhase(Phase::kError, "The recovery.cpio signature is invalid", true);
    return false;
  }
  unlink(final_path.c_str());
  if (rename(partial_path.c_str(), final_path.c_str()) != 0) {''')
    path.write_text(text, newline="\n")
    path = root / "aeraui/platform/aera_backend.cpp"
    text = path.read_text()
    if '#include "aeraui/features/update/art_vendorboot_runner.hpp"' not in text:
        text = '#include "aeraui/features/update/art_vendorboot_runner.hpp"\n' + text
    text = once(text, '''  if (!path || !path[0]) return 1;
  int wipe_cache = 0;''', '''  if (!path || !path[0]) return 1;
  const std::string update_path(path);
  if (update_path.size() >= 5 && update_path.compare(update_path.size() - 5, 5, ".cpio") == 0) {
    aera::mobile::StorageLease mobile_lease;
    aeraui::plugin_api::HostStorageLease storage_lease;
    if (!mobile_lease || !storage_lease) return 1;
    DataManager::SetValue("tw_file_progress", "Updating the current vendor_boot recovery fragment");
    return aeraui::art_ota::Run("--install", update_path, update_path + ".sig") ? 0 : 1;
  }
  int wipe_cache = 0;''')
    path.write_text(text, newline="\n")
    path = root / "aeraui/scenes/update_scene.cpp"
    text = path.read_text()
    text = once(text, '''"%s  /  %s\\n%s\\n\\nThe package's included installer will "
            "control the target partitions and slots."''', '''"%s  /  %s\\n%s\\n\\nUpdate recovery in the booted vendor_boot slot. "
            "The current vendor_boot will be backed up before replacing its recovery fragment."''')
    path.write_text(text, newline="\n")
    print("art OTA downloads authenticated recovery.cpio and repacks only the current vendor_boot slot")


if __name__ == "__main__":
    main()
