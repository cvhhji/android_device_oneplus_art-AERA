#include <errno.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <endian.h>

struct qrtr_address { uint16_t family, pad; uint32_t node, port; };

static int64_t milliseconds(void) {
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value)) return -1;
    return (int64_t)value.tv_sec * 1000 + value.tv_nsec / 1000000;
}

int main(int argc, char **argv) {
    long seconds = 30;
    if (argc > 2) return 2;
    if (argc == 2) {
        char *end = NULL;
        errno = 0;
        seconds = strtol(argv[1], &end, 10);
        if (errno || !end || *end || seconds < 1 || seconds > 120) return 2;
    }
    if (getuid() != 0) return 1;
    int fd = socket(42, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0) { perror("QRTR socket"); return 1; }
    struct qrtr_address local = {0};
    socklen_t length = sizeof(local);
    if (getsockname(fd, (struct sockaddr *)&local, &length) || length != sizeof(local)) {
        perror("QRTR address"); close(fd); return 1;
    }
    printf("local_node=%u\n", local.node);
    struct qrtr_address control = local;
    control.port = 0xfffffffe;
    uint32_t lookup[5] = { htole32(10), 0, 0, 0, 0 };
    if (sendto(fd, lookup, sizeof(lookup), 0, (struct sockaddr *)&control, sizeof(control)) != (ssize_t)sizeof(lookup)) {
        perror("QRTR lookup"); close(fd); return 1;
    }
    int64_t start = milliseconds();
    if (start < 0) { close(fd); return 1; }
    while (milliseconds() - start < seconds * 1000) {
        struct pollfd item = { .fd = fd, .events = POLLIN };
        int ready = poll(&item, 1, 200);
        if (ready < 0 && errno == EINTR) continue;
        if (ready < 0) { perror("QRTR poll"); close(fd); return 1; }
        if (!ready) continue;
        uint32_t message[5];
        struct qrtr_address from = {0};
        length = sizeof(from);
        ssize_t count = recvfrom(fd, message, sizeof(message), MSG_TRUNC, (struct sockaddr *)&from, &length);
        if (count != (ssize_t)sizeof(message) || length != sizeof(from) || from.node != control.node || from.port != control.port) continue;
        for (size_t i = 0; i < 5; ++i) message[i] = le32toh(message[i]);
        if (message[0] != 4 && message[0] != 5) continue;
        printf("event=%s service=%u version=%u instance=%u node=%u port=%u elapsed_ms=%lld\n",
               message[0] == 4 ? "new" : "del", message[1], message[2] & 255,
               message[2] >> 8, message[3], message[4], (long long)(milliseconds() - start));
        fflush(stdout);
    }
    close(fd);
    return 0;
}
