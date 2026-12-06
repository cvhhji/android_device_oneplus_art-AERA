#include "../tools/art_browser_gpu_verify.hpp"
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <dirent.h>
#include <string>

static void Write(const std::string& path, const char* data, size_t size) {
    const int descriptor = open(path.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    assert(descriptor >= 0 && write(descriptor, data, size) == static_cast<ssize_t>(size));
    assert(close(descriptor) == 0);
}

static unsigned Descriptors() {
    DIR* directory = opendir("/proc/self/fd");
    assert(directory);
    unsigned count = 0;
    while (readdir(directory)) ++count;
    closedir(directory);
    return count;
}

int main() {
    assert(geteuid() == 0);
    constexpr unsigned char digest[32] = {0xba,0x78,0x16,0xbf,0x8f,0x01,0xcf,0xea,0x41,0x41,0x40,0xde,0x5d,0xae,0x22,0x23,0xb0,0x03,0x61,0xa3,0x96,0x17,0x7a,0x9c,0xb4,0x10,0xff,0x61,0xf2,0x00,0x15,0xad};
    char root[] = "/tmp/aera-gpu-verify-XXXXXX";
    assert(mkdtemp(root));
    const std::string file = std::string(root) + "/driver";
    const std::string link = std::string(root) + "/link";
    Write(file, "abc", 3);
    assert(art_gpu::Verify(file.c_str(), 3, digest));
    const auto descriptors = Descriptors();
    Write(file, "abd", 3);
    assert(!art_gpu::Verify(file.c_str(), 3, digest));
    Write(file, "ab", 2);
    assert(!art_gpu::Verify(file.c_str(), 3, digest));
    Write(file, "abc", 3);
    assert(symlink(file.c_str(), link.c_str()) == 0);
    assert(!art_gpu::Verify(link.c_str(), 3, digest));
    assert(chmod(file.c_str(), 0666) == 0);
    assert(!art_gpu::Verify(file.c_str(), 3, digest));
    assert(chmod(file.c_str(), 0644) == 0 && chown(file.c_str(), 1234, 1234) == 0);
    assert(!art_gpu::Verify(file.c_str(), 3, digest));
    assert(chown(file.c_str(), 0, 0) == 0);
    assert(art_gpu::Verify(file.c_str(), 3, digest));
    assert(!art_gpu::Verify(root, 3, digest));
    assert(Descriptors() == descriptors);
    assert(unlink(link.c_str()) == 0 && unlink(file.c_str()) == 0 && rmdir(root) == 0);
    puts("PASS: trusted GPU content, truncation, corruption, symlink, owner, permissions and descriptor lifetime");
}
