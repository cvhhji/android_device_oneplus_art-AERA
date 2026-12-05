#pragma once
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <fcntl.h>
#include <functional>
#include <signal.h>
#include <string>
#include <sys/wait.h>
#include <unistd.h>

namespace aeraui::art_ota {
inline bool Run(const char *operation, const std::string &payload, const std::string &signature,
                uint64_t build = 0, const std::function<bool()> &cancel = {}) {
  const std::string expected = build ? std::to_string(build) : std::string();
  const bool installing = std::string(operation) == "--install";
  const pid_t child = fork();
  if (child < 0) return false;
  if (!child) {
    if (setsid() < 0) _exit(126);
    if (!installing) {
      const int output = open("/dev/null", O_WRONLY | O_CLOEXEC);
      if (output >= 0) { dup2(output, STDOUT_FILENO); close(output); }
    }
    if (build)
      execl("/system/bin/aera-vendorboot-update", "aera-vendorboot-update", operation,
            payload.c_str(), signature.c_str(), expected.c_str(), static_cast<char *>(nullptr));
    else
      execl("/system/bin/aera-vendorboot-update", "aera-vendorboot-update", operation,
            payload.c_str(), signature.c_str(), static_cast<char *>(nullptr));
    _exit(127);
  }
  const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(45);
  int status = 0;
  while (true) {
    const auto result = waitpid(child, &status, installing ? 0 : WNOHANG);
    if (result == child) return WIFEXITED(status) && WEXITSTATUS(status) == 0;
    if (result < 0 && errno == EINTR) continue;
    if (result < 0) return false;
    if (!installing && ((cancel && cancel()) || std::chrono::steady_clock::now() >= deadline)) {
      kill(-child, SIGKILL);
      kill(child, SIGKILL);
      while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
      return false;
    }
    usleep(20000);
  }
}
}
