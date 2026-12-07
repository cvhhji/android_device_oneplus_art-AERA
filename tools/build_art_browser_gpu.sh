#!/bin/sh
set -eu
apk add --no-cache build-base git ca-certificates meson ninja cmake python3 py3-mako py3-yaml py3-packaging bison flex libdrm-dev expat-dev zlib-dev linux-headers glslang vulkan-headers vulkan-loader-dev elfutils-dev mesa-dev
apk info -v >gpu-runtime-build/BUILD_PACKAGES
mesa_root=/tmp/aera-art-mesa
trap 'if [ -f "$mesa_root/build-art/meson-logs/meson-log.txt" ]; then cp "$mesa_root/build-art/meson-logs/meson-log.txt" gpu-runtime-build/meson-log.txt; fi' EXIT
mesa_commit=406c855703729224ee9eb2cbe9334f687167f99d
git init "$mesa_root"
git -C "$mesa_root" remote add origin https://github.com/lfdevs/mesa-for-android-container.git
git -C "$mesa_root" fetch --depth=1 origin "$mesa_commit"
git -C "$mesa_root" checkout --detach FETCH_HEAD
test "$(git -C "$mesa_root" rev-parse HEAD)" = "$mesa_commit"
python3 tools/patch_art_mesa.py "$mesa_root" gpu-runtime-build/mesa-source.json
meson setup "$mesa_root/build-art" "$mesa_root" --wrap-mode=nofallback --buildtype=release --prefix=/usr --libdir=lib \
    -Dplatforms= -Dgallium-drivers= -Dvulkan-drivers=freedreno -Dfreedreno-kmds=kgsl \
    -Dllvm=disabled -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dgles1=disabled -Dgles2=disabled \
    -Dopengl=false -Dlibunwind=disabled -Dbuild-tests=false -Dzstd=disabled -Dspirv-tools=disabled \
    "-Dcpp_link_args=['-static-libstdc++','-static-libgcc']"
ninja -C "$mesa_root/build-art" -j2 src/freedreno/vulkan/libvulkan_freedreno.so
cp "$mesa_root/build-art/src/freedreno/vulkan/libvulkan_freedreno.so" gpu-runtime-build/
strip --strip-unneeded gpu-runtime-build/libvulkan_freedreno.so
g++ -std=c++17 -O2 -Wall -Wextra -Werror -static-libstdc++ -static-libgcc tests/browser_gpu_probe.cpp -lvulkan -o gpu-runtime-build/gpu-probe
g++ -std=c++17 -O2 -Wall -Wextra -Werror -static-libstdc++ -static-libgcc tests/browser_graphics_probe.cpp -lEGL -lGLESv2 -o gpu-runtime-build/graphics-probe
glslangValidator -V --target-env vulkan1.1 -S comp tests/browser_gpu_probe.comp -o gpu-runtime-build/gpu-probe.spv
readelf -d gpu-runtime-build/libvulkan_freedreno.so >gpu-runtime-build/driver-dynamic.txt
readelf -h gpu-runtime-build/libvulkan_freedreno.so >gpu-runtime-build/driver-elf.txt
cp "$mesa_root/docs/license.rst" gpu-runtime-build/MESA_LICENSE.rst
