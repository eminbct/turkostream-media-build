# Win32 RIFE integration

Use the revisions from [sources.lock.json](../../sources.lock.json).
Apply the RIFE patch to playeriv65/rife.cpp at
`82e32ca28c8b7e7c219bd62c778ae2d5ca674c56` (Apache-2.0).
mpv-player/mpv at `79b60256433fa170eef34523b9eab89fa81b2802`
(GPL-2.0-or-later build) first needs the decoder and filter patches shipped in
the separate `rife_mpv` checkout at
`8361a3e993887fbc9e2c7da84fc1bd92327c6de3` (Apache-2.0). The Android backend is not a prerequisite.

```sh
# Start with clean, pinned source trees. Use absolute paths for these variables.
git -C "$RIFE" apply --check "$PATCHES/rife-win32-shared.patch"
git -C "$RIFE" apply "$PATCHES/rife-win32-shared.patch"
git -C "$MPV" apply "$RIFE_MPV"/players/mpv/patches/0001-*.patch "$RIFE_MPV"/players/mpv/patches/0002-*.patch
git -C "$MPV" apply "$PATCHES/../mpv/0003-turkostream-vf-rife.patch"
git -C "$MPV" apply --check "$PATCHES/mpv-vf-rife-d3d11.patch"
git -C "$MPV" apply "$PATCHES/mpv-vf-rife-d3d11.patch"
cp "$RIFE/include/rife.h" "$MPV/video/filter/rife.h"
```

Build the Vulkan DLL and enable mpv's RIFE filter. The Windows loader accepts
the executable's `media/rife/rife.dll` only. The D3D11 patch follows 0003 and
keeps its midpoint cadence and configurable cut threshold. The filter uses the
existing adapter selector and checks the network LUID, including cached
networks. The new NT import export takes borrowed handles. The interop patch leaves the upstream
structure layouts unchanged. The legacy rife_open accepts 0.2.1 options.

The mpv path uses 16 single-slice SRV/UAV slots on the decoder device. It
copies the selected decoder slice on the GPU. A lease covers all image refs
including those held by the VO. Each slot has its own timeline, so jobs can
finish out of order. The final queue signal follows any RIFE retry. Keyed mutex
is a second API option for callers that release and reclaim key 1. The mpv pool
uses fences and falls back to planar memory if sharing is unavailable.
`share-memory=no` disables the pool. Explicit size limits also use planar
conversion. The `hw-shared` metadata flag reports successful shared output
while working and switches to `no` on fallback. The transfer probe alone
does not verify playback, model, HDR metadata or frame pacing.
