#include "format.hpp"
#include <cassert>
#include <iostream>

int main() {
  using art_ota::BootedSlot;
  assert(BootedSlot("_a", "a") == "_a");
  assert(BootedSlot("_b", "b") == "_b");
  assert(BootedSlot("_a", "") == "_a");
  assert(BootedSlot("", "b") == "_b");
  const std::pair<std::string, std::string> invalid[] = {{"", ""}, {"_a", "b"}, {"_b", "a"},
                                                       {"_x", "a"}, {"_a", "_a"}, {"a", "a"}, {"", "0"}};
  for (const auto &value : invalid) {
    bool rejected = false;
    try { BootedSlot(value.first, value.second); } catch (const std::runtime_error &) { rejected = true; }
    assert(rejected);
  }
  std::cout << "Booted A/B slot selection and unknown/conflicting slot rejection passed\n";
}
