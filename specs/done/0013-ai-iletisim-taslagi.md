# Spec 0013 — AI ile iletişim taslağı (e-posta ve DM)

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0013-plan.md`
- Self-critique: done
- Source: ADR 0002 yol haritası (iş birliği hattı: AI ile markaya özel e-posta ve DM taslağı, onay,
  DM'i kopyalayıp elle gönderme); 0011 ANALYZE kararı (0013 = AI taslağı, önce ADR 0004); ADR 0004
  (AI model katmanı). CLARIFY kararları 1–7 ve ADR 0004 maddeleri 1–7: Galip Badem, 2026-12-09
  ("hepsi önerildiği gibi").
- Design: https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm `1796768762-02bf`, 2026-12-09,
  0010–0012 görsel diliyle; "Spec 0013" bölümü (self-critique G-1)

## Intent
thedidivibe ekibi iş birliği yapmak istediği markalara yazacağı e-posta ve DM'leri bugün her seferinde
sıfırdan yazıyor. Bu iş, marka hattındaki (0012) her markanın sayfasına markaya özel bir e-posta ya da
Instagram DM taslağını AI ile hazırlama, ekibin düzenlemesi, yetkili bir üyenin onaylaması ve onaylı
metni kopyalayıp elle göndermeyi ekler. Başarı: bir marka için gönderilebilir bir taslak bir dakikadan
kısa sürede hazır olur; onaylanmamış hiçbir metin kopyalanmaya hazır görünmez; markanın e-postası,
notu ve kişi adları AI modeline hiç gitmez. Bilerek yapılmayanlar: sistemden e-posta gönderimi ve
gelen cevaplar (Gmail, 0014), Instagram'a otomatik DM (ADR 0002 BR-6), toplu taslak, şablon kütüphanesi.

## Requirements
- R-1 — Taslaklar yalnızca creator türü şirketlerin markalarında vardır ve markanın sayfasında görünür.
  Yerel işletme türü şirkette ve markası görülemeyen her durumda taslak istekleri "marka yok" gibi
  yanıtlanır (0012 R-1, R-11).
- R-2 — Editör ve Yönetici bir marka için taslak üretir: kanal (E-posta · Instagram DM), dil (Türkçe —
  varsayılan · İngilizce) ve isteğe bağlı bir ek talimat seçer. E-posta taslağı konu ve gövdeden, DM
  taslağı tek bir metinden oluşur. Taslak markaya özeldir ve thedidivibe'yi şirketin adı ve
  açıklamasıyla tanıtır (C-3). Markaya dair yalnızca verilen bilgileri kullanır, uydurmaz (G-5);
  e-posta şirket adıyla imzalanır ("<şirket adı> ekibi"), kişi adı içermez (G-6). Şirket açıklaması
  boşsa üretim yapılır ama form "Şirket açıklaması boş; taslak genel kalır" uyarısını gösterir ve
  Yönetici'ye Ayarlar bağlantısı verir (G-4).
- R-3 — AI'ya yalnızca şu bilgiler gider: markanın adı, kategorisi, Instagram kullanıcı adı ve web
  sitesi; şirketin adı ve açıklaması; kanal, dil ve ek talimat. Markanın e-postası ve notu, üyelerin
  e-postaları, kişi adları, başka markalar ve başka şirketlerin verisi hiçbir zaman gitmez (ADR 0004
  madde 5). Ek talimat alanı, yazılanın AI'ya gittiğini ve kişisel veri yazılmaması gerektiğini söyler.
- R-4 — Bir taslağın durumu Taslak ya da Onaylandı'dır. Taslak durumundaki metni Editör ve Yönetici
  düzenler; aynı taslağı iki üye düzenlerse son kaydeden kazanır (G-8). Onaylanan metin bir daha
  değişmez (C-4); onaylı taslaktan "Taslak olarak çoğalt" aynı metinle yeni bir Taslak açar — AI
  çağrılmaz, günlük hakkı düşürmez (G-3). AI'nın ürettiği metin her yerde düz metin olarak gösterilir:
  HTML işlenmez, bağlantılar tıklanabilir yapılmaz (G-10).
- R-5 — Yalnızca Yönetici (sahip dahil) onaylar (BR-5, C-5). Onay, kimin ne zaman onayladığıyla
  kaydedilir. Üye taslağı açtıktan sonra başka bir üye metni değiştirdiyse onay yapılmaz; üye güncel
  metni görür ve yeniden karar verir (onaylanan metin her zaman onaylayanın gördüğü metindir).
- R-6 — "Kopyala" yalnızca onaylı taslakta vardır. E-postada konu ve gövde ayrı ayrı kopyalanır.
  Kopyalama markanın aşamasını kendiliğinden değiştirmez; marka Aday aşamasındaysa kopyalamadan sonra
  "Aşamayı İletişime geçildi yap" önerisi çıkar ve tek tıkla 0012'nin aşama değişikliğini yapar
  (geçmişe yazılır, 0012 R-4); bu arada aşamayı başka bir üye değiştirdiyse 0012 R-9 geçerlidir:
  aşama değişmez, güncel aşama gösterilir (C-6, G-9). Pano kullanılamazsa (tarayıcı izni yok) metin
  seçili hâle getirilir ve "Kopyalanamadı; metni seçip kopyalayın" duyurulur (G-7).
- R-7 — Bir markanın taslakları en yenisi üstte listelenir; her taslakta kanal, dil, durum, üreten
  üye ve zaman, onaylandıysa onaylayan ve zaman görünür. Editör ve Yönetici onaylanmamış bir taslağı
  silebilir; onaylı taslak yalnızca marka silinince gider. Marka silinince taslakları da kalıcı
  olarak silinir (0012 R-7).
- R-8 — Şirket başına günde en fazla 30 taslak üretilir (gün Türkiye saatine göre); başarısız üretim
  sayılmaz. Sınır dolunca üretim sabit bir sebeple reddedilir ve ekran kalan hakkı gösterir; başka bir
  şirketin hakkı etkilenmez (ADR 0004 madde 4).
- R-9 — AI taslak üretemezse (zaman aşımı, servis hatası, isteğin reddedilmesi, beklenen biçime
  uymayan cevap) taslak kaydedilmez, hak düşmez ve sabit bir sebep koduyla Türkçe bir mesaj döner;
  yanıtta model, anahtar ya da iç ayrıntı bulunmaz.
- R-10 — Kişisel veri ve gizlilik: taslak metinleri ve ek talimat yalnızca o şirkette rolü olan
  üyelere görünür; taslak metni, ek talimat ve AI'nın cevabı loglara ve hata yanıtlarına yazılmaz;
  her üretimin yalnızca token kullanımı ve sonucu (başarılı/başarısız ve sebep) loglanır. AI anahtarı
  hiçbir yanıtta, logda ya da web paketinde bulunmaz.
- R-11 — İzleyici taslakları ve onay bilgilerini görür; üretme, düzenleme, onaylama, silme ve
  kopyalama kontrolleri ekranda hiç yoktur ve bu istekleri reddedilir. Her ret sabit bir sebep kodu ve
  Türkçe mesajla döner; `null` gönderilen alan geçersiz sayılır (0009 R-9 kuralı).

## User experience
- **Flow (Editör / Yönetici):**
  1. Markalar → marka sayfası → "İletişim taslakları" → taslak listesi → "Taslak oluştur".
  2. Kanal (E-posta / Instagram DM), dil (Türkçe / İngilizce), isteğe bağlı ek talimat → "Taslağı
     oluştur" → üretiliyor → taslak (Taslak durumunda) açılır.
  3. Metni düzenle → "Kaydet".
  4. Yönetici: "Onayla" → onaylı taslak: "Konuyu kopyala", "Metni kopyala" (DM'de tek "Metni kopyala")
     → marka Aday ise "Aşamayı İletişime geçildi yap" önerisi.
- **Flow (İzleyici):** marka sayfası → taslak listesi → taslak; yalnızca okur.
- **States:**
  - taslak listesi: boş (Editör/Yönetici: "İlk taslağı oluştur"; İzleyici: düğmesiz açıklama) · dolu ·
    yükleniyor · sunucuya ulaşılamıyor ("Tekrar dene")
  - oluşturma formu: boş · şirket açıklaması boş uyarısı · alan hatası · üretiliyor (ikinci gönderim
    yok) · üretilemedi ("Tekrar dene", hak düşmedi) · günlük sınır doldu (kalan hak 0, sıfırlanma zamanı)
  - taslak: Taslak (düzenlenebilir) · kaydediliyor · Onaylandı (salt okunur, kopyalama, "Taslak olarak
    çoğalt") · onay çakışması (güncel metin) · kopyalandı bildirimi · kopyalanamadı · aşama önerisi ·
    silme onayı · taslak bulunamadı
  - telefon genişliği: tek sütun
- **Design reference:** https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm `1796768762-02bf`,
  2026-12-09; "Spec 0013" bölümündeki artboard'lar: `OutreachList`, `OutreachEmpty`, `OutreachLoading`,
  `OutreachOffline`, `OutreachViewerEmpty`, `DraftFormEmpty`, `DraftFormNoDesc`, `DraftFormErrors`,
  `DraftFormGenerating`, `DraftFormFailed`, `DraftFormLimit`, `DraftEdit`, `DraftSaving`,
  `DraftConflict`, `DraftConfirmDelete`, `DraftGone`, `DraftApproved`, `DraftCopied`,
  `DraftCopyFailed`, `DraftViewer`, `OutreachPhone`, `DraftPhone`. Taslaklar markanın sayfasından
  açılan "İletişim taslakları" görünümündedir (solda liste, sağda seçili taslak ya da form; telefonda
  alt alta). Ekran metinleri tasarımdaki gibidir. Bu sürümden sonraki tasarım değişikliği bir spec
  değişikliğidir (R-08).
- **Accessibility:** akışlar yalnızca klavyeyle tamamlanır; her alanın görünür etiketi vardır; alan
  hataları alanla ilişkilidir ve özet duyurulur; "üretiliyor", "kopyalandı" ve "üretilemedi" durumları
  ekran okuyucuya duyurulur; durum rozetleri metin taşır; metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: contact-data` — markanın iletişim bilgisi ve notu (modele gitmediğinin kanıtı),
  taslak metinleri. VERIFY yetki, izolasyon ve "modele giden veri" kriterlerinde kodu bilerek bozar;
  her fix turundan sonra review; tek geçişli review yok.
- AI katmanı ADR 0004'e uyar (model, anahtar, sınır, veri, reddetme).
- Alan sınırları (baştaki/sondaki boşluk sayılmaz): ek talimat 0–500 · e-posta konusu 1–150 · e-posta
  gövdesi 1–5000 · DM metni 1–1000. AI'nın ürettiği metin de bu sınırlara uymak zorundadır.
- Performans: bir taslağın üretimi 30 saniyeyi geçerse zaman aşımı sayılır (R-9); liste ilk açılışta
  1 saniyeden kısa sürede görünür.
- Saatler Türkiye saatiyle (Europe/Istanbul) gösterilir; günlük sınır da bu saate göre sıfırlanır.
- Testlerde gerçek AI çağrılmaz; AI sahte bir istemciyle taklit edilir. Taslağın gerçek kalitesi
  VERIFY'da gerçek modelle üretilen örneklerle insan tarafından değerlendirilir.
- Out of scope:
  - Sistemden e-posta gönderimi, gelen cevapların hatta düşmesi, cevap taslağı (0014).
  - Instagram'a otomatik DM ya da DM otomasyonu (BR-6, ayrı ADR ister).
  - Toplu (birden çok markaya) taslak; şablon kütüphanesi; taslak sürüm geçmişi (yalnızca son metin).
  - Taslağın AI ile yeniden yazdırılması ("daha kısa yap" vb.); bunun yerine yeni taslak üretilir.
  - Türkçe ve İngilizce dışında dil; arayüz dili değişmez.
  - Ayrı bir "şirket profili" ekranı (şirket açıklaması 0010'da var).
  - Maliyet raporu ekranı (yalnızca log).
- Split: proposed 0013a (üret, düzenle, sil, günlük sınır) · 0013b (onay, kopyala, aşama önerisi); kept
  as one — Galip Badem, 2026-12-09: onay ve kopyalama olmadan taslak kullanılamıyor, 0013a tek başına
  değer üretmez (G-2).
- Self-critique G-1–G-10 (2026-12-09): hepsi önerildiği gibi işlendi, Galip Badem ("hepsi önerildiği
  gibi"), 2026-12-09.

## Acceptance criteria
- [x] AC-1 — Taslak bölümü yalnızca creator türü şirketin marka sayfasında görünür; yerel işletme türü
  şirketin, rolü olmayan şirketin ya da başka şirketin markası için her taslak isteği (okuma dahil)
  var olmayan markayla aynı yanıtı alır; istekte gönderilen şirket, rol ya da sahiplik bilgisi yok
  sayılır.
- [x] AC-2 — Editör ve Yönetici, e-posta ve DM için, Türkçe ve İngilizce, ek talimatlı ve talimatsız
  taslak üretir; e-posta taslağı konu ve gövde, DM taslağı tek metin olarak kaydedilir; taslak Taslak
  durumundadır ve üreten üye ile zaman kaydedilir; dil seçilmezse Türkçe olur.
- [x] AC-3 — AI'ya giden istek yalnızca R-3'teki alanları taşır: markanın e-postası ve notu, üyelerin
  e-postaları ve başka marka ya da şirket verisi isteğin hiçbir yerinde bulunmaz; marka bilgileri ve
  ek talimat sabit talimatlardan ayrı bir veri bölümündedir (sahte AI istemcisinin yakaladığı istekle
  kanıtlanır).
- [x] AC-4 — Alan sınırları: ek talimat 500 karakter kabul, 501 red; geçersiz kanal ya da dil ve `null`
  gönderilen her alan sabit bir sebep koduyla reddedilir; düzenlemede e-posta konusu 1/150 kabul, boş ve
  151 red, gövde 5000 kabul, 5001 red, DM metni 1000 kabul, 1001 red; AI sınırı aşan ya da beklenen
  biçime uymayan metin döndürürse taslak kaydedilmez (R-9); HTML ya da bağlantı içeren metin ekranda
  düz metin olarak görünür ve işlenmez (G-10); şirket açıklaması boşken üretim yapılır ve form uyarıyı
  gösterir (G-4).
- [x] AC-5 — Editör ve Yönetici Taslak durumundaki metni düzenler; iki üyenin düzenlemesinden son
  kaydedilen kalır; Onaylandı durumundaki taslağın düzenleme ve silme istekleri reddedilir ve metin
  değişmez; onaylı taslaktan "Taslak olarak çoğalt" aynı metinle yeni bir Taslak açar, AI'yı çağırmaz ve
  günlük hakkı düşürmez.
- [x] AC-6 — Yalnızca Yönetici (sahip dahil) onaylar; onay kimin ne zaman onayladığıyla kaydedilir;
  Editör ve İzleyici'nin onay isteği reddedilir; üye taslağı açtıktan sonra metin değiştiyse onay
  reddedilir, taslak onaylanmaz ve ekran güncel metni gösterir; aynı anda gönderilen düzenleme ve
  onaydan onaylanan metin her zaman onaylayanın gördüğü metindir.
- [x] AC-7 — Kopyalama kontrolleri yalnızca onaylı taslakta vardır; e-postada konu ve gövde ayrı
  kopyalanır, panoya giden metin onaylı metnin aynısıdır; kopyalama aşamayı değiştirmez; marka Aday
  ise öneri çıkar ve kabul edilirse aşama İletişime geçildi olur ve geçmişe yazılır; bu arada aşama
  başka bir üye tarafından değiştirildiyse aşama değişmez ve güncel aşama gösterilir; marka Aday değilse
  öneri çıkmaz; pano kullanılamazsa metin seçili olur ve "Kopyalanamadı" duyurulur.
- [x] AC-8 — Şirket başına günde 30 başarılı üretim kabul edilir, 31. sabit bir sebep koduyla reddedilir
  ve ekran kalan hakkı 0 ve sıfırlanma zamanını gösterir; başarısız üretim hakkı düşürmez; başka şirketin
  hakkı etkilenmez; Türkiye saatiyle gece yarısından sonra hak yenilenir; sınırın son hakkı için aynı
  anda gönderilen iki üretimden yalnızca biri kabul edilir.
- [x] AC-9 — AI zaman aşımı, servis hatası, isteğin reddedilmesi ve beklenen biçime uymayan cevap
  durumlarının her birinde taslak kaydedilmez, hak düşmez, sabit bir sebep kodu ve Türkçe mesaj döner ve
  yanıt model adını, anahtarı ya da iç hata metnini içermez.
- [x] AC-10 — Editör ve Yönetici onaylanmamış taslağı onay sorusundan sonra siler; silinen taslak
  geri gelmez; marka silinince bütün taslakları (onaylılar dahil) veritabanından kalkar; silinmiş taslak
  ya da marka için açık kalmış bir düzenleme ya da onay isteği "bulunamadı" yanıtı alır.
- [x] AC-11 — İzleyici taslak listesini ve taslağı görür; üretme, düzenleme, onaylama, silme ve
  kopyalama kontrolleri ekranda yoktur ve bu istekleri reddedilir.
- [x] AC-12 — Taslak metni, ek talimat ve AI'nın cevabı hiçbir log satırına ve hata yanıtına yazılmaz;
  her üretim için token kullanımı ve sonuç loglanır; AI anahtarı hiçbir yanıtta, logda ve web
  paketinde bulunmaz.
- [x] AC-13 — Ekranlar User experience'taki her durumu tasarım bağlantısındaki gibi gösterir (telefon
  genişliği dahil); gönderilirken düğmeler ikinci gönderime izin vermez; akışlar yalnızca klavyeyle
  tamamlanır; gerçek tarayıcıda otomatik erişilebilirlik denetimi (WCAG AA, kontrast dahil) ve ekran
  görüntüleriyle kanıtlanır; VERIFY'da gerçek modelle üretilmiş en az dört örnek taslak (E-posta/DM ×
  Türkçe/İngilizce) insan tarafından değerlendirilir: markaya özel mi, markaya dair uydurma bilgi var
  mı, şirket adıyla mı imzalanmış (G-5, G-6).

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 0 (plan amendment'ları A-1…A-5; spec metni değişmedi) |
| Fix rounds | 3 (review 1 → fix-1, review 2 → fix-2, verify 1 → fix-3) |
| Review findings: real / noise / deferred | 24 / 12 / 5 (review 1–4 + verify 1–2; B-040, B-041, B-042, B-043, B-044; ek: B-035 genişletildi, B-039 açıldı) |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 (henüz canlıda değil) |
| Builder · Claude subagent tokens (review + verify) | Claude Code (ADR 0003 kural 7 istisnası) · ~314k review (4 tur) + ~249k verify (2 tur) |
