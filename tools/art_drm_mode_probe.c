#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static volatile sig_atomic_t interrupted;

static void interrupt(int signal_number) {
    interrupted = signal_number;
}

static _Noreturn void fail(const char *stage) {
    fprintf(stderr, "FAIL %s: %s\n", stage, strerror(errno));
    exit(1);
}

static unsigned int number(const char *text, unsigned int maximum) {
    char *end = NULL;
    unsigned long value = strtoul(text, &end, 10);
    if (!*text || !end || *end || !value || value > maximum) {
        errno = EINVAL;
        fail("argument");
    }
    return (unsigned int)value;
}

static uint32_t property(int fd, const uint32_t *ids, const uint64_t *values,
                         uint32_t count, const char *name, uint64_t *value) {
    for (uint32_t i = 0; i < count; ++i) {
        struct drm_mode_get_property item = {.prop_id = ids[i]};
        if (ioctl(fd, DRM_IOCTL_MODE_GETPROPERTY, &item)) fail("get property");
        if (!strncmp(item.name, name, sizeof(item.name))) {
            *value = values[i];
            return ids[i];
        }
    }
    errno = ENOENT;
    fail(name);
}

static int commit(int fd, uint32_t crtc, uint32_t mode_property, uint64_t blob, uint32_t flags) {
    uint32_t count = 1;
    struct drm_mode_atomic request = {
        .flags = flags, .count_objs = 1,
        .objs_ptr = (uint64_t)(uintptr_t)&crtc,
        .count_props_ptr = (uint64_t)(uintptr_t)&count,
        .props_ptr = (uint64_t)(uintptr_t)&mode_property,
        .prop_values_ptr = (uint64_t)(uintptr_t)&blob,
    };
    return ioctl(fd, DRM_IOCTL_MODE_ATOMIC, &request);
}

int main(int argc, char **argv) {
    setbuf(stdout, NULL);
    if (argc != 6) {
        fprintf(stderr, "Usage: drm-mode-probe PID FD CONNECTOR HZ SECONDS\n");
        return 1;
    }
    unsigned int pid = number(argv[1], 4194304);
    unsigned int source_fd = number(argv[2], 4096);
    unsigned int connector_id = number(argv[3], 65535);
    unsigned int refresh = number(argv[4], 240);
    unsigned int seconds = number(argv[5], 180);
    int process = (int)syscall(__NR_pidfd_open, pid, 0);
    if (process < 0) fail("pidfd_open");
    int fd = (int)syscall(__NR_pidfd_getfd, process, source_fd, 0);
    close(process);
    if (fd < 0) fail("pidfd_getfd");
    struct drm_mode_get_connector connector = {.connector_id = connector_id};
    if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &connector)) fail("get connector counts");
    if (!connector.count_modes || connector.count_modes > 256 ||
        !connector.count_props || connector.count_props > 256 || connector.count_encoders > 256) {
        errno = EOVERFLOW;
        fail("connector bounds");
    }
    struct drm_mode_modeinfo *modes = calloc(connector.count_modes, sizeof(*modes));
    uint32_t *ids = calloc(256, sizeof(*ids));
    uint64_t *values = calloc(256, sizeof(*values));
    uint32_t *encoders = calloc(256, sizeof(*encoders));
    if (!modes || !ids || !values || !encoders) fail("allocate properties");
    uint32_t mode_capacity = connector.count_modes;
    connector.modes_ptr = (uint64_t)(uintptr_t)modes;
    connector.props_ptr = (uint64_t)(uintptr_t)ids;
    connector.prop_values_ptr = (uint64_t)(uintptr_t)values;
    connector.encoders_ptr = (uint64_t)(uintptr_t)encoders;
    if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &connector)) fail("get connector");
    if (connector.count_modes > mode_capacity || connector.count_props > 256) fail("connector changed");
    uint64_t crtc_id = 0;
    property(fd, ids, values, connector.count_props, "CRTC_ID", &crtc_id);
    struct drm_mode_crtc crtc = {.crtc_id = (uint32_t)crtc_id};
    if (!crtc_id || ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &crtc) || !crtc.mode_valid) fail("get current mode");
    printf("CURRENT %ux%u@%u name=%s crtc=%u\n", crtc.mode.hdisplay, crtc.mode.vdisplay,
           crtc.mode.vrefresh, crtc.mode.name, crtc.crtc_id);
    struct drm_mode_modeinfo *chosen = NULL;
    for (uint32_t i = 0; i < connector.count_modes; ++i) {
        printf("CANDIDATE %ux%u@%u hskew=%u name=%s\n", modes[i].hdisplay, modes[i].vdisplay,
               modes[i].vrefresh, modes[i].hskew, modes[i].name);
        if (!chosen && modes[i].hdisplay == crtc.mode.hdisplay && modes[i].vdisplay == crtc.mode.vdisplay &&
            modes[i].vrefresh == refresh && modes[i].hskew == 0) chosen = &modes[i];
    }
    if (!chosen) { errno = ENOENT; fail("matching refresh mode"); }
    struct drm_mode_obj_get_properties properties = {
        .props_ptr = (uint64_t)(uintptr_t)ids, .prop_values_ptr = (uint64_t)(uintptr_t)values,
        .count_props = 256, .obj_id = crtc.crtc_id, .obj_type = DRM_MODE_OBJECT_CRTC,
    };
    if (ioctl(fd, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &properties) || properties.count_props > 256) fail("get CRTC properties");
    uint64_t original_blob = 0;
    uint32_t mode_property = property(fd, ids, values, properties.count_props, "MODE_ID", &original_blob);
    struct drm_mode_create_blob blob = {.data = (uint64_t)(uintptr_t)chosen, .length = sizeof(*chosen)};
    if (ioctl(fd, DRM_IOCTL_MODE_CREATEPROPBLOB, &blob)) fail("create mode blob");
    if (commit(fd, crtc.crtc_id, mode_property, blob.blob_id, DRM_MODE_ATOMIC_ALLOW_MODESET | DRM_MODE_ATOMIC_TEST_ONLY)) fail("test refresh mode");
    signal(SIGINT, interrupt);
    signal(SIGTERM, interrupt);
    signal(SIGHUP, interrupt);
    if (commit(fd, crtc.crtc_id, mode_property, blob.blob_id, DRM_MODE_ATOMIC_ALLOW_MODESET)) fail("set refresh mode");
    if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &crtc)) fail("verify refresh mode");
    printf("ACTIVE %ux%u@%u seconds=%u\n", crtc.mode.hdisplay, crtc.mode.vdisplay, crtc.mode.vrefresh, seconds);
    for (unsigned int i = 0; i < seconds && !interrupted; ++i) {
        struct timespec delay = {.tv_sec = 1};
        nanosleep(&delay, NULL);
    }
    if (commit(fd, crtc.crtc_id, mode_property, original_blob, DRM_MODE_ATOMIC_ALLOW_MODESET)) fail("restore refresh mode");
    if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &crtc)) fail("verify restored mode");
    printf("RESTORED %ux%u@%u\n", crtc.mode.hdisplay, crtc.mode.vdisplay, crtc.mode.vrefresh);
    struct drm_mode_destroy_blob destroy = {.blob_id = blob.blob_id};
    if (ioctl(fd, DRM_IOCTL_MODE_DESTROYPROPBLOB, &destroy)) fail("destroy diagnostic blob");
    close(fd);
    free(modes);
    free(ids);
    free(values);
    free(encoders);
    return 0;
}
