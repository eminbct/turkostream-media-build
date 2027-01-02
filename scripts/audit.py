"""Check PE32+ imports (including delayed ones), exports and feature markers."""
import hashlib
import re
import sys
from pathlib import Path

import pefile

dll = Path(sys.argv[1])
data = dll.read_bytes()
pe = pefile.PE(data=data, fast_load=True)
pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_" + n]
                                       for n in ("IMPORT", "DELAY_IMPORT", "EXPORT")])
imports = {entry.dll.decode().lower() for kind in ("IMPORT", "DELAY_IMPORT")
           for entry in getattr(pe, "DIRECTORY_ENTRY_" + kind, [])}
exports = {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name}
report = ["Imports: " + ", ".join(sorted(imports))]
print(report[0])


def require(ok, label):
    if not ok:
        sys.exit("Failed: " + label)
    report.append("Passed: " + label)


require(pe.FILE_HEADER.Machine == 0x8664 and pe.is_dll() and imports, "Windows x64 DLL")
require(not any(re.search("cuda|nvcuvid|nvencode|nvdec|nvenc|fdk|nonfree|^rife", i)
                for i in imports), "no CUDA, FDK, nonfree or RIFE imports")
api = """rife_open rife_close rife_interpolate rife_pass rife_compare rife_compare_on_gpu
rife_find_level rife_level_name rife_pick_level rife_level_milliseconds rife_set_gap
rife_error rife_error_code rife_best_gpu rife_describe_gpu""".split()
interop_api = ["rife_gpu_of_adapter", "rife_get_device_luid", "rife_import_d3d11_v1", "rife_free_memory"]
if dll.name == "rife.dll":
    system = {"kernel32.dll", "advapi32.dll", "user32.dll", "ole32.dll", "shell32.dll",
              "bcrypt.dll", "ntdll.dll", "ws2_32.dll", "gdi32.dll", "shlwapi.dll"}
    require(all(i in system or i.startswith("api-ms-win-") for i in imports), "system imports only")
    require("vulkan-1.dll".encode("utf-16le") in data, "dynamic Vulkan loader")
    for driver in ("rife-cuda.dll", "nvcuda.dll"):
        require(driver.encode("utf-16le") not in data, "no runtime lookup of " + driver)
    for symbol in api + (interop_api if sys.argv[2] == "true" else []):
        require(symbol in exports, symbol)
else:
    system = {name + ".dll" for name in """advapi32 avicap32 avrt bcrypt bcryptprimitives crypt32 d2d1 d3d11
        dwmapi dwrite dxgi gdi32 imm32 iphlpapi kernel32 ntdll ole32 oleaut32 opengl32
        secur32 setupapi shcore shell32 shlwapi user32 userenv uxtheme version winmm
        wldap32 ws2_32""".split()}
    require(all(i in system or i.startswith("api-ms-win-")
                for i in imports), "system imports only, no Vulkan loader dependency")
    for symbol in ("mpv_create", "mpv_initialize", "mpv_command", "mpv_terminate_destroy"):
        require(symbol in exports, symbol)
    for key in ("motion-algo", "gpu-next"):
        require(key.encode() in data, key)
    # LLD can discard the unused avcodec_configuration function. Inspect the
    # actual static archive and require linkage in the final mpv map.
    archive = Path("shinchiro_mpv_winbuild_cmake/clang_root/x86_64-w64-mingw32/lib/libavcodec.a")
    link_map = Path("shinchiro_mpv_winbuild_cmake/build64/packages/mpv-prefix/src/mpv-build/mpv-link.map")
    require("avcodec_send_packet" in link_map.read_text(errors="replace"), "FFmpeg linked")
    config = archive.read_bytes()
    for key in ("--enable-libplacebo", "--enable-openssl",
                "--enable-gpl", "--enable-version3", "--disable-nonfree", "--disable-ffnvcodec",
                "--disable-cuda", "--disable-cuvid", "--disable-nvdec", "--disable-nvenc",
                "--disable-libfdk-aac"):
        require(key.encode() in config, "libavcodec.a " + key)
    require(not re.search(rb"--enable-(?:nonfree|cuda|cuvid|nvdec|nvenc|ffnvcodec|libfdk-aac)", config + data),
            "FFmpeg configuration")
    patched = sys.argv[2] == "true"
    for symbol in ("mpv_rife_drop", "mpv_rife_rest", "mpv_audio_tap_set_enabled",
                   "mpv_audio_tap_info_get", "mpv_audio_tap_read"):
        require((symbol in exports) == patched, f"{symbol} exported={patched}")
    for key in api + ["frame-p95-ms", "left-out"]:
        require((key.encode() in data) == patched, f"vf_rife {key} present={patched}")
    interop = sys.argv[3] == "true"
    if interop:
        vf = Path("shinchiro_mpv_winbuild_cmake/src_packages/mpv/video/filter/vf_rife.c")
        require(re.search(r"if \(p->frames.share_memory\)\s+p->max_out = 5;", vf.read_text()),
                "vf_rife shared textures max_out=5")
    for key in interop_api + ["hw-shared", "share-memory"]:
        require((key.encode() + b"\0" in data) == interop, f"D3D11 {key} present={interop}")
    if patched:
        for key in ("state", "error", "made", "level", "duplicates", "factor", "same", "cut",
                    "max-width", "max-height", "library", "model"):
            require(key.encode() + b"\0" in data, "vf_rife " + key)
    require("dovi_parse_unspec62_nalu" in dll.with_name("libdovi.txt").read_text(),
            "static libdovi parser linked")
digest = hashlib.sha256(data).hexdigest() + "  " + dll.name
dll.with_name("audit.txt").write_text("\n".join(report) + "\n")
dll.with_name("SHA256SUMS.txt").write_text(digest + "\n")
print(digest)
