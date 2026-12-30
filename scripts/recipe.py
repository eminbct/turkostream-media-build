"""Apply policy to the pinned shinchiro recipes after zhongfly's patches."""
import json
from pathlib import Path
import re

sources = json.loads(Path("sources.lock.json").read_text())["sources"]
packages = Path("shinchiro_mpv_winbuild_cmake/packages")
pins = {k: sources[k]["commit"] for k in ("mpv", "ffmpeg")}
pins["libplacebo"] = "8c3c0579afd1fdc42dddc7fc403de715e0b8da68"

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
        recipe = recipe.replace("-Dd3d11=enabled", "-Dd3d11=enabled -Dlibdovi=enabled")
    else:
        # subrandr uses a separate Rust build. Keep libass and avoid that build.
        recipe = recipe.replace("        subrandr\n", "").replace("-Dsubrandr=enabled", "-Dsubrandr=disabled")
        recipe = recipe.replace("-Dlibmpv=true", "-Dlibmpv=true -Dgpl=true -Dcuda-hwaccel=disabled -Dcuda-interop=disabled")
        recipe = recipe.replace("        -Dpdf-build=enabled", "        -Dpdf-build=disabled")
        # Package only the DLL. Keep link evidence before the PE is stripped.
        recipe = recipe.split("    BUILD_COMMAND")[0] + """        -Dc_link_args=-Wl,-Map,mpv-link.map
    BUILD_COMMAND ${EXEC} LTO_JOB=1 ninja -C <BINARY_DIR> libmpv-2.dll
    INSTALL_COMMAND ""
    LOG_DOWNLOAD 1 LOG_CONFIGURE 1 LOG_BUILD 1
)
"""
        assert "-Dgpl=true" in recipe
    path.write_text(recipe)
