import argparse
import hashlib
from pathlib import Path


EXPECTED_FUNCTION = "5a87225175fb7a80c4be1b3e247eb62a8f2ee814f8604ce01109adcbb9ad2132"
UPDATED_FUNCTION = '''static void Supervise(const std::string &root, const char *memory_limit) {
  const std::string name = root.substr(5) + "-" + std::to_string(getpid());
  const std::string tasks = "/dev/cg2_bpf/" + name;
  if (!WriteFile("/dev/cg2_bpf/cgroup.subtree_control", "+memory"))
    Die("enable browser memory controller");
  Check(mkdir(tasks.c_str(), 0700), "private browser resource group");
  int kill_file = open((tasks + "/cgroup.kill").c_str(), O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
  int killer = kill_file < 0 ? -1 : fcntl(kill_file, F_DUPFD_CLOEXEC, 5);
  if (kill_file >= 0) close(kill_file);
  if (!WriteFile(tasks + "/memory.max", memory_limit)) {
    if (killer >= 0) close(killer);
    rmdir(tasks.c_str()); Die("browser resource limits");
  }
  struct stat swap{};
  if (!stat((tasks + "/memory.swap.max").c_str(), &swap) &&
      !WriteFile(tasks + "/memory.swap.max", "0")) {
    if (killer >= 0) close(killer);
    rmdir(tasks.c_str()); Die("browser swap limit");
  }
  struct sigaction action{}; action.sa_handler = Stop; sigemptyset(&action.sa_mask);
  for (int signal : {SIGTERM, SIGINT, SIGHUP}) Check(sigaction(signal, &action, nullptr), "supervisor signals");
  const pid_t parent = getppid();
  Check(prctl(PR_SET_PDEATHSIG, SIGTERM, 0, 0, 0), "supervisor lifetime");
  if (getppid() != parent) stopping = 1;
  const pid_t child = fork();
  if (child < 0) {
    if (killer >= 0) close(killer);
    rmdir(tasks.c_str()); Die("browser fork");
  }
  if (!child) {
    for (int signal : {SIGTERM, SIGINT, SIGHUP}) ::signal(signal, SIG_DFL);
    Check(setsid(), "private browser process group");
    if (!WriteFile(tasks + "/cgroup.procs", "0")) Die("join browser resource group");
    if (killer >= 0) close(killer);
    return;
  }
  close(3); close(4);
  int status = 0;
  while (!stopping) {
    const auto result = waitpid(child, &status, WNOHANG);
    if (result == child) break;
    if (result < 0 && errno != EINTR) { stopping = 1; break; }
    usleep(100000);
  }
  if (killer >= 0) {
    if (write(killer, "1", 1) != 1) Die("stop browser process tree");
    close(killer);
  } else {
    if (kill(-child, SIGKILL) && errno != ESRCH) Die("stop browser process group");
    if (kill(child, SIGKILL) && errno != ESRCH) Die("stop browser leader");
  }
  if (stopping) while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
  bool removed = false;
  for (int attempt = 0; attempt < 50 && !removed; ++attempt) {
    removed = !rmdir(tasks.c_str());
    if (!removed) usleep(100000);
  }
  if (!removed) fprintf(stderr, "Browser resource group cleanup incomplete\\n");
  _exit(!stopping && WIFEXITED(status) ? WEXITSTATUS(status) : 78);
}'''


def patch(path):
    source = path.read_text(encoding="utf-8")
    start = source.index("static void Supervise(")
    end = source.index("\nint main(", start)
    original = source[start:end]
    if original == UPDATED_FUNCTION:
        return
    if hashlib.sha256(original.encode()).hexdigest() != EXPECTED_FUNCTION:
        raise SystemExit("Unexpected pinned browser resource supervisor")
    path.write_text(source[:start] + UPDATED_FUNCTION + source[end:], encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    patch(parser.parse_args().source)
    print("art browser sandbox uses unified cgroup memory bounds and process-tree cleanup")


if __name__ == "__main__":
    main()
