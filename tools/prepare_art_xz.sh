#!/bin/bash
set -euo pipefail
task_xz_root="$RUNNER_TEMP/aera-packaging-xz-5.8.4"
task_xz_archive="$RUNNER_TEMP/aera-packaging-xz-5.8.4.tar.xz"
test ! -e "$task_xz_root"
mkdir -p "$task_xz_root/source" "$task_xz_root/install"
curl -fsSL --retry 3 --retry-all-errors https://github.com/tukaani-project/xz/releases/download/v5.8.4/xz-5.8.4.tar.xz -o "$task_xz_archive"
printf '%s  %s\n' 4ce24038fd4221e0d13bc1a2de7a4db56e90b92b3bf75321f6c14be73f65de4b "$task_xz_archive" | sha256sum --check --status
tar -xJf "$task_xz_archive" --strip-components=1 -C "$task_xz_root/source"
(
    cd "$task_xz_root/source"
    ./configure --prefix="$task_xz_root/install" --disable-shared --disable-nls
    make -j2
    make install
)
"$task_xz_root/install/bin/xz" --version
printf 'AERA_PACKAGING_XZ=%s\n' "$task_xz_root/install/bin/xz" >>"$GITHUB_ENV"
