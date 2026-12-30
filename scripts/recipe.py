"""Apply policy to the pinned shinchiro recipes after zhongfly's patches."""
import json
from pathlib import Path
import re

sources = json.loads(Path("sources.lock.json").read_text())["sources"]
packages = Path("shinchiro_mpv_winbuild_cmake/packages")
pins = {k: sources[k]["commit"] for k in ("mpv", "ffmpeg")}
pins["libplacebo"] = "8c3c0579afd1fdc42dddc7fc403de715e0b8da68"

# Pin the upstream GitHub mirror. The Codeberg endpoint returned HTTP 504.
mujs = packages / "mujs.cmake"
mujs.write_text(mujs.read_text().replace(
    "https://codeberg.org/ccxvii/mujs.git",
    "https://github.com/ArtifexSoftware/mujs.git\n    GIT_TAG a968144dcf3516635e3cb02d1849ccb4401d3668"))
# The filesystem patch needs FILE_ID_INFO from the Windows 8+ headers.
lua = packages / "luajit.cmake"
lua.write_text(lua.read_text().replace("-DUNICODE", "-DUNICODE -D_WIN32_WINNT=0x0A00 -DWINVER=0x0A00"))

# libdvdnav already contains the bitfield ABI fix from the winbuild patch.
dvd = packages / "libdvdnav.cmake"
dvd.write_text(dvd.read_text().replace(
    "    SOURCE_DIR", "    GIT_TAG e399e48a98b83b14d1f4356e6b48c1a8e5484765\n    SOURCE_DIR", 1
).replace("git am --3way", "git apply --reverse --check"))

for name, rev in pins.items():
    path = packages / (name + ".cmake")
    recipe = path.read_text().replace("    SOURCE_DIR", f"    GIT_TAG {rev}\n    SOURCE_DIR", 1)
    if name == "ffmpeg":
        recipe = recipe.replace("        nvcodec-headers\n", "")
        forbidden = sources[name]["forbidden_flags"] + ["--enable-cuda-nvcc", "--enable-ffnvcodec"]
        for flag in forbidden:
            recipe = recipe.replace("        " + flag + "\n", "")
        disable = "\n".join("        " + flag.replace("--enable-", "--disable-") for flag in forbidden)
        recipe = recipe.replace("        --enable-gpl", disable + "\n        --enable-gpl")
        assert not re.search("--enable-(nonfree|cuda|cuvid|nvdec|nvenc|libfdk-aac|ffnvcodec)", recipe)
        assert "--disable-nonfree" in recipe and "--enable-version3" in recipe
    elif name == "libplacebo":
        recipe = recipe.replace("-Dd3d11=enabled", "-Dd3d11=enabled -Dlibdovi=enabled -Dvk-proc-addr=disabled")
    else:
        # subrandr uses a separate Rust build. Keep libass and avoid that build.
        recipe = recipe.replace("        subrandr\n", "").replace("-Dsubrandr=enabled", "-Dsubrandr=disabled")
        recipe = recipe.replace("-Dlibmpv=true", "-Dlibmpv=true -Dgpl=true -Dcuda-hwaccel=disabled -Dcuda-interop=disabled")
        recipe = recipe.replace("        -Dpdf-build=enabled", "        -Dpdf-build=disabled")
        # The Windows VO uses D3D11. Only rife.dll needs a runtime Vulkan loader.
        recipe = recipe.replace("-Dvulkan=enabled", "-Dvulkan=disabled")
        # Package only the DLL. Keep link evidence before the PE is stripped.
        recipe = recipe.split("    BUILD_COMMAND")[0] + """        -Dc_link_args=-Wl,-Map,mpv-link.map,-u,avcodec_configuration
    BUILD_COMMAND ${EXEC} LTO_JOB=1 ninja -C <BINARY_DIR> libmpv-2.dll
    INSTALL_COMMAND ""
    LOG_DOWNLOAD 1 LOG_CONFIGURE 1 LOG_BUILD 1
)
"""
        assert "-Dgpl=true" in recipe
    path.write_text(recipe)

# A partial CI cache includes completed install stamps and their sysroot.
# Keep the ExternalProject definitions (source paths are queried by other
# recipes) but do not invalidate all their Git checkouts on CMake regeneration.
done = {p.name.removesuffix("-done") for p in
        (packages.parent / "build64/packages").glob("*-prefix/src/*-stamp/*-done")}
if done:
    print("Reusing completed packages:", sorted(done))
    for dep in ("uavs3d", "davs2", "x265"):
        if (dep if dep != "x265" else "x265-8+10bit") in done:
            done.add("${ffmpeg_" + dep + "}")
    for path in packages.glob("*.cmake"):
        recipe = path.read_text()
        def keep_missing(match):
            missing = [n for n in match[1].split() if n not in done]
            return "    DEPENDS " + " ".join(missing) if missing else ""
        revised = re.sub(r"^    DEPENDS((?:\n        [^\n ]+)+| [^\n]+)$",
                         keep_missing, recipe, flags=re.M)
        if revised != recipe:
            path.write_text(revised)
