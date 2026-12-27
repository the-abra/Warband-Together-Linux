# Warband-Together — Headless Linux Docker / VM Dedicated Server Rehberi

Bu rehber, 7/24 açık kalan bir Linux VPS veya sanal makinede Warband-Together kampanya + sahne havuzunu **Wine + Xvfb + Go headless kontrolcüsü** ile Docker container içinde çalıştırmak içindir.

## Önemli Gereksinimler

1. **Dosya sistemi:** `/data/saves` (SQLite WAL `coop_battle_ipc.db` dahil) mutlaka yerel **ext4 / xfs / btrfs** üzerinde olmalıdır (NFS/SMB üzerinde çalışmaz).
2. **Kaynaklar:** Kampanya + 6 sahne sunucusu için en az **2 vCPU / 3–4 GiB RAM** önerilir (`12` slot için `4+ vCPU / 6+ GiB RAM`).
3. **Telifli `map.txt`:** Kendi yasal Warband kurulumunuzdaki `Modules/Native/map.txt` dosyasını `./native/map.txt` konumuna kopyalayın. WSE2 ikilileri ilk açılışta resmi GitHub release'inden indirilip `config/version.json` SHA-256 değerleriyle doğrulanır.

## Kurulum (Docker Compose)

```bash
cd deploy/linux-server
cp .env.example .env
# .env içindeki COOP_ADMIN_TOKEN ve COOP_DIRECT_UDP_TOKEN değerlerini güçlü rastgele parolalarla değiştirin
mkdir -p native saves config wse2-cache wineprefix backups
cp /path/to/Warband/Modules/Native/map.txt native/map.txt
docker compose up -d --build
```

## Sağlık Kontrolü ve Yönetim (Admin API)

Varsayılan olarak yalnızca `127.0.0.1:7289` üzerinde dinler (güvenlik için dış internete açmayın):

```bash
# Sağlık & durum
curl -fsS http://127.0.0.1:7289/healthz

# Manuel kayıt / duraklatma / devam (Bearer token zorunlu)
curl -X POST -H "Authorization: Bearer $COOP_ADMIN_TOKEN" http://127.0.0.1:7289/admin/save
curl -X POST -H "Authorization: Bearer $COOP_ADMIN_TOKEN" http://127.0.0.1:7289/admin/pause
curl -X POST -H "Authorization: Bearer $COOP_ADMIN_TOKEN" http://127.0.0.1:7289/admin/resume
```

## Yedekleme & Otomatik Yeniden Başlatma

- Günlük yedekleme için `cron`:
  ```cron
  0 4 * * * docker exec warband-together-server /opt/warband-together/backup.sh >> /var/log/warband-backup.log 2>&1
  ```
- VM/bare-metal otomatik başlatma için `deploy/linux-server/warband-together.service` dosyasını `/etc/systemd/system/` altına kopyalayıp `systemctl enable --now warband-together` çalıştırın.
- `SIGTERM` / `docker compose down` sırasında `entrypoint.sh` ve `coop-server` otomatik olarak `coop_cmd.txt` üzerinden `save` ister ve zarifçe kapanır.

## Ağ Notu (Opt-in Direct UDP)

- Normal oyuncu-host oturumları varsayılan olarak **Steam SDR rölesini (IP gizli)** kullanmaya devam eder.
- Headless VPS sunucuda kişisel Steam hesabı açılmaması için **opt-in Direct UDP** geçidi (`COOP_DIRECT_UDP_ADDR=0.0.0.0:7290` + `COOP_DIRECT_UDP_TOKEN`) sabit zamanlı parola doğrulaması (`ConstantTimeCompare`) ile çalışır.
