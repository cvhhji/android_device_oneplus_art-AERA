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
static struct android_namespace_t *graphics_namespace;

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
    android_dlextinfo ext = {.flags = ANDROID_DLEXT_USE_NAMESPACE, .library_namespace = graphics_namespace};
    void *handle = graphics_namespace && !strncmp(path, "/vendor/", 8)
        ? android_dlopen_ext(path, flags, &ext) : dlopen(path, flags);
    if (!handle) fail(path);
    printf("LOADED %s\n", path);
    return handle;
}

static void *symbol(void *handle, const char *name) {
    void *value = dlsym(handle, name);
    if (!value) fail(name);
    return value;
}

static char *read_source(const char *path) {
    FILE *stream = fopen(path, "rb");
    if (!stream || fseek(stream, 0, SEEK_END)) fail("shader file");
    long length = ftell(stream);
    if (length <= 0 || length > 1048576 || fseek(stream, 0, SEEK_SET)) fail("shader length");
    char *source = calloc((size_t)length + 1, 1);
    if (!source || fread(source, 1, (size_t)length, stream) != (size_t)length) fail("shader read");
    fclose(stream);
    return source;
}

static void check_shaders(void *gles, const char *vertex_path, const char *fragment_path) {
    GLuint (*create)(GLenum) = symbol(gles, "glCreateShader");
    void (*source)(GLuint, GLsizei, const GLchar *const *, const GLint *) = symbol(gles, "glShaderSource");
    void (*compile)(GLuint) = symbol(gles, "glCompileShader");
    void (*status)(GLuint, GLenum, GLint *) = symbol(gles, "glGetShaderiv");
    void (*shader_log)(GLuint, GLsizei, GLsizei *, GLchar *) = symbol(gles, "glGetShaderInfoLog");
    GLuint (*program_create)(void) = symbol(gles, "glCreateProgram");
    void (*attach)(GLuint, GLuint) = symbol(gles, "glAttachShader");
    void (*link)(GLuint) = symbol(gles, "glLinkProgram");
    void (*program_status)(GLuint, GLenum, GLint *) = symbol(gles, "glGetProgramiv");
    void (*program_log)(GLuint, GLsizei, GLsizei *, GLchar *) = symbol(gles, "glGetProgramInfoLog");
    GLuint shaders[2];
    const char *paths[2] = {vertex_path, fragment_path};
    const GLenum types[2] = {GL_VERTEX_SHADER, GL_FRAGMENT_SHADER};
    for (unsigned int i = 0; i < 2; ++i) {
        char *text = read_source(paths[i]);
        shaders[i] = create(types[i]);
        const char *input = text;
        source(shaders[i], 1, &input, NULL);
        printf("SHADER_COMPILE_BEGIN %s\n", paths[i]);
        compile(shaders[i]);
        GLint ok = 0;
        status(shaders[i], GL_COMPILE_STATUS, &ok);
        char message[4096] = {0};
        shader_log(shaders[i], sizeof(message), NULL, message);
        printf("SHADER_COMPILE_RESULT %d %s\n", ok, message);
        free(text);
        if (!ok) fail("shader compile");
    }
    GLuint program = program_create();
    attach(program, shaders[0]);
    attach(program, shaders[1]);
    puts("SHADER_LINK_BEGIN");
    link(program);
    GLint ok = 0;
    program_status(program, GL_LINK_STATUS, &ok);
    char message[4096] = {0};
    program_log(program, sizeof(message), NULL, message);
    printf("SHADER_LINK_RESULT %d %s\n", ok, message);
    if (!ok) fail("shader link");
}

int main(int argc, char **argv) {
    setbuf(stdout, NULL);
    if (access("/vendor/etc/display/formats.json", R_OK)) fail("display formats");
    load("/system/lib64/liblog.so", RTLD_NOW | RTLD_GLOBAL);
    load("/system/lib64/libc++.so", RTLD_NOW | RTLD_GLOBAL);
    void *api = load("/system/lib64/libdl_android.so", RTLD_NOW | RTLD_LOCAL);
    typedef struct android_namespace_t *(*Create)(const char *, const char *, const char *, uint64_t, const char *, struct android_namespace_t *);
    typedef bool (*Link)(struct android_namespace_t *, struct android_namespace_t *, const char *);
    Create create = (Create)symbol(api, "android_create_namespace");
    Link link = (Link)symbol(api, "android_link_namespaces");
    bool isolated = getenv("AERA_GPU_ISOLATED") && !strcmp(getenv("AERA_GPU_ISOLATED"), "1");
    const char *stock_paths = getenv("AERA_GPU_STOCK_PATH");
    if (!stock_paths) stock_paths = "/vendor/art-abi/lib64";
    char vendor_paths[4096];
    int written = snprintf(vendor_paths, sizeof(vendor_paths), "%s:/vendor/lib64:/vendor/lib64/egl:/vendor/lib64/hw:/vendor/aera-art-gpu/lib64", stock_paths);
    if (written < 0 || (size_t)written >= sizeof(vendor_paths)) fail("namespace path length");
    struct android_namespace_t *ns = create("art_gpu_probe_hash", isolated ? vendor_paths : NULL, NULL,
                                             1U, isolated ? "/vendor:/tmp" : "/vendor/art-abi/lib64", NULL);
    if (!ns) fail("create namespace");
    if (!link(ns, NULL, "libc.so:libm.so:libdl.so:liblog.so:libdl_android.so:ld-android.so")) fail("link namespace");
    puts("NAMESPACE_READY");
    android_dlextinfo ext = {.flags = ANDROID_DLEXT_USE_NAMESPACE, .library_namespace = ns};
    void *stock = android_dlopen_ext("/vendor/art-abi/lib64/libc++.so", RTLD_NOW | RTLD_LOCAL, &ext);
    if (!stock) fail("stock libc++");
    vendor_hash = (size_t (*)(const void *, size_t))symbol(stock, "_ZNSt3__113__hash_memoryEPKvm");
    Dl_info owner;
    if (!dladdr((void *)vendor_hash, &owner) || !owner.dli_fname || strcmp(owner.dli_fname, "/vendor/art-abi/lib64/libc++.so")) fail("hash owner");
    printf("HASH_READY %s %zx\n", owner.dli_fname, vendor_hash("aera", 4));
    if (isolated) {
        graphics_namespace = ns;
        puts("GRAPHICS_NAMESPACE_ISOLATED");
    }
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
    printf("GL_VERSION %s\nGLSL_VERSION %s\n", get_string(GL_VERSION), get_string(GL_SHADING_LANGUAGE_VERSION));
    if (argc == 3) check_shaders(gles, argv[1], argv[2]);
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
