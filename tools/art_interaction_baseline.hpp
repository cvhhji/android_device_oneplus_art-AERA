#pragma once
#include <cerrno>
#include <fcntl.h>
#include <string>
#include <sys/stat.h>
#include <unistd.h>

namespace art_boost {
inline bool ValidBaseline(const std::string& value) {
    return !value.empty() && value.size() <= 20 &&
        value.find_first_not_of("0123456789") == std::string::npos;
}

inline bool RememberBaseline(const char* path, std::string* value) {
    if (!value || !ValidBaseline(*value)) return false;
    int fd = open(path, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd >= 0) {
        size_t offset = 0;
        while (offset < value->size()) {
            const ssize_t count = write(fd, value->data() + offset, value->size() - offset);
            if (count < 0 && errno == EINTR) continue;
            if (count <= 0) { ftruncate(fd, 0); close(fd); return false; }
            offset += static_cast<size_t>(count);
        }
        const bool ok = fsync(fd) == 0;
        if (!ok) ftruncate(fd, 0);
        close(fd);
        return ok;
    }
    if (errno != EEXIST) return false;
    fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return false;
    struct stat info{};
    if (fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_uid != geteuid() ||
        info.st_nlink != 1 || (info.st_mode & 0777) != 0600 || info.st_size < 1 || info.st_size > 20) {
        close(fd);
        return false;
    }
    std::string saved(static_cast<size_t>(info.st_size), '\0');
    size_t offset = 0;
    while (offset < saved.size()) {
        const ssize_t count = read(fd, saved.data() + offset, saved.size() - offset);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) { close(fd); return false; }
        offset += static_cast<size_t>(count);
    }
    close(fd);
    if (!ValidBaseline(saved)) return false;
    *value = saved;
    return true;
}
}
