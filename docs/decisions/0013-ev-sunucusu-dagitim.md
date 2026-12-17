# ADR 0013 — Ev sunucusunda kapsayıcılarla çalışma, GHCR kalıpları ve sunucunun kendisinin çektiği dağıtım

- Status: Accepted
- Date: 2026-12-17

## Context
Panel (web, API, ai-engine, PostgreSQL) şimdiye kadar yalnızca geliştiricinin bilgisayarında çalıştı;
bellek yetmediği için servisler sık kapanıyor, gerçek Meta ve Anthropic denemeleri yarıda kalıyor (spec
0021). Ürün sahibinin ev ağında bir Ubuntu 26.04 sunucusu var (192.168.1.111; Docker 29 ve Compose 2.40;
4 çekirdek; ~1.5 GB boş bellek; aynı sunucuda başka uygulamalar 5432, 8000, 8001, 8081'i kullanıyor;
`sudo` şifre istiyor). Genel sabit IP var, alan adı yok. Meta ve Google, herkese açık ve geçerli
sertifikalı bir HTTPS yönlendirme adresi istiyor; bugün bu adres ngrok'un sabit adresi. Ürün sahibi
main'e giren her değişikliğin kendiliğinden sunucuya gelmesini istiyor (spec 0021 C-5).

## Decision
1. **Kapsayıcılar ve Compose.** Her servis bir Docker kalıbıdır; sunucuda tek bir Compose projesi
   (`bdm`) dört servisi ve ngrok'u çalıştırır. `restart: unless-stopped` sunucu açılınca hepsini geri
   getirir (sudo gerekmez). Her kapsayıcının bellek üst sınırı vardır. Yalnızca web ev ağına bir port açar;
   veritabanı, API ve ai-engine yalnızca Compose ağında görünür.
2. **Kalıplar CI'da derlenir, GHCR'da durur.** `check` iş akışı main'de yeşil bitince ayrı bir iş akışı
   üç kalıbı derler ve `ghcr.io/galipce/bdm-<servis>:<commit>` ile `:main` etiketleriyle koyar. Bir dalın
   derlemesi aynı iş akışıyla elle istenir (`workflow_dispatch`, dal etiketi). Sunucu kalıp derlemez.
3. **Sunucu yeni sürümü kendisi çeker.** Sunucudaki `bdm` betiği kullanıcı crontab'ından birkaç dakikada
   bir `:main` etiketinin işaret ettiği sürümü (kalıptaki commit, `APP_VERSION`) denetler; `:main`
   yalnızca üç kalıp da hazır olunca taşınır. Sürümler hep commit'iyle kurulur (geri dönüş tam olarak
   önceki commit'in kalıplarını başlatır). Yeni sürüm varsa: kilit alır, veritabanını yedekler,
   yeni API kalıbıyla göçleri çalıştırır, servisleri yeniler, sağlık denetimini bekler; başaramazsa
   önceki sürüme döner. Elle kurulan bir sürüm sabitlenir; sabitken otomatik dağıtım bekler. Dışarıdan
   sunucuya bağlantı (SSH, webhook, runner) yoktur.
4. **HTTPS ngrok kapsayıcısından.** Mevcut sabit ngrok adresi sunucudaki ngrok kapsayıcısından web'e
   yönlenir; Meta ve Google ayarları değişmez. Alan adı alınınca bu madde yeniden açılır.
5. **Sırlar sunucuda tek dosyada.** Gizli değerler sunucuda `~/bdm/.env` dosyasındadır (izin 600);
   kalıplara gömülmez, CI'a girmez. Sunucunun GHCR erişimi yalnızca `read:packages` yetkili süreli bir
   token'ladır.

## Consequences
- Sunucu dışarıya hiçbir yönetim kapısı açmaz; GitHub'a yalnızca kalıp yazma yetkisi gerekir
  (`GITHUB_TOKEN`, `packages: write`). Bir saldırganın main'e kod sokması yine sunucuya ulaşır: main'in
  korunması (CI yeşil + insan onayı) dağıtımın da güvencesidir.
- Dağıtım gecikmesi: merge'den sonra CI + derleme (~10–15 dk) + denetim aralığı (≤5 dk).
- Göçler ileri gider ve geri alınmaz; geri dönüş uygulamayı eski kalıba döndürür, şemayı değil. Bu yüzden
  göçler geriye uyumlu yazılmaya devam eder; bozulursa yedekten elle dönülür (belgede).
- ngrok ücretsiz planında adres aynı anda tek yerden yayınlanır: yerel ngrok kapalı tutulur.
- Kimlik çerezleri `Secure` olduğundan ev ağındaki `http://` adresinden oturum açılamaz; ev ağı portu
  yalnızca tanı içindir, kullanım ngrok adresindendir.
- Yedekler aynı diskte (V1); disk arızasına karşı koruma yok.
- Python kalıpları bugünkü `requirements.txt`'i kurar (test araçları dahil, ~50 MB fazla); ayrıştırma
  sonraki iş.

## Alternatives considered
- **Sunucuda derleme:** ek hesap gerektirmez; Next derlemesi 1–2 GB bellek ister, sunucudaki diğer
  uygulamalar çalışırken swap'a düşer — reddedildi (C-3).
- **GitHub'dan SSH ile dağıtım:** modemde SSH portu açılır, GitHub'a sunucu anahtarı verilir; en geniş
  saldırı yüzeyi — reddedildi.
- **Sunucuda GitHub self-hosted runner:** hızlı; depodaki iş akışları sunucuda kod çalıştırabilir hale
  gelir, ~200 MB bellek tutar — reddedildi.
- **Watchtower benzeri hazır güncelleyici:** göç, yedek, sağlık denetimi ve geri dönüş sırasını bilmez;
  Docker soketini isteyen bir kapsayıcı daha — reddedildi.
- **Caddy + Let's Encrypt:** alan adı yok; IP için sertifika pratik değil — alan adı alınınca.

## Revisit triggers
- Alan adı alındığında (Caddy/Cloudflare Tunnel, Meta/Google yönlendirme adreslerinin taşınması).
- Gerçek kullanıcılar sunucuyu kullanmaya başladığında (yedeğin sunucu dışına kopyası, izleme).
- Sunucunun belleği yetmediğinde ya da başka bir sunucuya geçildiğinde.
- Göçlerden biri geriye uyumlu yazılamadığında (bakım penceresi ve sürüm kilidi).
