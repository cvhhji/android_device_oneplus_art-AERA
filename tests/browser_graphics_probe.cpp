#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

static void Need(bool value, const char* message) {
    if (!value) throw std::runtime_error(message);
}

static GLuint Shader(GLenum kind, const char* source) {
    GLuint shader = glCreateShader(kind);
    glShaderSource(shader, 1, &source, nullptr);
    glCompileShader(shader);
    GLint compiled = 0;
    glGetShaderiv(shader, GL_COMPILE_STATUS, &compiled);
    if (!compiled) {
        char log[4096]{};
        glGetShaderInfoLog(shader, sizeof(log), nullptr, log);
        throw std::runtime_error(log);
    }
    return shader;
}

static GLuint Texture(int width, int height, const void* pixels) {
    GLuint texture = 0;
    glGenTextures(1, &texture);
    glBindTexture(GL_TEXTURE_2D, texture);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, width, height, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
    return texture;
}

int main(int argc, char** argv) {
    try {
        Need(argc == 2 || argc == 3, "Pass an output PPM path and an optional texture-query test mode");
        const std::string mode = argc == 3 ? argv[2] : "normal";
        Need(mode == "normal" || mode == "fragment-size" || mode == "vertex-size" || mode == "texel-fetch" ||
             mode == "interpolated-highp" || mode == "fragment-coordinate" || mode == "uv-only" ||
             mode == "explicit-lod" || mode == "explicit-lod-lowp" || mode == "generated-uv" ||
             mode == "vertex-id" || mode == "separate-stream" || mode == "padded-stream", "Unknown graphics diagnostic mode");
        auto get_display = reinterpret_cast<PFNEGLGETPLATFORMDISPLAYEXTPROC>(eglGetProcAddress("eglGetPlatformDisplayEXT"));
        Need(get_display, "No EGL platform display entry");
        EGLDisplay display = get_display(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, nullptr);
        Need(display != EGL_NO_DISPLAY && eglInitialize(display, nullptr, nullptr), "EGL initialization failed");
        Need(eglBindAPI(EGL_OPENGL_ES_API), "OpenGL ES API selection failed");
        const EGLint attributes[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT,
            EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_NONE};
        EGLConfig config{};
        EGLint count = 0;
        Need(eglChooseConfig(display, attributes, &config, 1, &count) && count == 1, "No EGL ES3 configuration");
        const EGLint context_attributes[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
        EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT, context_attributes);
        Need(context != EGL_NO_CONTEXT && eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, context), "No surfaceless ES3 context");
        std::printf("Renderer: %s\nVersion: %s\n", glGetString(GL_RENDERER), glGetString(GL_VERSION));
        constexpr int width = 1080, height = 2100;
        std::vector<unsigned char> source(width * height * 4);
        for (int y = 0; y < height; ++y) for (int x = 0; x < width; ++x) {
            auto* pixel = &source[(y * width + x) * 4];
            pixel[0] = static_cast<unsigned char>((x * 255) / (width - 1));
            pixel[1] = static_cast<unsigned char>((y * 255) / (height - 1));
            pixel[2] = mode == "uv-only" ? 0 : static_cast<unsigned char>(((x / 67 + y / 91) & 1) ? 224 : 32);
            pixel[3] = 255;
        }
        const GLuint input = Texture(width, height, source.data());
        const GLuint output = Texture(width, height, nullptr);
        GLuint framebuffer = 0;
        glGenFramebuffers(1, &framebuffer);
        glBindFramebuffer(GL_FRAMEBUFFER, framebuffer);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, output, 0);
        Need(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE, "Incomplete diagnostic framebuffer");
        const char* vertex = "#version 300 es\nprecision highp float;layout(location=0) in vec2 position;layout(location=1) in vec2 texcoord;out highp vec2 uv;uniform mat4 transform;void main(){gl_Position=transform*vec4(position,0.0,1.0);uv=texcoord;}";
        const char* fragment = "#version 300 es\nprecision highp float;in highp vec2 uv;uniform sampler2D image;out vec4 color;void main(){color=texture(image,uv);}";
        if (mode == "generated-uv")
            vertex = "#version 300 es\nprecision highp float;layout(location=0) in vec2 position;out highp vec2 uv;uniform mat4 transform;void main(){gl_Position=transform*vec4(position,0.0,1.0);uv=position*0.5+0.5;}";
        if (mode == "vertex-id")
            vertex = "#version 300 es\nprecision highp float;out highp vec2 uv;uniform mat4 transform;void main(){vec2 points[4]=vec2[4](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,1));vec2 position=points[gl_VertexID];gl_Position=transform*vec4(position,0.0,1.0);uv=position*0.5+0.5;}";
        if (mode == "fragment-size")
            fragment = "#version 300 es\nprecision highp float;precision highp int;uniform highp sampler2D image;out vec4 color;void main(){vec2 size=vec2(textureSize(image,0));color=texture(image,gl_FragCoord.xy/size);}";
        if (mode == "vertex-size")
            vertex = "#version 300 es\nprecision highp float;precision highp int;layout(location=0) in vec2 position;layout(location=1) in vec2 texcoord;out highp vec2 uv;uniform mat4 transform;uniform highp sampler2D image;void main(){vec2 scale=vec2(textureSize(image,0))/vec2(1080.0,2100.0);gl_Position=transform*vec4(position*scale,0.0,1.0);uv=texcoord;}";
        if (mode == "vertex-size" || mode == "interpolated-highp")
            fragment = "#version 300 es\nprecision highp float;in highp vec2 uv;uniform highp sampler2D image;out vec4 color;void main(){color=texture(image,uv);}";
        if (mode == "texel-fetch")
            fragment = "#version 300 es\nprecision highp float;precision highp int;uniform highp sampler2D image;out vec4 color;void main(){color=texelFetch(image,ivec2(gl_FragCoord.xy),0);}";
        if (mode == "fragment-coordinate")
            fragment = "#version 300 es\nprecision highp float;uniform highp sampler2D image;out vec4 color;void main(){color=texture(image,gl_FragCoord.xy/vec2(1080.0,2100.0));}";
        if (mode == "uv-only")
            fragment = "#version 300 es\nprecision highp float;in highp vec2 uv;out vec4 color;void main(){color=vec4(uv,0.0,1.0);}";
        if (mode == "explicit-lod")
            fragment = "#version 300 es\nprecision highp float;in highp vec2 uv;uniform highp sampler2D image;out vec4 color;void main(){color=textureLod(image,uv,0.0);}";
        if (mode == "explicit-lod-lowp")
            fragment = "#version 300 es\nprecision highp float;in highp vec2 uv;uniform sampler2D image;out vec4 color;void main(){color=textureLod(image,uv,0.0);}";
        const GLuint vs = Shader(GL_VERTEX_SHADER, vertex), fs = Shader(GL_FRAGMENT_SHADER, fragment);
        const GLuint program = glCreateProgram();
        glAttachShader(program, vs);
        glAttachShader(program, fs);
        glLinkProgram(program);
        GLint linked = 0;
        glGetProgramiv(program, GL_LINK_STATUS, &linked);
        if (!linked) {
            char log[4096]{};
            glGetProgramInfoLog(program, sizeof(log), nullptr, log);
            throw std::runtime_error(std::string("Diagnostic program link failed: ") + log);
        }
        glUseProgram(program);
        const GLfloat transform[] = {1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1};
        glUniformMatrix4fv(glGetUniformLocation(program, "transform"), 1, GL_FALSE, transform);
        glUniform1i(glGetUniformLocation(program, "image"), 0);
        const GLfloat vertices[] = {-1,-1,0,0, 1,-1,1,0, 1,1,1,1, -1,1,0,1};
        const GLuint indices[] = {0,1,2, 0,2,3};
        GLuint array = 0, buffers[3]{};
        glGenVertexArrays(1, &array);
        glBindVertexArray(array);
        glGenBuffers(3, buffers);
        glBindBuffer(GL_ARRAY_BUFFER, buffers[0]);
        if (mode == "padded-stream") {
            std::vector<GLfloat> padded(vertices, vertices + 16);
            padded.resize(32, 0);
            glBufferData(GL_ARRAY_BUFFER, padded.size() * sizeof(GLfloat), padded.data(), GL_STATIC_DRAW);
        } else {
            glBufferData(GL_ARRAY_BUFFER, sizeof(vertices), vertices, GL_STATIC_DRAW);
        }
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, buffers[1]);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof(indices), indices, GL_STATIC_DRAW);
        glEnableVertexAttribArray(0);
        glEnableVertexAttribArray(1);
        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(GLfloat), nullptr);
        glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(GLfloat), reinterpret_cast<void*>(2 * sizeof(GLfloat)));
        if (mode == "separate-stream") {
            const GLfloat coordinates[] = {0,0, 1,0, 1,1, 0,1};
            glBindBuffer(GL_ARRAY_BUFFER, buffers[2]);
            glBufferData(GL_ARRAY_BUFFER, sizeof(coordinates), coordinates, GL_STATIC_DRAW);
            glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 2 * sizeof(GLfloat), nullptr);
        }
        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D, input);
        glViewport(0, 0, width, height);
        glDisable(GL_DITHER);
        glClearColor(1, 0, 1, 1);
        glClear(GL_COLOR_BUFFER_BIT);
        glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_INT, nullptr);
        glFinish();
        Need(glGetError() == GL_NO_ERROR, "OpenGL ES command failed");
        std::vector<unsigned char> pixels(source.size());
        glReadPixels(0, 0, width, height, GL_RGBA, GL_UNSIGNED_BYTE, pixels.data());
        Need(glGetError() == GL_NO_ERROR, "Framebuffer readback failed");
        size_t different = 0;
        for (size_t index = 0; index < pixels.size(); index += 4)
            if (std::abs(int(pixels[index]) - int(source[index])) > 1 || std::abs(int(pixels[index + 1]) - int(source[index + 1])) > 1 ||
                    pixels[index + 2] != source[index + 2] || pixels[index + 3] != 255) ++different;
        std::ofstream image(argv[1], std::ios::binary);
        Need(bool(image), "Cannot create diagnostic image");
        image << "P6\n" << width << " " << height << "\n255\n";
        for (size_t index = 0; index < pixels.size(); index += 4) image.write(reinterpret_cast<const char*>(pixels.data() + index), 3);
        Need(bool(image), "Diagnostic image write failed");
        glDeleteBuffers(3, buffers);
        glDeleteVertexArrays(1, &array);
        glDeleteProgram(program);
        glDeleteShader(vs);
        glDeleteShader(fs);
        glDeleteFramebuffers(1, &framebuffer);
        glDeleteTextures(1, &input);
        glDeleteTextures(1, &output);
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        eglDestroyContext(display, context);
        eglTerminate(display);
        std::printf("Mode: %s; Pixels: %d; mismatches: %zu\n", mode.c_str(), width * height, different);
        Need(different == 0, "The textured indexed rectangle was distorted");
        std::puts("PASS: surfaceless EGL, indexed textured geometry, matrix, full-size image and RGBA readback");
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "FAIL: %s (EGL 0x%x GL 0x%x)\n", error.what(), eglGetError(), glGetError());
        return 1;
    }
}
