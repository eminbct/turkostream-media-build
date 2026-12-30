#!/usr/bin/env bash
set -euo pipefail
root=$PWD
win=$root/shinchiro_mpv_winbuild_cmake
zh=$root/zhongfly_mpv_winbuild
arch=x86_64-w64-mingw32
prefix=$win/clang_root
sys=$prefix/$arch
build=$win/build64
src=$win/src_packages
git config --global user.name 'github-actions[bot]'
git config --global user.email '41898282+github-actions[bot]@users.noreply.github.com'
git config --global --add safe.directory '*'
# Retry unfinished Git builds from a clean checkout. A cached source can
# already contain git-am commits even when the install never completed.
if [[ -d "$build/packages" && ! -f "$prefix/.ready" ]]; then
    for dir in "$build"/packages/*-prefix; do
        name=$(basename "$dir" -prefix)
        if [[ -d "$src/$name/.git" && ! -f "$dir/src/$name-stamp/$name-done" ]]; then
            case "$name" in
                mpv|ffmpeg|libplacebo) continue ;;
            esac
            rm -rf -- "$dir" "$src/$name"
        fi
    done
fi
git -C "$win" apply "$zh"/patch/*.patch
python scripts/recipe.py

# Reuse the pinned zhongfly configure invocation without rolling 'update',
# packaging or toolchain rebuilds. Supply the x64 UCRT SDK separately.
if [[ ! -f "$prefix/.installed" ]]; then
    curl -fsSL --retry 3 https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/llvm-mingw-20261215-ucrt-ubuntu-22.04-x86_64.tar.xz -o llvm.tar.xz
    echo '7f4e94c4c3a22644d55d161c15c3c0cb4aae2373a83af87e460bb8c0af7058be  llvm.tar.xz' | sha256sum -c
    mkdir -p "$prefix"
    tar -xf llvm.tar.xz --strip-components=1 -C "$prefix"
    # The shinchiro wrappers must be regular files, not links into clang.
    rm -f "$prefix/bin/$arch-"{clang++,g++,c++,clang,gcc,as,ld}
    ln -sf "$(command -v pkgconf)" "$prefix/bin/$arch-pkgconf"
    ln -sf "$(command -v pkgconf)" "$prefix/bin/$arch-pkg-config"
    curl -fsSL --retry 3 https://repo.msys2.org/mingw/ucrt64/mingw-w64-ucrt-x86_64-libdovi-3.5.0-1-any.pkg.tar.zst -o dovi.zst
    echo '868c837340dd10e4b8c2c5071c2d3d58f204e266fcf273783cadef7b3f2e3140  dovi.zst' | sha256sum -c
    tar -xf dovi.zst --strip-components=1 -C "$sys" ucrt64/{include/libdovi,lib/libdovi.a,lib/pkgconfig/dovi.pc,share/licenses/libdovi}
    sed -i "s|^prefix=.*|prefix=$sys|" "$sys/lib/pkgconfig/dovi.pc"
    touch "$prefix/.installed"
elif [[ -f "$prefix/.ready" ]]; then
    # Upgrade the old SDK once: retain FFmpeg, rebuild only libplacebo and
    # its two source-only dependencies without the Vulkan loader import.
    if [[ ! -f "$prefix/.no-vk-link" ]]; then
        sed -i '/^    DEPENDS$/,/^    GIT_REPOSITORY/{ /^    GIT_REPOSITORY/!{ /^    DEPENDS$/!{ /^        glad$/!{ /^        fast_float$/!d; }; }; }; }' "$win/packages/libplacebo.cmake"
    fi
    # Installed libraries from the same pinned recipe and runner path.
    sed -i '/^    DEPENDS$/,/^    GIT_REPOSITORY/{ /^    GIT_REPOSITORY/!d; }' "$win/packages/mpv.cmake"
fi
cd "$win"
# Keep the compiler wrappers and sysroot together, and use static C++ runtimes.
sed -n '/^build() {/,/^    cmake -Wno-dev/p' "$zh/build.sh" > configure.sh
echo '}' >> configure.sh
source configure.sh
gitdir=$win buildroot=$win clang_root=$prefix srcdir=$src compiler=clang
extra_option="-DMINGW_INSTALL_PREFIX=$sys -DCLANG_PACKAGES_LTO=OFF -DCLANG_FLAGS=-static -DENABLE_CCACHE=OFF"
build 64 x86_64 ''
"$build/exec" "$arch-gcc" --version
"$prefix/bin/ld.lld" --version
if [[ -f "$prefix/.ready" && ! -f "$prefix/.no-vk-link" ]]; then
    rm -f "$prefix/.ready"
    ninja -C "$build" -j2 libplacebo
    touch "$prefix/.ready"
fi
ninja -C "$build" mpv-download
if [[ -e "$src/mpv/video/filter/rife.h" ]]; then
    git -C "$src/mpv" restore --worktree .
    rm -f "$src/mpv/video/filter/"{rife.h,rife_frames.h,rife_frames_memory.c,rife_frames_d3d11.c,vf_rife.c}
fi
test "$(git -C "$src/mpv" rev-parse HEAD)" = "$(python -c "import json; print(json.load(open('$root/sources.lock.json'))['sources']['mpv']['commit'])")"
if [[ "$PATCHED" == true ]]; then
    for p in "$root"/rife_cpp/players/mpv/patches/000[12]-*.patch "$root"/patches/mpv/0003-turkostream-vf-rife.patch; do
        git -C "$src/mpv" apply --check "$p"
        git -C "$src/mpv" apply "$p"
    done
    if [[ "$INTEROP" == true ]]; then
        interop="$root/patches/win32-interop"
        git -C "$root/rife_cpp" apply --check "$interop/rife-win32-shared.patch"
        git -C "$root/rife_cpp" apply "$interop/rife-win32-shared.patch"
        git -C "$src/mpv" apply --check "$interop/mpv-vf-rife-d3d11.patch"
        git -C "$src/mpv" apply "$interop/mpv-vf-rife-d3d11.patch"
    fi
    cp "$root/rife_cpp/include/rife.h" "$src/mpv/video/filter/"
fi
if [[ ! -f "$prefix/.ready" ]]; then
    if [[ ! -f "$build/packages/ffmpeg-prefix/src/ffmpeg-stamp/ffmpeg-done" ]]; then
        ninja -C "$build" -j2 -k0 ffmpeg
    fi
    test "$(git -C "$src/ffmpeg" rev-parse HEAD)" = "$(python -c "import json; print(json.load(open('$root/sources.lock.json'))['sources']['ffmpeg']['commit'])")"
fi
# Save the library SDK independently of the final DLL link and audit.
ninja -C "$build" -j2 -k0 packages/mpv-prefix/src/mpv-stamp/mpv-configure
touch "$prefix/.ready" "$prefix/.no-vk-link"
ninja -C "$build" -j2 mpv
cd "$root"
mkdir dist
out=$build/packages/mpv-prefix/src/mpv-build
grep -E '^#define PL_HAVE_LIBDOVI' "$sys/include/libplacebo/config.h" > dist/libdovi.txt
grep -m 1 'dovi_parse_unspec62_nalu' "$out/mpv-link.map" >> dist/libdovi.txt
"$prefix/bin/llvm-strip" -s "$out/libmpv-2.dll" -o dist/libmpv-2.dll
cp LICENSE sources.lock.json "$win"/packages/{ffmpeg,mpv,libplacebo}.cmake dist/
cp "$sys/share/licenses/libdovi/LICENSE" dist/LICENSE.libdovi
if [[ "$PATCHED" == true ]]; then
    cp rife_cpp/NOTICE dist/NOTICE.rife
    cp rife_cpp/LICENSE dist/LICENSE.rife
fi
python scripts/audit.py dist/libmpv-2.dll "$PATCHED" "$INTEROP"
