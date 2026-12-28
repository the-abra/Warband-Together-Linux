# Warband-Together — Linux & Proton GE Kurulum Rehberi

Bu rehber, Warband-Together istemcisini (ve isteğe bağlı host oturumunu) **Proton GE** altında aynı Wine prefix içinde çalıştırmak için hazırlanmıştır. Bu yaklaşım, projedeki `steam_api64.dll` (Steam SDR rölesi) ve Wine için zaten eklenmiş `plainUDP` soket düzeltmesini doğrudan yeniden kullanır.

## Gereksinimler

1. **Steam** (yerel veya Flatpak kurulumu) ve **Mount & Blade: Warband** (`AppID 48700`)
2. **GE-Proton** (önerilen: güncel `GE-Proton9-*`, `ProtonUp-Qt` ile kurulabilir)
3. **WSE2 `1.1.5.8`** dosyalarının Warband kurulum klasörüne çıkarılmış olması (`mb_warband_wse2_x64.exe`, `steam_api64.dll`, vb.)
4. **CoopCampaign** modül dosyaları (Steam Workshop `3856770358` veya derlenmiş paket)

## 1. Kurulum Doğrulama

```bash
chmod +x tools/linux/*.sh
./tools/linux/install-proton.sh --dry-run
```

Derlenmiş modül klasörünü kurmak için:

```bash
./tools/linux/install-proton.sh --source /yol/to/CoopCampaign
```

Betik, `Modules/Native/map.txt` eksikse yasal yerel kopyanızı `Modules/CoopCampaign/map.txt` konumuna taşır.

## 2. Proton GE / 9.0 ile Başlatma

```bash
make start
```

### Steam Üzerinden Başlatma (Tek `AppID 48700` Oturumu)

Steam aynı anda tek bir `AppID 48700` süreç ağacına izin verir. `CoopCampaignLauncher.exe` zaten `SteamAppId=48700` ile bağlandığı için, launcher çalışırken ikinci kez `steam://rungameid/48700` çağırmak *"Game already running"* hatası verir.

Doğru mimari: **Steam'in kendisi launcher'ı başlatsın**, launcher da **Open Game** ile `mb_warband_wse2_x64_coop5.exe`'yi aynı Steam + Proton 9.0 oturumunun içinde açsın:

1. Steam'de **Mount & Blade: Warband → Özellikler → Başlatma Seçenekleri** alanına şu satırı bir kez yapıştır:
   ```text
   /home/abra/Desktop/Warband-Together/tools/linux/steam-launch-wrapper.sh %command%
   ```
   *(Kendi yolunu görmek için: `make steam-option`)*
2. Steam'de **Uyumluluk → Proton 9.0 (Beta)** seç (WSE2 `1.1.5.8` uyumu için).
3. Artık doğrudan Steam'den **Play** (veya terminalden `make start-steam`) dediğinde Warband Together arayüzü açılır; **Open Game** oyunu aynı Steam oturumu içinde başlatır (*Overlay + oyun süresi + sıfır `Game already running` hatası*).
   *(Klasik Native/WSE2 doğrudan açmak için Launch Options başına `COOP_DIRECT_WSE2=1` ekleyebilirsin.)*

Bu betik otomatik olarak:
- `STEAM_COMPAT_CLIENT_INSTALL_PATH` ve `STEAM_COMPAT_DATA_PATH` (`compatdata/48700`) değişkenlerini ayarlar.
- `COOP_NO_UI_TIMEOUT=1` ve `--no-ui-timeout` ile harici Linux tarayıcısı arka plana alındığında launcher'ın yanlışlıkla kapanmasını engeller.
- `http://127.0.0.1:7288/` arayüzünü yerel `chromium`/`google-chrome`/`brave-browser --app` (yoksa `xdg-open`) penceresinde açar.
- `COOP_STORAGE_DIR` değişkenini prefix içindeki WSE2 depolama yoluna işaret eder (hibrit `coop_cmd.txt` kanalı için).

## 3. Bilinen Linux / Proton Notları

- **Proton 11 (`GE-Proton11-7`) çökmesi (`0xC0000409`):** WSE2 `1.1.5.8` istemcisi (yamalı ve yamasız) `GE-Proton11-7` üzerinde `Present:` sonrası `+0x4C238F` adresinde `0xC0000409` ile çöküyor. **`launch-proton.sh` otomatik olarak `Proton 9.*` / `GE-Proton9-*` tercih eder** ve Steam'in `compatdata/48700` prefix'ini bozmamak için ayrı `compatdata/48700-proton9` prefix'i kullanır.
- **SQLite WAL (`coop_battle_ipc.db`):** Oyun ve sunucu dosyaları mutlaka yerel **ext4 / btrfs / xfs** dosya sisteminde olmalıdır. NFS/SMB/NTFS-3G üzerinde SQLite WAL kilitleme sorunları oluşabilir.
- **Steam Deck:** Desktop Mode'da kurulumu yaptıktan sonra `launch-proton.sh` dosyasını *Add a Non-Steam Game* olarak ekleyip Gaming Mode'dan başlatabilirsiniz.
- **Manuel yol verme:** Otomatik algılama çalışmazsa:
  ```bash
  STEAM_ROOT=/path/to/Steam PROTON_BIN=/path/to/GE-Proton/proton ./tools/linux/launch-proton.sh
  ```
- **Kontrol kanalı (`coop_cmd`):** Windows `AttachConsole` yöntemi Proton GE'de kesintiye uğrarsa, hibrit `coop_cmd.txt` ve SQLite `control_queue` altyapısı (`module_files/lua/coop/battle_ipc.lua`) devreye girmeye hazırdır.
