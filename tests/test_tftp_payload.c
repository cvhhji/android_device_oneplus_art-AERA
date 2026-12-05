#define main aera_tftp_server_main
#include "tqftpserv.c"
#undef main
#include <assert.h>
#include <sys/socket.h>

static void check(size_t size, size_t requested, size_t offset, size_t expected)
{
    int sockets[2];
    assert(socketpair(AF_UNIX, SOCK_DGRAM, 0, sockets) == 0);
    char path[] = "/tmp/aera-tftp-test-XXXXXX";
    int file = mkstemp(path);
    assert(file >= 0);
    assert(unlink(path) == 0);
    unsigned char data[64];
    for (size_t i = 0; i < sizeof(data); ++i)
        data[i] = (unsigned char)(i * 17 + 3);
    assert(write(file, data, size) == (ssize_t)size);
    struct tftp_client client = {0};
    client.fd = file;
    client.sock = sockets[0];
    client.blksize = sizeof(data);
    client.blk_buf = calloc(1, sizeof(data) + 4);
    assert(client.blk_buf);
    assert(tftp_send_data(&client, 42, offset, requested) == (ssize_t)(expected + 4));
    unsigned char packet[128];
    assert(recv(sockets[1], packet, sizeof(packet), 0) == (ssize_t)(expected + 4));
    assert(packet[0] == 0 && packet[1] == OP_DATA && packet[2] == 0 && packet[3] == 42);
    assert(memcmp(packet + 4, data + offset, expected) == 0);
    free(client.blk_buf);
    close(file);
    close(sockets[0]);
    close(sockets[1]);
}

int main(void)
{
    check(1, 256, 0, 1);
    check(0, 256, 0, 0);
    check(32, 16, 0, 16);
    check(32, 256, 16, 16);
    check(32, 256, 32, 0);
    check(32, 0, 0, 32);
    check(32, 32, 0, 32);
    check(32, 1, 31, 1);
    puts("All TFTP payload, EOF, offset and length checks passed");
    return 0;
}
