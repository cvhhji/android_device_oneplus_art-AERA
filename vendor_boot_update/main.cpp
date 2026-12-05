#include "format.hpp"
#include "signing_key.hpp"
#include <array>
#include <cerrno>
#include <fcntl.h>
#include <iostream>
#include <json/json.h>
#include <linux/fs.h>
#include <memory>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/x509.h>
#include <sstream>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef __ANDROID__
#include <sys/system_properties.h>
#endif

namespace art_ota {
class Fd {
 public:
  explicit Fd(int value) : value_(value) {}
  ~Fd() { if (value_ >= 0) close(value_); }
  int get() const { return value_; }
  Fd(const Fd &) = delete;
  Fd &operator=(const Fd &) = delete;
 private:
  int value_;
};
Bytes ReadExact(int fd, uint64_t size) {
  Require(fd >= 0 && size <= kPartitionSize, "Cannot read a bounded update input");
  Bytes result(size);
  size_t offset = 0;
  while (offset < result.size()) {
    const auto count = pread(fd, result.data() + offset, result.size() - offset, offset);
    if (count < 0 && errno == EINTR) continue;
    Require(count > 0, "Update input read failed");
    offset += size_t(count);
  }
  return result;
}
Bytes ReadFile(const std::string &path, uint64_t limit) {
  Fd fd(open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW));
  struct stat info{};
  Require(fd.get() >= 0 && !fstat(fd.get(), &info) && S_ISREG(info.st_mode) && info.st_size > 0 &&
          uint64_t(info.st_size) <= limit, "Invalid regular update input");
  return ReadExact(fd.get(), info.st_size);
}
std::string ReadState(const char *path) {
  Fd fd(open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW));
  std::array<char, 128> buffer{};
  const auto count = fd.get() < 0 ? -1 : read(fd.get(), buffer.data(), buffer.size());
  Require(count > 0 && size_t(count) < buffer.size(), "Cannot establish modem state before updating");
  std::string result(buffer.data(), size_t(count));
  while (!result.empty() && (result.back() == '\n' || result.back() == '\r')) result.pop_back();
  return result;
}
bool ModemOffline() {
  bool found = false;
  for (unsigned index = 0; index < 64; ++index) {
    const auto path = "/sys/class/remoteproc/remoteproc" + std::to_string(index);
    if (access((path + "/name").c_str(), F_OK) || ReadState((path + "/name").c_str()).find("remoteproc-mss") == std::string::npos) continue;
    Require(!found, "Multiple modem controls were found");
    found = true;
    if (ReadState((path + "/state").c_str()) != "offline") return false;
  }
  Require(found, "Cannot identify the modem control before updating");
  return true;
}
void WriteExact(int fd, const Bytes &bytes) {
  size_t offset = 0;
  while (offset < bytes.size()) {
    const auto count = pwrite(fd, bytes.data() + offset, bytes.size() - offset, offset);
    if (count < 0 && errno == EINTR) continue;
    Require(count > 0, "Vendor_boot write failed");
    offset += size_t(count);
  }
  Require(!fsync(fd), "Vendor_boot flush failed");
}
void WriteNew(const std::string &path, const Bytes &bytes) {
  Fd fd(open(path.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600));
  Require(fd.get() >= 0, "Refusing to replace an existing output");
  WriteExact(fd.get(), bytes);
}
std::string Hash(const Bytes &bytes) {
  std::array<unsigned char, 32> digest{};
  unsigned length = 0;
  Require(EVP_Digest(bytes.data(), bytes.size(), digest.data(), &length, EVP_sha256(), nullptr) == 1 && length == digest.size(),
          "SHA-256 failed");
  constexpr char hex[] = "0123456789abcdef";
  std::string result;
  for (auto byte : digest) { result += hex[byte >> 4]; result += hex[byte & 15]; }
  return result;
}
bool LowerHex(const std::string &value) {
  return std::all_of(value.begin(), value.end(), [](char x) { return (x >= '0' && x <= '9') || (x >= 'a' && x <= 'f'); });
}
std::string Canonical(uint64_t build, uint64_t size, const std::string &hash) {
  return "AERA-ART-VENDOR-BOOT-RECOVERY-1\n" + std::to_string(build) + "\n" + std::to_string(size) + "\n" + hash + "\n";
}
Json::Value Verify(const Bytes &payload, const std::string &sidecar, uint64_t expected_build) {
  const auto bytes = ReadFile(sidecar, 16384);
  Json::CharReaderBuilder reader;
  reader["collectComments"] = false;
  reader["failIfExtra"] = true;
  reader["rejectDupKeys"] = true;
  Json::Value value;
  std::string error;
  std::istringstream input(std::string(bytes.begin(), bytes.end()));
  Require(Json::parseFromStream(reader, input, &value, &error) && value.isObject(), "Invalid signed recovery metadata");
  Require(value["schema"].isInt() && value["schema"].asInt() == 1 && value["device"].asString() == "art" &&
          value["target_partition"].asString() == "vendor_boot" && value["fragment_name"].asString() == "recovery" &&
          value["fragment_type"].isInt() && value["fragment_type"].asInt() == 2 && value["encoding"].asString() == "lz4-cpio" &&
          value["build_time"].isUInt64() && value["size"].isUInt64() && value["sha256"].isString() &&
          value["signature"].isString(), "Recovery metadata does not target art vendor_boot");
  const auto build = value["build_time"].asUInt64(), size = value["size"].asUInt64();
  const std::string hash = value["sha256"].asString(), encoded = value["signature"].asString();
  Require(build > 0 && (!expected_build || expected_build == build) && size > 4 && size < kPartitionSize &&
          size == payload.size() && hash.size() == 64 && LowerHex(hash) && Hash(payload) == hash,
          "Recovery payload identity differs from its signed metadata");
  std::unique_ptr<BIO, decltype(&BIO_free)> bio(BIO_new_mem_buf(kSigningCertificate, -1), BIO_free);
  std::unique_ptr<X509, decltype(&X509_free)> certificate(bio ? PEM_read_bio_X509(bio.get(), nullptr, nullptr, nullptr) : nullptr, X509_free);
  std::unique_ptr<EVP_PKEY, decltype(&EVP_PKEY_free)> key(certificate ? X509_get_pubkey(certificate.get()) : nullptr, EVP_PKEY_free);
  Require(key && encoded.size() == size_t(EVP_PKEY_size(key.get())) * 2 && LowerHex(encoded), "Invalid recovery signature length");
  Bytes signature(encoded.size() / 2);
  const auto digit = [](char x) { return x <= '9' ? x - '0' : x - 'a' + 10; };
  for (size_t i = 0; i < signature.size(); ++i) signature[i] = uint8_t((digit(encoded[i * 2]) << 4) | digit(encoded[i * 2 + 1]));
  std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> context(EVP_MD_CTX_new(), EVP_MD_CTX_free);
  const auto message = Canonical(build, size, hash);
  Require(context && EVP_DigestVerifyInit(context.get(), nullptr, EVP_sha256(), nullptr, key.get()) == 1 &&
          EVP_DigestVerifyUpdate(context.get(), message.data(), message.size()) == 1 &&
          EVP_DigestVerifyFinal(context.get(), signature.data(), signature.size()) == 1, "Recovery signature verification failed");
  Require(!memcmp(payload.data(), "\x02\x21\x4c\x18", 4) || !memcmp(payload.data(), "\x04\x22\x4d\x18", 4),
          "The authenticated payload is not an LZ4 recovery.cpio");
  value.removeMember("signature");
  value["signature_verified"] = true;
  return value;
}
std::string Property(const char *name) {
#ifdef __ANDROID__
  char value[PROP_VALUE_MAX]{};
  __system_property_get(name, value);
  return value;
#else
  (void)name;
  return {};
#endif
}
std::string Slot() {
  Require(!getuid() && !geteuid() && Property("ro.bootmode") == "recovery", "Installation requires root art recovery");
  const auto device = Property("ro.product.device");
  Require(device == "art" || device == "OP64E1L1", "This recovery update only supports OnePlus 16 art");
  auto suffix = Property("ro.boot.slot_suffix");
  const auto slot = Property("ro.boot.slot");
  if (suffix.empty() && (slot == "a" || slot == "b")) suffix = "_" + slot;
  Require((suffix == "_a" || suffix == "_b") && (slot.empty() || slot == suffix.substr(1)), "Cannot determine the actual booted slot");
  return suffix;
}
std::string Node(const std::string &slot) {
  for (const auto *prefix : {"/dev/block/by-name/vendor_boot", "/dev/block/bootdevice/by-name/vendor_boot"}) {
    const std::string path = std::string(prefix) + slot;
    struct stat info{};
    if (!stat(path.c_str(), &info) && S_ISBLK(info.st_mode)) return path;
  }
  throw std::runtime_error("The actual vendor_boot partition is missing");
}
void CheckBlock(int fd) {
  struct stat info{};
  uint64_t size = 0;
  Require(fd >= 0 && !fstat(fd, &info) && S_ISBLK(info.st_mode) && !ioctl(fd, BLKGETSIZE64, &size) && size == kPartitionSize,
          "Unexpected art vendor_boot block device size");
}
std::string Backup(const Bytes &current, const std::string &slot) {
  int directory = open("/sdcard", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
  Require(directory >= 0, "Unlock internal storage before updating vendor_boot");
  for (const auto *component : {"AERA", "Backups", "vendor_boot"}) {
    if (mkdirat(directory, component, 0700) && errno != EEXIST) { close(directory); throw std::runtime_error("Cannot create the vendor_boot backup folder"); }
    const int next = openat(directory, component, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    close(directory);
    Require(next >= 0, "Unsafe vendor_boot backup folder");
    directory = next;
  }
  Fd holder(directory);
  const std::string name = "vendor_boot" + slot + "-" + Hash(current) + ".img";
  int fd = openat(directory, name.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
  if (fd >= 0) {
    Fd output(fd);
    WriteExact(output.get(), current);
    Require(!fsync(directory), "Cannot persist the vendor_boot backup directory");
  } else Require(errno == EEXIST, "Cannot save the current vendor_boot backup");
  Fd saved(openat(directory, name.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW));
  struct stat info{};
  Require(saved.get() >= 0 && !fstat(saved.get(), &info) && S_ISREG(info.st_mode) && uint64_t(info.st_size) == current.size() &&
          ReadExact(saved.get(), current.size()) == current, "The persisted vendor_boot backup did not verify");
  return "/sdcard/AERA/Backups/vendor_boot/" + name;
}
void SaveReport(const Json::Value &value) {
  try {
    Json::StreamWriterBuilder writer;
    const auto text = Json::writeString(writer, value) + "\n";
    const std::string path = "/tmp/aera-vendorboot-update-" + std::to_string(getpid()) + ".json";
    WriteNew(path, Bytes(text.begin(), text.end()));
    Require(!rename(path.c_str(), "/tmp/aera-vendorboot-last-update.json"), "Cannot retain the update result");
  } catch (const std::exception &error) { std::cerr << error.what() << '\n'; }
}
Json::Value Install(const Bytes &payload, Json::Value result, bool dry_run) {
  const auto slot = Slot(), target = Node(slot), opposite = Node(slot == "_a" ? "_b" : "_a");
  Fd lock(open("/tmp/aera-vendorboot-update.lock", O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600));
  Require(lock.get() >= 0 && !flock(lock.get(), LOCK_EX | LOCK_NB), "Another vendor_boot update is already running");
  Fd input(open(target.c_str(), O_RDONLY | O_CLOEXEC));
  CheckBlock(input.get());
  const auto current = ReadExact(input.get(), kPartitionSize), output = Repack(current, payload);
  Fd other(open(opposite.c_str(), O_RDONLY | O_CLOEXEC));
  CheckBlock(other.get());
  const auto other_hash = Hash(ReadExact(other.get(), kPartitionSize));
  result["slot"] = slot;
  result["target"] = target;
  result["before_sha256"] = Hash(current);
  result["after_sha256"] = Hash(output);
  result["opposite_sha256"] = other_hash;
  result["non_recovery_components_preserved"] = true;
  result["partition_written"] = false;
  if (dry_run) return result;
  Require(ModemOffline(),
          "Stop mobile data before installing the vendor_boot update");
  result["backup"] = Backup(current, slot);
  Require(Slot() == slot, "The booted slot changed during update preparation");
  Fd destination(open(target.c_str(), O_RDWR | O_CLOEXEC));
  CheckBlock(destination.get());
  int read_only = 1;
  Require(!ioctl(destination.get(), BLKROGET, &read_only) && !read_only, "The current vendor_boot partition is read-only");
  Require(ReadExact(destination.get(), kPartitionSize) == current && Hash(ReadExact(other.get(), kPartitionSize)) == other_hash,
          "A vendor_boot partition changed after the update snapshot");
  try {
    WriteExact(destination.get(), output);
    Require(ReadExact(destination.get(), kPartitionSize) == output, "The updated vendor_boot readback did not match");
  } catch (const std::exception &) {
    result["update_failed"] = true;
    try { WriteExact(destination.get(), current); result["restored"] = ReadExact(destination.get(), kPartitionSize) == current; }
    catch (...) { result["restored"] = false; }
    SaveReport(result);
    throw;
  }
  result["partition_written"] = true;
  result["readback_verified"] = true;
  result["ok"] = true;
  result["opposite_unchanged"] = Hash(ReadExact(other.get(), kPartitionSize)) == other_hash;
  SaveReport(result);
  Require(result["opposite_unchanged"].asBool(), "The opposite slot changed during the update");
  return result;
}
}

int main(int argc, char **argv) {
  try {
    using namespace art_ota;
    Require(argc >= 4, "Usage: aera-vendorboot-update --verify|--install|--dry-run PAYLOAD SIGNATURE [BUILD] or --repack CURRENT PAYLOAD SIGNATURE OUTPUT");
    const std::string mode = argv[1];
    Json::Value result;
    if (mode == "--repack") {
      Require(argc == 6, "Invalid repack arguments");
      const auto payload = ReadFile(argv[3], kPartitionSize - 1);
      result = Verify(payload, argv[4], 0);
      const auto output = Repack(ReadFile(argv[2], kPartitionSize), payload);
      WriteNew(argv[5], output);
      result["image_sha256"] = Hash(output);
      result["partition_written"] = false;
    } else {
      Require((mode == "--verify" || mode == "--install" || mode == "--dry-run") && (argc == 4 || argc == 5), "Invalid update arguments");
      const auto payload = ReadFile(argv[2], kPartitionSize - 1);
      uint64_t expected = 0;
      if (argc == 5) {
        const std::string text = argv[4];
        Require(!text.empty() && text.size() <= 19 && std::all_of(text.begin(), text.end(), [](char x) { return x >= '0' && x <= '9'; }), "Invalid expected build identity");
        expected = std::stoull(text);
        Require(expected > 0, "Invalid expected build identity");
      }
      result = Verify(payload, argv[3], expected);
      if (mode != "--verify") result = Install(payload, result, mode == "--dry-run");
    }
    result["ok"] = true;
    Json::StreamWriterBuilder writer;
    std::cout << Json::writeString(writer, result) << '\n';
    return 0;
  } catch (const std::exception &error) {
    std::cerr << "AERA vendor_boot update: " << error.what() << '\n';
    return 1;
  }
}
