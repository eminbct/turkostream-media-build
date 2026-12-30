# TurkoStream Windows x64 medya derlemeleri

[Actions](https://github.com/eminbct/turkostream-media-build/actions) üzerinden elle çalışır.
Bu dizin bağımsız deponun köküdür. `workflows/` altındaki iki tarifin birebir
kopyası yalnız bağımsız depoda `.github/workflows/` altına da konur.
Kaynak kimlikleri [sources.lock.json](sources.lock.json) dosyasındadır.

```sh
repo=eminbct/turkostream-media-build
gh workflow run build-rife.yml -R "$repo" --ref main -f apply_d3d11_interop=true
gh workflow run build-libmpv.yml -R "$repo" --ref main -f apply_rife_patches=true -f apply_d3d11_interop=true
# Karşılaştırma için yamasız ve yalnız bellek yolunu kullanan sürümler
gh workflow run build-libmpv.yml -R "$repo" --ref main -f apply_rife_patches=false
gh workflow run build-libmpv.yml -R "$repo" --ref main -f apply_rife_patches=true
```

| Artefakt | Dosya | Denetim |
| --- | --- | --- |
| `rife-windows-x64` | `rife.dll` | x64 PE, sistem importları, dinamik Vulkan, filtre için 15 C export'u |
| `rife-windows-x64-d3d11` | `rife.dll` | Ayrıca LUID, NT doku içe aktarımı ve bellek serbest bırakma API'leri |
| `libmpv-windows-x64-baseline` | `libmpv-2.dll` | GPL, TLS, gpu-next, motion-algo, statik libdovi, RIFE yok |
| `libmpv-windows-x64-rife` | `libmpv-2.dll` | Aynı denetimler, ek olarak vf_rife export'ları, API ve telemetri |
| `libmpv-windows-x64-rife-d3d11` | `libmpv-2.dll` | Ayrıca paylaşım API adları, `share-memory` ve `hw-shared` |

Her arşivdeki `SHA256SUMS.txt` açılmış DLL içindir. Arşivi açtıktan sonra
`sha256sum -c SHA256SUMS.txt` ile denetleyin. `audit.txt` doğrudan ve gecikmeli
importları, `libdovi.txt` yapılandırma ve bağlayıcı kanıtını gösterir.

## Kaynak ve kapsam

- [rife.cpp](https://github.com/playeriv65/rife.cpp/tree/8361a3e993887fbc9e2c7da84fc1bd92327c6de3)
  için MSVC ile yalnız `rife_engine(rife SHARED)` hedefi derlenir. CUDA eklentisi
  yüklenmez. Vulkan, DXGI ve D3D12 yalnız sistem dizininden açılır.
  DLL, başlık, yükleyici farkı, Apache-2.0 lisansı ve NOTICE birlikte paketlenir.
  Model dahil değildir.
- [zhongfly](https://github.com/zhongfly/mpv-winbuild/tree/1379aa1e4041613cf63c2b98a0bb4faddce84128)
  yamaları ve x64 yapılandırması [shinchiro](https://github.com/shinchiro/mpv-winbuild-cmake/tree/75033c1e5b207aee88d0c44a5839331ba64dfb5d)
  paket tariflerine uygulanır. Kaynakları güncelleyen adım atlanır. mpv ve
  FFmpeg kilitli commit'lerden, libplacebo `8c3c0579afd1fdc42dddc7fc403de715e0b8da68`
  sürümünden derlenir. libplacebo için `-Dlibdovi=enabled -Dvk-proc-addr=disabled`
  kullanılır. mpv'nin Vulkan video çıkışı kapalıdır. Windows'ta gpu-next D3D11
  kullanır. Vulkan sürücüsünü çalışma anında RIFE yükler.
  LLVM-MinGW UCRT 20261215 ve MSYS2 libdovi 3.5.0-1 arşivlerinin SHA-256 değerleri
  indirmeden sonra denetlenir. Diğer geçişli bağımlılıklar upstream tariflerini
  izler. Birebir tekrarlanabilir ikili garantisi yoktur.
- FFmpeg GPL v3, OpenSSL ve libplacebo açıktır. Nonfree, CUDA, CUVID, NVDEC,
  NVENC, ffnvcodec ve FDK AAC kapalıdır. libass korunur. Ayrı Rust derlemesi
  isteyen subrandr kapalıdır. mpv.exe ve el kitabı paketlenmez.
- Bu deponun özgün kodu [GPL-3.0](LICENSE) kapsamındadır. mpv ve FFmpeg
  bileşenlerinin kendi lisansları geçerlidir. Yeniden dağıtım için ilgili
  kaynakları, bağımlılık sürümlerini, betikleri ve lisans bildirimlerini de
  saklayın. CI arşivleri test içindir.

## Filtre kullanımı

Yamalı derleme kilitli rife.cpp içindeki `players/mpv/patches/0001-*` ve
`0002-*` yamalarını, ardından [0003](patches/mpv/0003-turkostream-vf-rife.patch)
yamasını uygular. D3D11 seçeneği son olarak [Win32 yamalarını](patches/win32-interop/README.md)
uygular. İki derleme de aynı `include/rife.h` başlığını kullanır.
Yüklemeden önce uygulama DLL özetini doğrular. `library` için yerel sürücü
harfiyle başlayan ve `/media/rife/rife.dll` ile biten tam yol gerekir.
mpv filtre dizgesinde sürücü harfinden sonraki iki noktayı korumak için yolu
köşeli paranteze alın.

```text
@kmotion:rife=library=[C:/TurkoStream/media/rife/rife.dll]:model=[C:/TurkoStream/media/rife/rife-4.25.lite-exits.gguf]:factor=2:same=0:cut=0.8
```

Oynatıcı `video-sync=audio` ve `interpolation=no` kullanır. Ağ hazır olunca
artan her geçerli PTS çiftinde tek orta kare çıkar. Kesim, durgun görüntü veya
uzun boşlukta önceki görüntü aynı orta PTS ile tekrarlanır. Geçersiz zaman
damgası ve seek sınırları arasında ara kare üretilmez. `factor` kapalıyken
upstream ekran ızgarası korunur. `same` varsayılanı sıfırdır.
Seviyeyi uygulama seçer. `vf-metadata/kmotion` altında `state`, hata varsa `error`,
`made`, `left-out`, `frame-p95-ms`, `level` ve `duplicates` okunabilir.
Isınmadan sonra durma denetimi `made + duplicates` ilerlemesini izlemelidir.

CI'daki C testi gerçek filtre kodunu sahte kare kuyruğuyla sınar. D3D11
sürümünde Windows işi paketlenen DLL ile Rust'ın gönderdiği seçenekleri
`mpv_set_option_string` üzerinden oynatma başlatmadan kontrol eder. Donanımda
HDR, A/V senkronu, kare düşüşü, 50 seek ve 20 aç/kapa denemesi ayrıca gerekir.

D3D11 sürümünde `library` yalnız uygulama dizinindeki `media/rife/rife.dll`
dosyasını açar. Varsayılan `share-memory=yes` ile NV12 ve P010 için GPU
üzerinde dizi diliminden tek dokulu yuvaya kopya yapılır. CPU'ya kare indirilmez.
`hw-shared=yes` etkin filtrede başarılı paylaşımlı çıktıyı gösterir.
`share-memory=no`, sıfırdan büyük `max-width` veya `max-height`, desteklenmeyen
biçim, LUID uyuşmazlığı veya paylaşım hatası düzlemsel bellek yolunu seçer.
Kare indirilemezse filtre yeni kare üretimini durdurur ve kaynak görüntü devam eder.
