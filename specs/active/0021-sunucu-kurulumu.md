# Spec 0021 — Ev sunucusunda kalıcı kurulum ve otomatik dağıtım

- Status: In progress
- Mode: lite
- Plan: `specs/plans/0021-plan.md`
- Self-critique: done — G-1–G-8 önerilerin aynen kabulü; spec onayı: Galip Badem, 2026-12-17 ("onaylıyorum")
- Source: ürün sahibinin isteği (2026-12-17): "Bunların hepsini benim bir sunucum var orada host edelim
  — 192.168.1.111, Linux Ubuntu server." Yerel makinede bellek yetmediği için servisler sık sık
  kapanıyor. CLARIFY kararları (Galip Badem, 2026-12-17): C-1 kalıcı kurulum, ayrı spec; C-2 HTTPS adresi
  sunucuda çalışan ngrok'tan (genel sabit IP var, alan adı yok); C-3 kalıplar GitHub Actions'ta derlenir,
  GHCR'da durur; C-4 yereldeki veri taşınır; C-5 main'e her merge otomatik dağıtılır, sunucu yeni sürümü
  kendisi çeker (dışarıdan sunucuya bağlantı açılmaz).
- Depends on: yok (altyapı). 0018–0020 ship edilmeden önce sunucuda denenebilmeleri için dal derlemesinin
  elle kurulması gerekir (R-6).
- Design: none — kullanıcı arayüzü yok

## Intent
Ürün sahibi, paneli (web, API, ai-engine, veritabanı) kendi ev sunucusunda kesintisiz çalıştırmak
istiyor; yerel bilgisayarın belleği yetmediği için servisler sık kapanıyor ve gerçek Meta/Anthropic
denemeleri yarıda kalıyor. Başarı: panel sunucuda gün boyu açık kalır, Instagram bağlama ve marka keşfi
sunucudaki adresten çalışır, main'e giren her değişiklik birkaç dakika içinde kendiliğinden sunucuya
gelir ve bozuk bir sürüm çalışanı devirmez. Bilerek yapılmayanlar: kendi alan adı ve sertifikası
(alan adı alınınca ayrı iş), çok sunuculu ya da yüksek erişilebilirlikli kurulum, video editörünün
Redis/R2 bağımlılıkları (spec 0017 kapsamı), izleme/uyarı panosu.

## Requirements

### Çalışma
- R-1 — Web, API, ai-engine ve PostgreSQL sunucuda (192.168.1.111, Ubuntu 26.04, Docker) kapsayıcılarda
  çalışır; sunucu yeniden başlayınca kendiliğinden ayağa kalkarlar. Aynı sunucudaki başka uygulamaların
  (ytsystem, vidpulse) portlarıyla (22, 5432, 8000, 8001, 8081) çakışmaz; veritabanı, API ve ai-engine
  dışarıya port açmaz.
- R-2 — Panel herkese açık bir HTTPS adresinden açılır: mevcut sabit ngrok adresi
  (`t-shirt-guacamole-suspense.ngrok-free.dev`) sunucudaki bir kapsayıcıdan yayınlanır; Meta ve Google
  yönlendirme adresleri değişmez (C-2). Ev ağından `http://192.168.1.111:<port>` ile de açılabilir; bu
  adres yalnızca tanı içindir, oturum ngrok adresinden açılır (plan A-1).
- R-3 — Sunucunun boş belleği sınırlıdır (~1.5 GB): her kapsayıcının bellek üst sınırı vardır ve yığının
  tamamı boşta en fazla ~800 MB kullanır; kalıplar sunucuda derlenmez (C-3).

### Sırlar
- R-4 — Gizli değerler (Anthropic, Meta, Google, şifreleme anahtarları, veritabanı şifresi, ngrok ve GHCR
  token'ları) yalnızca sunucudaki, yalnızca sahibinin okuyabildiği bir ortam dosyasında durur; depoya,
  kalıplara, CI kayıtlarına ve loglara girmez. Dosyayı ürün sahibi yazar; kurulum eksik değeri adıyla
  söyler, değerini yazmaz. Sunucunun GHCR erişimi yalnızca kalıp okuma yetkili, süreli bir token'la olur
  (G-8).

### Dağıtım
- R-5 — main'e her merge'de CI yeşilse kalıplar derlenir ve sürüm etiketiyle (commit) GHCR'a konur (C-3).
  Sunucu birkaç dakikada bir yeni sürümü kendisi denetler; bulursa indirir, veritabanını günceller,
  servisleri yeniler (C-5). Dışarıdan sunucuya bağlantı (SSH, webhook) açılmaz. Çalışan sürüm (commit)
  sağlık adresinde görünür (G-1).
- R-6 — Ürün sahibi bir dalın derlemesini elle de kurabilir (0018–0020'nin insan kontrolleri için).
  Elle kurulan sürüm sabitlenir: sabitleme kaldırılana kadar otomatik dağıtım bekler ve bunu dağıtım
  kaydına yazar (G-2, G-4).
- R-7 — Yeni sürüm sağlık denetiminden geçmezse ya da veritabanı güncellemesi başarısız olursa önceki
  sürüm çalışmaya devam eder; başarısızlık sunucudaki dağıtım kaydına yazılır. Her veritabanı
  güncellemesinden önce yedek alınır; şema geri alınmaz (göçler geriye uyumlu yazılır), gerekirse yedekten
  elle dönüş belgelenir (G-3).

### Veri
- R-8 — Yereldeki veri (bdm_media_0018: hesaplar, şirketler, markalar, Instagram bağlantısı, analiz ve
  öneriler) bir kez sunucuya taşınır (C-4); şifreleme anahtarları aynı olduğundan bağlantılar yeniden
  kurulmadan açılır. Taşıma, kurulan sürümün şeması verinin şemasıyla aynıyken yapılır (G-4).
- R-9 — Veritabanı her gün yedeklenir; son 7 günün yedeği sunucuda durur; yedekten geri dönüş belgelenir
  ve bir kez denenir. V1'de yedekler aynı diskte durur; sunucu dışına kopya ayrı iş (G-5).

## User experience
none — kullanıcı arayüzü yok. Kullanıcı için tek değişiklik: panel ngrok adresinden her zaman açıktır.
Ürün sahibinin adımları (kurulum belgesinde, sırayla): sunucuda ortam dosyasını yazmak, GHCR'a salt-okur
erişim vermek, ilk kurulumu tek komutla başlatmak, veriyi taşımak, Meta ve Google'da değişiklik olmadığını
doğrulamak.

## Constraints & out of scope
- Alan adı, Caddy/Let's Encrypt, Cloudflare Tunnel: kapsam dışı (alan adı alınınca ayrı spec).
- ngrok ücretsiz planında aynı adres aynı anda tek yerden yayınlanır: sunucudaki çalışırken yerel ngrok
  kapalı olmalıdır (G-6).
- Redis, R2, video editörü render işleri: spec 0017 kapsamı.
- İzleme/uyarı: yalnızca kapsayıcı sağlık denetimi ve dağıtım kaydı.
- Sunucuda `sudo` şifre ister: kurulum `sudo` gerektirmeyen yollarla yapılır (Docker grubu, kullanıcı
  zamanlayıcısı); gerektiren tek adım varsa belgede ürün sahibine bırakılır (G-7).

## Acceptance criteria
- [ ] AC-1 — Sunucuda dört servis ve ngrok kapsayıcısı çalışır; panel ngrok adresinden ve ev ağından
  açılır; sunucu yeniden başlatılınca hepsi kendiliğinden döner; diğer uygulamaların portları değişmez.
- [ ] AC-2 — Yalnızca web (ev ağı portu) dışarıya açıktır; veritabanı, API ve ai-engine sunucu dışından
  erişilemez.
- [ ] AC-3 — Kapsayıcıların bellek üst sınırları vardır; boşta yığının toplamı ~800 MB'ı aşmaz.
- [ ] AC-4 — Depoda, kalıplarda, CI kayıtlarında ve dağıtım loglarında hiçbir gizli değer yoktur; eksik
  bir değer adıyla bildirilir.
- [ ] AC-5 — main'e bir merge sonrası, CI yeşilse sunucu en geç ~10 dakikada yeni sürümü çalıştırır;
  CI kırmızıysa sürüm kurulmaz.
- [ ] AC-6 — Bir dal derlemesi elle kurulabilir ve sabitlenir; sabitken main'deki yeni sürüm kurulmaz,
  dağıtım kaydı bekleme nedenini yazar; sabitleme kalkınca main'in son sürümü kurulur.
- [ ] AC-7 — Sağlık denetiminden geçmeyen ya da veritabanı güncellemesi başarısız olan sürüm kurulmaz;
  önceki sürüm çalışmaya devam eder ve neden dağıtım kaydında yazar.
- [ ] AC-8 — Taşınan veriyle sunucuda giriş yapılır; Instagram bağlantısı ve analiz yeniden bağlanmadan
  görünür; sunucudan bir marka keşfi ve bir creator analizi gerçek servislerle çalışır.
- [ ] AC-9 — Günlük yedek alınır, 7 günden eskisi silinir; belgelenen geri dönüş bir kez denenmiştir.

## Definition of Done
- [ ] Every acceptance criterion mapped to proof (test or reproducible observation)
- [ ] `scripts/check` green
- [ ] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [ ] Docs / ADRs updated if behavior or architecture changed
- [ ] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | |
| Fix rounds | |
| Review findings: real / noise / deferred | |
| Regressions introduced | |
| Bugs escaped to production | |
