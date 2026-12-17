# Sunucu kurulumu ve dağıtım (spec 0021, ADR 0013)

Panel ev sunucusunda (192.168.1.111, Ubuntu 26.04, Docker) Compose projesi `bdm` olarak çalışır:
`db` (PostgreSQL 17), `api`, `ai-engine`, `web` ve `ngrok`. Kalıplar GitHub Actions'ta derlenir ve
GHCR'da durur (`ghcr.io/galipce/bdm-{web,api,ai-engine}`); sunucu derlemez, yalnızca indirir.
Sunucudaki her iş `~/bdm/bin/bdm.sh` ile yapılır; hiçbiri `sudo` istemez.

| Dosya / klasör (sunucuda) | Ne |
|---|---|
| `~/bdm/.env` | Gizli değerler (izin 600). Yalnızca siz yazarsınız; adları `deploy/env.example`'da. |
| `~/bdm/bin/bdm.sh` | Sunucu betiği; her başarılı kurulumda o sürümün betiğiyle yenilenir. |
| `~/bdm/current`, `previous`, `pinned` | Çalışan sürüm, bir önceki, sabitlenen (varsa). |
| `~/bdm/releases/<etiket>/compose.yml` | O sürümün Compose dosyası (kalıptan okunur). |
| `~/bdm/backups/*.dump` | Yedekler (`pg_dump -Fc`); 7 günden eskisi silinir. |
| `~/bdm/deploy.log` | Dağıtım kaydı: kurulan, reddedilen, geri dönülen sürüm ve nedeni. Değer yazmaz. |

## 1. Bir kez: GHCR erişimi
1. GitHub → Settings → Developer settings → Personal access tokens → **Tokens (classic)** → yeni token:
   yalnızca `read:packages`, süre 1 yıl. Token'ı kimseyle paylaşmayın.
2. Sunucuda: `docker login ghcr.io -u Galipce` — şifre yerine token'ı yapıştırın. (Docker token'ı
   `~/.docker/config.json`'da saklar; dosya yalnızca sizin kullanıcınıza açıktır.)

## 2. Bir kez: ortam dosyası
```sh
mkdir -p ~/bdm && chmod 700 ~/bdm
nano ~/bdm/.env        # deploy/env.example'daki adlar, gerçek değerlerle
chmod 600 ~/bdm/.env
```
- `JWT_SECRET` ve `EXTERNAL_TOKEN_KEY` yereldeki `.env` ile **birebir aynı** olmalı: taşınan Gmail ve
  Instagram bağlantıları ancak böyle açılır (spec R-8).
- `POSTGRES_PASSWORD` yalnızca harf ve rakam: `openssl rand -hex 24`.
- `NGROK_URL` sabit adresiniz, `https://` olmadan (`t-shirt-guacamole-suspense.ngrok-free.dev`).
- Yönlendirme adresleri (`GOOGLE_REDIRECT_URI`, `INSTAGRAM_REDIRECT_URI`) aynı ngrok adresiyle; Meta ve
  Google ayarları değişmez.
- Google, Instagram ve medya deposu (`MEDIA_S3_*`) satırları isteğe bağlıdır: boş bırakılırsa o özellik kapalı kalır. Örnek değer
  (`CHANGE_ME`, `example…`) kalırsa `check-env` adını uyarı olarak söyler.

## 3. İlk kurulum
Bilgisayarınızdaki ngrok'u kapatın: ücretsiz planda adres aynı anda tek yerden yayınlanır.
```sh
mkdir -p ~/bdm/bin
docker run --rm --entrypoint cat ghcr.io/galipce/bdm-api:main /deploy/bdm.sh > ~/bdm/bin/bdm.sh
sh ~/bdm/bin/bdm.sh check-env     # eksik değeri adıyla söyler
sh ~/bdm/bin/bdm.sh install       # main'i kurar, crontab'a iki satır ekler
sh ~/bdm/bin/bdm.sh status
```
crontab: `update` 5 dakikada bir, `backup` her gece 03:17 (`crontab -l` ile görülür).

## 4. Otomatik güncelleme
main'e bir merge → `check` yeşil → `images` iş akışı üç kalıbı `:<commit>` olarak koyar, üçü de
hazır olunca `:main`'i o commit'e taşır → sunucu en geç 5 dakika içinde görür ve sırayla: kalıpları
indirir, veritabanını yedekler, göçleri çalıştırır, servisleri yeniler, sağlık denetimini bekler
(her servis yeni kalıpla sağlıklı, ngrok çalışıyor). Sürümler hep commit'iyle kurulur; geri dönüş tam
olarak önceki commit'in kalıplarını başlatır. Çalışan ve önceki sürüm dışındaki eski kalıplar ve
klasörler silinir (yalnızca bu uygulamanınkiler).

- Kalıp indirilemezse, yedek alınamazsa ya da veritabanı başlamazsa sürüm bir sonraki çalışmada yeniden
  denenir.
- Göç başarısız olursa servisler hiç değişmez; yeni sürüm başlamaz ya da sağlıksızsa önceki sürüme
  dönülür. Bu iki durumda sürüm **reddedilir** ve main'de daha yeni bir sürüm çıkana kadar denenmez;
  neden `deploy.log`'da, sürüm `bdm.sh status`'ta ("reddedilen") görünür. Sorunu giderdikten sonra
  aynı sürümü yeniden denemek için: `rm ~/bdm/failed && sh ~/bdm/bin/bdm.sh update`.
Çalışan sürüm `bdm.sh status`'ta ve servislerin `/health` yanıtındaki `version`'da (commit) görünür.

## 5. Bir dalı denemek (sabitleme)
1. GitHub → Actions → **images** → *Run workflow* → `ref`: dal adı (ör. `feature/0020-marka-kesfi`).
   Etiket: `branch-` + dal adındaki `/` yerine `-` (ör. `branch-feature-0020-marka-kesfi`).
2. Sunucuda: `sh ~/bdm/bin/bdm.sh pin branch-feature-0020-marka-kesfi`
3. Sabitken otomatik güncelleme bekler; main'de yeni sürüm çıkınca `deploy.log` bunu bir kez yazar.
4. Dal main'e girince: `sh ~/bdm/bin/bdm.sh unpin` (main'in son sürümü kurulur). main, sabit sürümün
   veritabanı şemasını henüz bilmiyorsa göç başarısız olur ve sabit sürüm çalışmaya devam eder.

## 6. Yereldeki veriyi taşıma (bir kez, spec R-8)
Önce verinin şemasını bilen sürüm kurulu olmalı (bugün: 0020 dalı, bölüm 5). Bilgisayarınızda
(`bdm-dev-pg` bu bilgisayardaki yerel Postgres kapsayıcısının adı, `bdm_media_0018` gerçek denemelerin
veritabanı; anahtar, sunucuya giriş için oluşturulan `bdm_server_ed25519`):
```sh
docker exec bdm-dev-pg pg_dump -U bdm -d bdm_media_0018 --no-owner -Fc > bdm_media_0018.dump
scp -i ~/.ssh/bdm_server_ed25519 bdm_media_0018.dump galipce@192.168.1.111:~/bdm/
```
Sunucuda: `sh ~/bdm/bin/bdm.sh restore ~/bdm/bdm_media_0018.dump --yes` — önce mevcut veritabanının
yedeğini alır (alamazsa hiçbir şeye dokunmadan durur), veritabanını yeniden kurar, dökümü yükler,
göçleri çalıştırır, servisleri başlatır.
Sonra döküm dosyasını silin (`rm ~/bdm/bdm_media_0018.dump`): şifreli token'lar içerir.

## 7. Yedekten dönüş
`ls ~/bdm/backups` → `sh ~/bdm/bin/bdm.sh restore ~/bdm/backups/<dosya>.dump --yes`. Göçler geri
alınmaz: daha yeni bir sürümün yedeğini eski sürüme yüklemeyin; önce o sürümü `pin` ile kurun.

## 8. Erişim
- Kullanım: `https://<NGROK_URL>` — oturum yalnızca HTTPS'te açılır (çerezler `Secure`).
- Ev ağı: `http://192.168.1.111:3100` yalnızca tanı içindir (sayfa açılır, giriş tutunmaz; plan A-1).
- Veritabanı, API ve ai-engine dışarıya port açmaz; yalnızca `bdm` Compose ağında görünür.

## 9. Sorun giderme
- `sh ~/bdm/bin/bdm.sh status` — sürüm, sabit, servislerin sağlığı, son 10 kayıt.
- `docker logs --tail 100 bdm-api-1` — bir servisin logu (gizli değer yazmaz).
- Bellek: `docker stats --no-stream` — sınırlar db/api/ai-engine 256 MB, web 320 MB, ngrok 64 MB.
