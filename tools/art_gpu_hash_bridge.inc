// PYB110's libdmabufheap needs one stock C++ symbol missing from Recovery.
namespace {
constexpr char kArtStockCxx[] = "/vendor/art-abi/lib64/libc++.so";
constexpr char kArtHashSymbol[] = "_ZNSt3__113__hash_memoryEPKvm";
using ArtHash = size_t (*)(const void*, size_t);

ArtHash LoadArtGpuHash() {
  // The vendor runtime is never added to Recovery's default library search.
  void* api = dlopen("/system/lib64/libdl_android.so", RTLD_NOW | RTLD_LOCAL);
  if (api == nullptr) return nullptr;
  using Create = android_namespace_t* (*)(const char*, const char*, const char*,
                                          uint64_t, const char*, android_namespace_t*);
  using Link = bool (*)(android_namespace_t*, android_namespace_t*, const char*);
  auto create = reinterpret_cast<Create>(dlsym(api, "android_create_namespace"));
  auto link = reinterpret_cast<Link>(dlsym(api, "android_link_namespaces"));
  if (create == nullptr || link == nullptr) return nullptr;
  auto* ns = create("art_vendor_hash", nullptr, nullptr, 1U,
                    "/vendor/art-abi/lib64", nullptr);
  if (ns == nullptr || !link(ns, nullptr, "libc.so:libm.so:libdl.so:liblog.so")) {
    return nullptr;
  }
  android_dlextinfo ext{};
  ext.flags = ANDROID_DLEXT_USE_NAMESPACE;
  ext.library_namespace = ns;
  void* stock = android_dlopen_ext(kArtStockCxx, RTLD_NOW | RTLD_LOCAL, &ext);
  if (stock == nullptr) return nullptr;
  void* hash = dlsym(stock, kArtHashSymbol);
  Dl_info owner{};
  if (hash == nullptr || dladdr(hash, &owner) == 0 || owner.dli_fname == nullptr ||
      std::strcmp(owner.dli_fname, kArtStockCxx) != 0) {
    return nullptr;
  }
  // The namespace and the exact vendor implementation stay valid for this process.
  return reinterpret_cast<ArtHash>(hash);
}

ArtHash ArtGpuHash() {
  static ArtHash const target = LoadArtGpuHash();
  return target;
}

bool PrepareArtGpuHash() {
  return ArtGpuHash() != nullptr;
}
}  // namespace

extern "C" __attribute__((visibility("default")))
size_t AeraArtVendorHash(const void*, size_t) __asm__("_ZNSt3__113__hash_memoryEPKvm");
extern "C" size_t AeraArtVendorHash(const void* bytes, size_t size) {
  const auto target = ArtGpuHash();
  // Do not substitute a different hash algorithm into vendor containers.
  if (target == nullptr) std::abort();
  return target(bytes, size);
}

