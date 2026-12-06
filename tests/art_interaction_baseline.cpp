#include "../tools/art_interaction_baseline.hpp"
#include <cassert>
#include <cstdio>
#include <cstdlib>

int main() {
    char root[] = "/tmp/aera-boost-test-XXXXXX";
    assert(mkdtemp(root));
    const std::string path = std::string(root) + "/cpu";
    std::string first = "288000";
    assert(art_boost::RememberBaseline(path.c_str(), &first));
    std::string restarted = "4147200";
    assert(art_boost::RememberBaseline(path.c_str(), &restarted));
    assert(restarted == "288000");
    assert(chmod(path.c_str(), 0666) == 0);
    assert(!art_boost::RememberBaseline(path.c_str(), &restarted));
    assert(chmod(path.c_str(), 0600) == 0);
    const std::string link = std::string(root) + "/link";
    assert(symlink(path.c_str(), link.c_str()) == 0);
    assert(!art_boost::RememberBaseline(link.c_str(), &restarted));
    const std::string invalid = std::string(root) + "/invalid";
    std::string malformed = "288000\n";
    assert(!art_boost::RememberBaseline(invalid.c_str(), &malformed));
    assert(access(invalid.c_str(), F_OK) != 0);
    const int fd = open(path.c_str(), O_WRONLY | O_TRUNC | O_CLOEXEC);
    assert(fd >= 0 && write(fd, "bad", 3) == 3 && close(fd) == 0);
    assert(!art_boost::RememberBaseline(path.c_str(), &restarted));
    assert(unlink(link.c_str()) == 0 && unlink(path.c_str()) == 0 && rmdir(root) == 0);
    puts("Interaction boost retains pre-boost defaults across UI restarts and rejects unsafe baseline files");
}
