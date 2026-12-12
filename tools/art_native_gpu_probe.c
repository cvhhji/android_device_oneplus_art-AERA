#define _GNU_SOURCE
#include <android/dlext.h>
#include <android/hardware_buffer.h>
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static size_t (*vendor_hash)(const void *, size_t);

__attribute__((visibility("default")))
size_t art_vendor_hash(const void *, size_t) __asm__("_ZNSt3__113__hash_memoryEPKvm");
size_t art_vendor_hash(const void *bytes, size_t length) {
    if (!vendor_hash) abort();
    return vendor_hash(bytes, length);
}

static _Noreturn void fail(const char *stage) {
    const char *error = dlerror();
    fprintf(stderr, "FAIL %s: %s\n", stage, error ? error : "no loader error");
    exit(1);
}

static void *load(const char *path, int flags) {
    void *handle = dlopen(path, flags);
    if (!handle) fail(path);
    printf("LOADED %s\n", path);
    return handle;
}

static void *symbol(void *handle, const char *name) {
    void *value = dlsym(handle, name);
    if (!value) fail(name);
    return value;
}

int main(void) {
    setbuf(stdout, NULL);
    if (access("/vendor/etc/display/formats.json", R_OK)) fail("display formats");
    load("/system/lib64/liblog.so", RTLD_NOW | RTLD_GLOBAL);
    load("/system/lib64/libc++.so", RTLD_NOW | RTLD_GLOBAL);
    void *api = load("/system/lib64/libdl_android.so", RTLD_NOW | RTLD_LOCAL);
    typedef struct android_namespace_t *(*Create)(const char *, const char *, const char *, uint64_t, const char *, struct android_namespace_t *);
    typedef bool (*Link)(struct android_namespace_t *, struct android_namespace_t *, const char *);
    Create create = (Create)symbol(api, "android_create_namespace");
    Link link = (Link)symbol(api, "android_link_namespaces");
    struct android_namespace_t *ns = create("art_gpu_probe_hash", NULL, NULL, 1U, "/vendor/art-abi/lib64", NULL);
    if (!ns) fail("create namespace");
    if (!link(ns, NULL, "libc.so:libm.so:libdl.so:liblog.so")) fail("link namespace");
    puts("NAMESPACE_READY");
    android_dlextinfo ext = {.flags = ANDROID_DLEXT_USE_NAMESPACE, .library_namespace = ns};
    void *stock = android_dlopen_ext("/vendor/art-abi/lib64/libc++.so", RTLD_NOW | RTLD_LOCAL, &ext);
    if (!stock) fail("stock libc++");
    vendor_hash = (size_t (*)(const void *, size_t))symbol(stock, "_ZNSt3__113__hash_memoryEPKvm");
    Dl_info owner;
    if (!dladdr((void *)vendor_hash, &owner) || !owner.dli_fname || strcmp(owner.dli_fname, "/vendor/art-abi/lib64/libc++.so")) fail("hash owner");
    printf("HASH_READY %s %zx\n", owner.dli_fname, vendor_hash("aera", 4));
    void *egl = load("/vendor/lib64/egl/libEGL_adreno.so", RTLD_NOW | RTLD_GLOBAL);
    void *gles = load("/vendor/lib64/egl/libGLESv2_adreno.so", RTLD_NOW | RTLD_GLOBAL);
    void *window = load("/vendor/art-abi/lib64/libnativewindow.so", RTLD_NOW | RTLD_GLOBAL);
    EGLDisplay (*get_display)(EGLNativeDisplayType) = symbol(egl, "eglGetDisplay");
    EGLBoolean (*initialize)(EGLDisplay, EGLint *, EGLint *) = symbol(egl, "eglInitialize");
    EGLBoolean (*choose)(EGLDisplay, const EGLint *, EGLConfig *, EGLint, EGLint *) = symbol(egl, "eglChooseConfig");
    EGLSurface (*surface)(EGLDisplay, EGLConfig, const EGLint *) = symbol(egl, "eglCreatePbufferSurface");
    EGLContext (*context)(EGLDisplay, EGLConfig, EGLContext, const EGLint *) = symbol(egl, "eglCreateContext");
    EGLBoolean (*current)(EGLDisplay, EGLSurface, EGLSurface, EGLContext) = symbol(egl, "eglMakeCurrent");
    const GLubyte *(*get_string)(GLenum) = symbol(gles, "glGetString");
    void (*clear_color)(GLfloat, GLfloat, GLfloat, GLfloat) = symbol(gles, "glClearColor");
    void (*clear)(GLbitfield) = symbol(gles, "glClear");
    void (*read_pixels)(GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, void *) = symbol(gles, "glReadPixels");
    EGLDisplay display = get_display(EGL_DEFAULT_DISPLAY);
    EGLint major = 0, minor = 0, count = 0;
    if (display == EGL_NO_DISPLAY || !initialize(display, &major, &minor)) fail("eglInitialize");
    printf("EGL_READY %d.%d\n", major, minor);
    EGLint config_args[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_NONE};
    EGLConfig config;
    if (!choose(display, config_args, &config, 1, &count) || count != 1) fail("eglChooseConfig");
    EGLint surface_args[] = {EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE};
    EGLint context_args[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
    EGLSurface pbuffer = surface(display, config, surface_args);
    EGLContext ctx = context(display, config, EGL_NO_CONTEXT, context_args);
    if (pbuffer == EGL_NO_SURFACE || ctx == EGL_NO_CONTEXT || !current(display, pbuffer, pbuffer, ctx)) fail("eglMakeCurrent");
    printf("GPU_RENDERER %s\n", get_string(GL_RENDERER));
    unsigned char pixel[4] = {0};
    clear_color(0, 1, 0, 1);
    clear(GL_COLOR_BUFFER_BIT);
    read_pixels(0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pixel);
    if (pixel[0] || pixel[1] != 255 || pixel[2] || pixel[3] != 255) fail("GPU pixel readback");
    puts("GPU_PIXEL_PASS");
    int (*allocate)(const AHardwareBuffer_Desc *, AHardwareBuffer **) = symbol(window, "AHardwareBuffer_allocate");
    void (*release)(AHardwareBuffer *) = symbol(window, "AHardwareBuffer_release");
    AHardwareBuffer_Desc desc = {.width = 1272, .height = 2772, .layers = 1, .format = AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM,
        .usage = AHARDWAREBUFFER_USAGE_GPU_FRAMEBUFFER | AHARDWAREBUFFER_USAGE_COMPOSER_OVERLAY | AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN | AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN};
    AHardwareBuffer *buffer = NULL;
    int rc = allocate(&desc, &buffer);
    if (rc || !buffer) { fprintf(stderr, "FAIL AHardwareBuffer: %d\n", rc); return 1; }
    release(buffer);
    puts("NATIVE_BUFFER_PASS");
    return 0;
}
