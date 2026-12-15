# Spec 0018 — Creator x Marka: Instagram bağlantısı ve creator analizi

- Status: In progress
- Mode: lite
- Plan: `specs/plans/0018-plan.md`
- Self-critique: done — G-1–G-8, önerilerin aynen kabulü (Galip Badem, 2026-12-15, "onaylıyorum")
- Source: ürün sahibinin isteği (2026-12-15): "AI creator'ın Instagram hesabını analiz etsin, markalarla
  hangi konularda nasıl iş birliği yapılacağını hazırlasın, e-posta taslaklarını buna göre yazsın; hepsi
  Creator x Marka altında bir sayfada". Ön kararlar (2026-12-15): veri kaynağı doğrudan resmi Instagram
  API'si (elle girilen profil önerisi reddedildi); marka bilgisi markaya eklenen alanlardan; öneri istekle
  üretilir ve kaydedilir. CLARIFY kararları C-0–C-7: Galip Badem, 2026-12-15 (önerilerin aynen kabulü —
  "devam et"); C-4 veri aktarımı kararı insanın, hukuki görüş alınmadı. Yol haritası sırası değişir: bu
  iş ADR 0002'deki "AI içerik stüdyosu"nun önüne geçer (PLAN'da ADR ile kayda geçer).
- Design: https://claude.ai/artifact/WATA7rfPwNpUjstDsxwPSV — sürüm `1797336528-5619`, 2026-12-15, 0015–0017
  görsel diliyle; "Spec 0018 — Creator x Marka" bölümü (C-7, G-1)
- Revision 1 (2026-12-15, Galip Badem, "onaylıyorum"; plan R-1, BUILD adım 3): Meta'nın medya referansı
  gönderi açıklamasını (`caption`) ve Reels ayrımını (`media_product_type`) "yalnızca Facebook Login"
  olarak işaretliyor; Instagram Login'de gelip gelmedikleri belgeden doğrulanamadı. Instagram Login'de
  kalınır (seçenek A): alanlar istenir, Instagram vermezse analiz onlarsız üretilir (R-7a). Açıklamalar
  gerçekte gelmezse Facebook Login'e geçiş ayrı bir spec revizyonudur. Tasarım sürümü `1797336528-5619`
  (`CxmAnalysisStates`e "açıklamalar okunamadı" notu).

## Intent
thedidivibe ekibi markalara yazarken creator hesabının gücünü (nişi, kitlesi, en iyi çalışan formatları)
her seferinde aklından anlatıyor; AI'ın elinde yalnızca markanın adı var. Bu iş, thedidivibe'nin Instagram
hesabını panele bağlar ve AI'ın hesabı gerçek veriyle analiz etmesini sağlar: konular, ton, güçlü
formatlar, kitle ve en iyi gönderiler, yeni "Creator x Marka" sayfasında. Başarı: ekip tek tıkla güncel,
sayılarla desteklenmiş bir creator analizi görür; Instagram erişim bilgisi yalnızca o şirketin işine
yarar ve ham gönderiler panelde birikmez. Bu, iki parçalı işin ilkidir (C-0): markaya özel iş birliği
önerisi ve buna dayanan taslaklar 0019'dur. Bilerek yapılmayanlar: markanın Instagram hesabını okumak,
gönderi yayınlamak, DM, görsel/video analizi, yerel işletme hesapları.

## Requirements

### Instagram bağlantısı
- R-1 — Creator türündeki her şirketin en fazla bir Instagram bağlantısı vardır; şirkete aittir, bağlayan
  üye yalnızca kayıttır (Gmail kalıbı, 0014). Yerel işletme türündeki şirkette bu sayfa ve bağlantı yoktur
  (C-7).
- R-2 — Yalnızca Yönetici bağlar ve bağlantıyı kaldırır (onayla). Bağlantı resmi Instagram girişiyle
  yapılır; Facebook sayfası gerekmez (C-1). İstenen izinler yalnızca profil ve gönderileri okumak ve hesap
  istatistiklerini okumaktır; yayın, yorum ve mesaj izni istenmez.
- R-3 — Yalnızca profesyonel (Creator ya da Business) Instagram hesabı bağlanır; kişisel hesap ya da
  izinlerden birinin verilmediği bağlantı sabit sebep koduyla reddedilir ve hiçbir şey saklanmaz.
- R-4 — Bağlantının üç durumu vardır: bağlı (kullanıcı adı, bağlayan, zaman) · bağlantı koptu (erişim
  süresi doldu, izin geri alındı ya da Instagram reddetti; "yeniden bağlayın") · bağlı değil. Erişim bilgisi
  kullanıldıkça kendiliğinden yenilenir; 60 gün yenilenemezse bağlantı koptu olur. Sona ermeye 10 günden
  az kalınca bağlantı kartında "erişim <tarih> tarihinde sona eriyor; analizi yenileyerek ya da yeniden
  bağlayarak uzatın" uyarısı görünür; arka planda yenileme yapılmaz (G-3).
- R-5 — Bağlantı kaldırılınca erişim bilgisi ve o şirketin creator analizi birlikte silinir (C-4).
  Instagram'dan uygulamanın erişimi kaldırıldığında bağlantı ilk kullanımda "koptu" olur. Yeniden bağlamada
  farklı bir Instagram hesabı seçilirse eski analiz silinir, aynı hesapsa kalır. Analiz sürerken bağlantı
  kaldırılırsa sonuç atılır, hak düşmez (G-8). Meta'nın istediği "veri silme talimatları" sayfası bu
  kuralı anlatır; Meta'nın silme geri çağırması (callback) panel yayına çıkınca yapılır (G-2).

### Creator analizi
- R-6 — Editör ve Yönetici "Analizi başlat" (sonra "Analizi yenile") der; analiz yalnızca insan isteğiyle
  üretilir, kendiliğinden yenilenmez. Şirket başına günde en fazla 3 analiz (Türkiye saati); başarısız
  analiz hak düşürmez; bir şirkette aynı anda tek analiz çalışır (C-5, C-6). Analiz en fazla 90 saniye
  sürer; aşarsa zaman aşımı hatasıdır (G-4).
- R-7 — Analiz için Instagram'dan o anda okunan: profil (kullanıcı adı, ad, biyografi, takipçi / takip /
  gönderi sayıları), en son 50 gönderi (açıklama, tür — görsel, video/reels, karusel —, tarih, beğeni ve
  yorum sayısı, gönderi bağlantısı) ve son 30 günün hesap istatistikleri (erişim, etkileşim). Takipçi 100
  ve üzerindeyse kitle dağılımı (yaş, cinsiyet, ülke, şehir — yalnızca toplu yüzdeler) da okunur; değilse
  analiz kitle bölümü olmadan üretilir ve ekran bunu söyler. Takipçi kullanıcı adları, yorum metinleri,
  mesajlar ve medya dosyaları hiçbir zaman okunmaz (C-3).
- R-7a — Instagram bir alanı vermezse (Revision 1) analiz o alan olmadan üretilir ve hata sayılmaz:
  hiçbir gönderide açıklama gelmezse AI biyografi, türler, tarihler ve sayılarla yazar ve analiz kartında
  "Gönderi açıklamaları Instagram'dan okunamadı; analiz biyografi, türler ve sayılarla sınırlı." notu
  görünür; Reels ayrımı gelmezse reels "Video" türünde sayılır; kitle dağılımı gelmezse R-7'deki "kitle
  verisi yok" notu görünür.
- R-8 — AI'a giden: biyografi, gönderi açıklamaları, gönderi türü ve tarihleri, sayılar ve kitle
  yüzdeleri. Gitmeyen: erişim bilgisi, gönderi bağlantıları ve kimlikleri, medya dosyaları, başka
  hiçbir kişinin adı ya da kullanıcı adı (açıklamalarda geçen `@` adları maskelenir), şirketin ya da
  markaların verisi (C-4). Her açıklamanın yalnızca ilk 500 karakteri gider; sayılar kırpılmaz (G-7).
- R-9 — Analizin içeriği (Türkçe): niş ve ana konular · ton ve dil · güçlü formatlar (tür başına gönderi
  sayısı ve ortalama etkileşim, sayılar panel tarafından hesaplanır, AI tarafından değil) · kitle özeti ·
  en iyi 5 gönderi (beğeni + yorum toplamına göre, eşitlikte yeni olan önde; sıralamayı panel yapar, AI
  yalnızca neden öne çıktığını yazar; Instagram'daki bağlantısıyla) · iş birliğine uygun marka
  kategorileri. 1–4 gönderili hesapta analiz "az gönderi, analiz sınırlı" notuyla üretilir (G-5, G-6). Analiz kim tarafından ve ne zaman üretildiğini ve hangi döneme ait olduğunu gösterir.
- R-10 — Saklanan: yalnızca en son analiz (önceki yenisiyle değişir): AI'ın analiz metni, panelin
  hesapladığı özet sayılar, en iyi 5 gönderinin bağlantısı, üreten üye ve zaman. Ham açıklamalar,
  istatistikler ve profil verisi analiz bittikten sonra atılır; loglanmaz, hata mesajına girmez (C-4).
- R-11 — Hatalar sabit sebep kodu ve Türkçe mesajla: Instagram bağlı değil / koptu · Instagram geçici
  olarak yanıt vermiyor ya da istek sınırı doldu · hesapta hiç gönderi yok · 90 saniye zaman aşımı · AI zaman aşımı / reddi (0013
  kodları) · günlük hak doldu · başka bir analiz sürüyor. Hiçbirinde eski analiz bozulmaz ve hak düşmez.
- R-12 — Analizi şirketteki her rol (İzleyici dahil) görür; analiz şirket içinde kalır, dışarı gitmez, onay
  gerektirmez (C-5). Başka şirketin bağlantısı ya da analizi hiçbir yoldan görünmez ve kullanılmaz;
  görülemeyen şirket "şirket yok" gibi yanıtlanır (0010).

## User experience
- **Flow:** creator şirketi → "Creator x Marka" sekmesi → (Yönetici) "Instagram'ı bağla" → Instagram
  giriş ve izin ekranı → panele dönüş, "bağlı: @kullanıcı" → "Analizi başlat" → hazırlanıyor → analiz kartı.
  Sonraki ziyaretlerde kart, tarih ve "Analizi yenile" ile açılır. Kartın altı 0019'da marka listesi ve
  önerilerle dolar.
- **States:**
  - bağlantı: bağlı değil (Yönetici: "Instagram'ı bağla"; diğerleri: "Yönetici bağlayabilir") ·
    dönüş hatası (kişisel hesap, izin eksik, vazgeçildi) · bağlı · koptu ("yeniden bağlayın") · kaldırma
    onayı · erişim yakında sona eriyor uyarısı (10 günden az)
  - analiz: henüz yok (Editör/Yönetici: "Analizi başlat"; İzleyici: açıklama) · hazırlanıyor (duyurulur)
    · hazır (tarih, üreten, dönem) · kitle verisi yok notu (100 takipçi altı ya da Instagram vermedi) · az gönderi notu (1–4) ·
    açıklamalar okunamadı notu (R-7a) · günlük hak doldu (kalan
    hak görünür) · başka analiz sürüyor · hata (eski analiz yerinde kalır)
  - telefon genişliği: tek sütun
- **Design reference:** https://claude.ai/artifact/WATA7rfPwNpUjstDsxwPSV — sürüm `1797336528-5619`,
  2026-12-15; artboard'lar: `CxmConnect`, `CxmConnected`, `CxmAnalysis`, `CxmAnalysisStates`,
  `CxmDisconnect`, `CxmPhone`. Ekran metinleri tasarımdaki gibidir; analizdeki sayılar ve metinler örnek
  veridir. Bu sürümden sonraki tasarım değişikliği bir spec değişikliğidir (R-08).
- **Accessibility:** akış yalnızca klavyeyle tamamlanır; "hazırlanıyor" ve sonuç duyurulur; kaldırma
  onayı diyalog kuralları; sayılar yalnızca renkle anlatılmaz; metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: external-accounts` — Instagram erişim bilgisi ve hesap verisinin okunması.
  VERIFY yetki, izolasyon, "erişim bilgisi sızmaz", "ham veri saklanmaz/loglanmaz" ve "AI'a giden alanlar"
  kriterlerinde kodu bilerek bozar; her fix turundan sonra review; tek geçişli review yok.
- Veri aktarımı (C-4): creator'ın kendi gönderi açıklamaları ve toplu sayıların yurt dışındaki model
  sağlayıcısına (Anthropic) gitmesi insanın kararıdır; hukuki görüş alınmadı. Meta Platform Koşulları
  (veriyi gerektiği kadar tutma, silme, hizmet sağlayıcı paylaşımı) PLAN'daki ADR'ye not edilir.
- Mimari kararlar, PLAN'da build'den önce: Instagram bağlantısı ADR'si (ADR 0005 kalıbına uyar mı;
  Instagram Login; 60 günlük erişim bilgisinin saklanması ve yenilenmesi; AI'a giden alanlar — ADR 0004
  Revisit trigger) ve yol haritası ADR'si (uçtan uca sosyal medya yönetimi; ADR 0002 sırasının yerini
  alır). ADR numaraları 0017 dalındaki 0007/0008'den sonra devam eder.
- Meta uygulaması geliştirme modunda, Standard Access ile kalır (yalnızca kendi hesabımız); Meta
  uygulama incelemesi ve işletme doğrulaması kapsam dışı.
- Testlerde gerçek Instagram ve gerçek AI çağrılmaz; sahteleriyle taklit edilir. VERIFY'da insan: gerçek
  thedidivibe hesabını bağlama, gerçek analiz, bağlantıyı kaldırma (Meta geliştirici uygulaması ve
  profesyonel hesap önkoşul; kurulum insanın).
- Split: 0018 (bağlantı + creator analizi) + 0019 (marka alanları + markaya özel iş birliği önerisi +
  öneriye dayalı e-posta/DM taslakları) — Galip Badem, 2026-12-15 (C-0).
- Out of scope:
  - Markanın Instagram hesabını okumak (Facebook girişi ve sayfa ister; C-2) — sonraki bir spec.
  - Markaya özel öneri, marka alanları ve taslaklarda kullanım (0019).
  - Gönderi yayınlama, yorum, DM, Facebook sayfası, Google İşletme (yol haritasındaki sonraki maddeler).
  - Görsel ya da video içeriğinin AI ile analizi; analizin geçmiş sürümleri; otomatik yenileme.
  - Yerel işletme türündeki şirketler için Instagram analizi.
  - Meta'nın veri silme geri çağırması (callback) ucu — panel yayına çıkınca (G-2; B-059).

## Acceptance criteria
- [ ] AC-1 — Yönetici creator şirketinde profesyonel bir Instagram hesabını bağlar; bağlantı kullanıcı
  adı, bağlayan ve zamanla "bağlı" görünür; istenen izinler yalnızca profil/gönderi okuma ve istatistik
  okumadır. Kişisel hesap, eksik izin ya da vazgeçilen giriş sabit sebep koduyla reddedilir ve hiçbir şey
  saklanmaz.
- [ ] AC-2 — Editör ve İzleyici bağlayamaz ve kaldıramaz (kontrol yok, istek reddedilir); yerel işletme
  şirketinde sayfa ve bağlantı yoktur. Yönetici bağlantıyı onayla kaldırır; erişim bilgisi ve analiz
  birlikte silinir.
- [ ] AC-3 — Erişim bilgisi yalnızca şifreli saklanır ve şirkete bağlıdır; yanıtlarda, loglarda, hata
  mesajlarında ve web paketinde bulunmaz; bir şirketin bağlantısı başka şirketin hiçbir işinde kullanılmaz.
  Yenilenemeyen ya da Instagram'ın reddettiği bağlantı "koptu" olur ve "yeniden bağlayın" görünür; sona
  ermeye 10 günden az kalınca uyarı görünür (G-3). Farklı hesapla yeniden bağlamada eski analiz silinir,
  aynı hesapta kalır; analiz sürerken kaldırılan bağlantıda sonuç saklanmaz (G-8).
- [ ] AC-4 — Editör ve Yönetici analiz başlatır; analiz R-9'daki bölümleri, tür başına panelin hesapladığı
  sayıları, en iyi 5 gönderinin bağlantısını (beğeni + yorum sırasıyla, G-5), üreteni, zamanı ve dönemi
  gösterir. Yenilenen analiz öncekinin yerini alır. 1–4 gönderide "az gönderi" notu görünür, 0 gönderide
  hata (G-6).
- [ ] AC-5 — Instagram'dan yalnızca R-7'deki alanlar okunur (en son 50 gönderi, 30 günlük istatistik);
  100 takipçi altında kitle bölümü olmadan analiz üretilir ve not görünür; yorum metinleri, takipçi
  adları, mesajlar ve medya dosyaları istenmez. Instagram açıklamaları, Reels ayrımını ya da kitle
  dağılımını vermezse analiz yine üretilir: açıklama yoksa "açıklamalar okunamadı" notu görünür ve AI'a
  açıklama gitmez, Reels ayrımı yoksa reels "Video" sayılır, kitle yoksa kitle notu görünür (R-7a).
- [ ] AC-6 — AI'a giden istek yalnızca R-8'deki alanları taşır; erişim bilgisi, gönderi bağlantıları ve
  kimlikleri, medya, açıklamalardaki `@` adları (maskelenmiş) ve şirket/marka verisi taşımaz; her
  açıklama en fazla 500 karakterdir (G-7).
- [ ] AC-7 — Ham profil, açıklama ve istatistik verisi veritabanına yazılmaz, loglanmaz, hata mesajına
  girmez; yalnızca R-10'daki alanlar saklanır.
- [ ] AC-8 — Şirket başına günde 3 analiz (Türkiye saati); 4. istek reddedilir ve kalan hak görünür;
  başarısız analiz hak düşürmez; aynı anda iki analiz başlatılamaz; 90 saniyeyi aşan analiz zaman aşımıdır
  (G-4). Hata durumları (R-11) sabit sebep ve
  Türkçe mesajla görünür; hiçbirinde eski analiz bozulmaz.
- [ ] AC-9 — İzleyici analizi görür, başlatamaz (kontrol yok, istek reddedilir); başka şirketin bağlantısı
  ve analizi hiçbir istekte görünmez; görülemeyen şirket "şirket yok" gibi yanıtlanır.
- [ ] AC-10 — Ekranlar bağlantı ve analiz durumlarını tasarımdaki gibi gösterir; akış klavyeyle
  tamamlanır; "hazırlanıyor" ve sonuç duyurulur; otomatik erişilebilirlik denetimi ihlal göstermez;
  telefonda tek sütun. VERIFY'da insan gerçek hesabı bağlar, gerçek analiz üretir ve bağlantıyı kaldırır.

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
