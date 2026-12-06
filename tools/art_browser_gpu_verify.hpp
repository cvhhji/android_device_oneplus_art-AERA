#pragma once
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <openssl/evp.h>
#include <sys/stat.h>
#include <unistd.h>

namespace art_gpu {
inline bool Verify(const char* path, uint64_t expected_size, const unsigned char* expected_hash) {
    const int descriptor = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (descriptor < 0) return false;
    struct Close {
        int descriptor;
        ~Close() { close(descriptor); }
    } closer{descriptor};
    struct stat info{};
    if (fstat(descriptor, &info) || !S_ISREG(info.st_mode) || info.st_uid != 0 ||
            (info.st_mode & (S_IWGRP | S_IWOTH | S_ISUID | S_ISGID)) ||
            info.st_size < 0 || uint64_t(info.st_size) != expected_size) {
        errno = EINVAL;
        return false;
    }
    std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> context(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    if (!context || EVP_DigestInit_ex(context.get(), EVP_sha256(), nullptr) != 1) return false;
    std::array<unsigned char, 65536> buffer{};
    uint64_t total = 0;
    while (true) {
        const ssize_t length = read(descriptor, buffer.data(), buffer.size());
        if (length < 0 && errno == EINTR) continue;
        if (length < 0) return false;
        if (!length) break;
        total += uint64_t(length);
        if (total > expected_size || EVP_DigestUpdate(context.get(), buffer.data(), size_t(length)) != 1) return false;
    }
    std::array<unsigned char, 32> digest{};
    unsigned int length = 0;
    if (total != expected_size || EVP_DigestFinal_ex(context.get(), digest.data(), &length) != 1 ||
            length != digest.size() || std::memcmp(digest.data(), expected_hash, digest.size())) {
        errno = EINVAL;
        return false;
    }
    return true;
}
}
