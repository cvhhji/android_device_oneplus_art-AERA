#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace art_ota {
using Bytes = std::vector<uint8_t>;
inline constexpr uint64_t kPartitionSize = 100663296;
inline void Require(bool value, const char *message) {
  if (!value) throw std::runtime_error(message);
}
inline Bytes Slice(const Bytes &data, uint64_t offset, uint64_t length) {
  Require(offset <= data.size() && length <= data.size() - offset, "Image section exceeds its bounds");
  return Bytes(data.begin() + offset, data.begin() + offset + length);
}
inline uint32_t Le32(const Bytes &data, size_t offset) {
  Require(offset <= data.size() && data.size() - offset >= 4, "Truncated vendor_boot field");
  uint32_t result = 0;
  for (unsigned i = 0; i < 4; ++i) result |= uint32_t(data[offset + i]) << (i * 8);
  return result;
}
inline uint64_t Be64(const Bytes &data, size_t offset) {
  Require(offset <= data.size() && data.size() - offset >= 8, "Truncated vendor_boot trailer");
  uint64_t result = 0;
  for (unsigned i = 0; i < 8; ++i) result = (result << 8) | data[offset + i];
  return result;
}
inline void PutLe32(Bytes &data, size_t offset, uint64_t value) {
  Require(value <= UINT32_MAX && offset <= data.size() && data.size() - offset >= 4, "Vendor_boot field overflows");
  for (unsigned i = 0; i < 4; ++i) data[offset + i] = uint8_t(value >> (i * 8));
}
inline void PutBe64(Bytes &data, size_t offset, uint64_t value) {
  Require(offset <= data.size() && data.size() - offset >= 8, "Vendor_boot trailer overflows");
  for (unsigned i = 0; i < 8; ++i) data[offset + i] = uint8_t(value >> ((7 - i) * 8));
}
inline uint64_t Align(uint64_t value) { return (value + 4095) & ~uint64_t(4095); }
inline std::string BootedSlot(std::string suffix, const std::string &slot) {
  if (suffix.empty() && (slot == "a" || slot == "b")) suffix = "_" + slot;
  Require((suffix == "_a" || suffix == "_b") && (slot.empty() || slot == suffix.substr(1)),
          "Cannot determine the actual booted slot");
  return suffix;
}
struct Fragment { Bytes entry, data; };
struct Image {
  Bytes header_page, dtb, bootconfig, vbmeta, footer;
  std::vector<Fragment> fragments;
  uint32_t entry_size;
};
inline Image Parse(const Bytes &raw) {
  Require(raw.size() == kPartitionSize && !memcmp(raw.data(), "VNDRBOOT", 8), "Expected a 96 MiB art vendor_boot image");
  Require(Le32(raw, 8) == 4 && Le32(raw, 12) == 4096 && Le32(raw, 2096) == 2128,
          "Unsupported art vendor_boot header");
  const uint64_t ramdisk_size = Le32(raw, 24), dtb_size = Le32(raw, 2100);
  const uint64_t table_size = Le32(raw, 2112), count = Le32(raw, 2116), entry_size = Le32(raw, 2120);
  Require(count >= 1 && count <= 32 && entry_size >= 108 && entry_size <= 4096 && table_size == count * entry_size,
          "Invalid vendor ramdisk table");
  const uint64_t dtb_start = Align(4096 + ramdisk_size), table_start = Align(dtb_start + dtb_size);
  const uint64_t bootconfig_start = Align(table_start + table_size), bootconfig_size = Le32(raw, 2124);
  const uint64_t end = Align(bootconfig_start + bootconfig_size);
  Require(end <= raw.size() - 64, "Vendor_boot sections overlap its trailer");
  Image result;
  result.header_page = Slice(raw, 0, 4096);
  result.dtb = Slice(raw, dtb_start, dtb_size);
  result.bootconfig = Slice(raw, bootconfig_start, bootconfig_size);
  result.entry_size = entry_size;
  std::vector<std::pair<uint64_t, uint64_t>> extents;
  size_t recovery_count = 0;
  for (uint64_t i = 0; i < count; ++i) {
    Fragment fragment;
    fragment.entry = Slice(raw, table_start + i * entry_size, entry_size);
    const uint64_t size = Le32(fragment.entry, 0), offset = Le32(fragment.entry, 4);
    Require(size && offset <= ramdisk_size && size <= ramdisk_size - offset, "Invalid vendor ramdisk extent");
    for (const auto &extent : extents)
      Require(!(offset < extent.second && offset + size > extent.first), "Overlapping vendor ramdisk fragments");
    extents.emplace_back(offset, offset + size);
    if (Le32(fragment.entry, 8) == 2) {
      Require(!memcmp(fragment.entry.data() + 12, "recovery\0", 9), "Unexpected recovery fragment identity");
      ++recovery_count;
    }
    fragment.data = Slice(raw, 4096 + offset, size);
    result.fragments.push_back(std::move(fragment));
  }
  Require(recovery_count == 1, "Expected exactly one recovery fragment");
  result.footer = Slice(raw, raw.size() - 64, 64);
  Require(!memcmp(result.footer.data(), "AVBf", 4) &&
          result.footer[4] == 0 && result.footer[5] == 0 && result.footer[6] == 0 && result.footer[7] == 1 &&
          std::all_of(result.footer.begin() + 8, result.footer.begin() + 12, [](uint8_t x) { return x == 0; }),
          "Unsupported vendor_boot trailer");
  const uint64_t original = Be64(result.footer, 12), metadata = Be64(result.footer, 20), metadata_size = Be64(result.footer, 28);
  Require(end <= original && original <= metadata && metadata <= raw.size() - 64 &&
          metadata_size >= 256 && metadata_size <= raw.size() - 64 - metadata, "Invalid vendor_boot metadata extent");
  result.vbmeta = Slice(raw, metadata, metadata_size);
  Require(!memcmp(result.vbmeta.data(), "AVB0", 4), "Missing vendor_boot verification metadata");
  Require(std::all_of(raw.begin() + end, raw.begin() + metadata, [](uint8_t x) { return x == 0; }) &&
          std::all_of(raw.begin() + metadata + metadata_size, raw.end() - 64, [](uint8_t x) { return x == 0; }),
          "Unrecognized vendor_boot trailer data");
  return result;
}
inline Bytes Repack(const Bytes &current, const Bytes &recovery) {
  Require(recovery.size() >= 4 && recovery.size() < kPartitionSize &&
          ((!memcmp(recovery.data(), "\x02\x21\x4c\x18", 4)) ||
           (!memcmp(recovery.data(), "\x04\x22\x4d\x18", 4))), "Expected an LZ4 recovery.cpio fragment");
  const auto before = Parse(current);
  Bytes ramdisks, table;
  for (const auto &fragment : before.fragments) {
    const auto &data = Le32(fragment.entry, 8) == 2 ? recovery : fragment.data;
    auto entry = fragment.entry;
    PutLe32(entry, 0, data.size());
    PutLe32(entry, 4, ramdisks.size());
    Require(ramdisks.size() <= kPartitionSize && data.size() <= kPartitionSize - ramdisks.size(),
            "Recovery fragment exceeds vendor_boot capacity");
    ramdisks.insert(ramdisks.end(), data.begin(), data.end());
    table.insert(table.end(), entry.begin(), entry.end());
  }
  Bytes output = before.header_page;
  PutLe32(output, 24, ramdisks.size());
  const Bytes *sections[] = {&ramdisks, &before.dtb, &table, &before.bootconfig};
  for (const auto *section : sections) {
    Require(output.size() <= kPartitionSize && section->size() <= kPartitionSize - output.size(), "Recovery fragment exceeds vendor_boot capacity");
    output.insert(output.end(), section->begin(), section->end());
    output.resize(Align(output.size()), 0);
  }
  const uint64_t original_size = output.size();
  Require(original_size <= kPartitionSize - 64 && before.vbmeta.size() <= kPartitionSize - 64 - original_size,
          "Recovery fragment exceeds vendor_boot metadata budget");
  output.insert(output.end(), before.vbmeta.begin(), before.vbmeta.end());
  output.resize(kPartitionSize - 64, 0);
  auto footer = before.footer;
  PutBe64(footer, 12, original_size);
  PutBe64(footer, 20, original_size);
  output.insert(output.end(), footer.begin(), footer.end());
  const auto after = Parse(output);
  auto header = after.header_page;
  PutLe32(header, 24, Le32(before.header_page, 24));
  Require(header == before.header_page && after.dtb == before.dtb && after.bootconfig == before.bootconfig &&
          after.vbmeta == before.vbmeta && after.fragments.size() == before.fragments.size(), "Vendor_boot preservation verification failed");
  for (size_t i = 0; i < before.fragments.size(); ++i) {
    Require(std::equal(before.fragments[i].entry.begin() + 8, before.fragments[i].entry.end(), after.fragments[i].entry.begin() + 8),
            "A fragment identity changed");
    Require(after.fragments[i].data == (Le32(before.fragments[i].entry, 8) == 2 ? recovery : before.fragments[i].data),
            "A vendor ramdisk fragment changed unexpectedly");
  }
  return output;
}
}
