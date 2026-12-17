# Spec 0019 — Creator x Marka: marka alanları, iş birliği önerisi ve öneriye dayalı taslaklar

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0019-plan.md`
- Self-critique: done — G-1–G-8 önerilerin aynen kabulü (Galip Badem, 2026-12-16, "devam"); spec ve tasarım onayı: Galip Badem, 2026-12-16 ("onaylıyorum")
- Source: ürün sahibinin isteği (2026-12-15, spec 0018 ile birlikte): "AI creator'ın Instagram hesabını
  analiz etsin, markalarla hangi konularda nasıl iş birliği yapılacağını hazırlasın, e-posta taslaklarını
  buna göre yazsın". 0018 C-0 ile ikinci parça. Ön kararlar (2026-12-15): marka bilgisi markaya eklenen
  alanlardan, öneri istekle üretilir ve kaydedilir. CLARIFY kararları C-1–C-8: Galip Badem, 2026-12-16
  (önerilerin aynen kabulü — "devam et").
- Depends on: spec 0018 (creator analizi). 0018 ship edilmeden bu işin PR'ı main'e açılmaz (C-8).
- Design: https://claude.ai/artifact/6oPYrDfQJ2a4P4CVeegiKh — sürüm `1797369856-e53c`, 2026-12-16, uygulamadaki
  koyu temayla (0015–0018 bileşenleri). 0018 tasarım dosyası bu hesaptan açılamadığı için yeni dosya
  (C-8 değişti: Galip Badem, 2026-12-16).

## Intent
Creator ekibi, bir marka için creator analizine dayanan, sayılarla desteklenmiş ve o markaya özel bir iş
birliği önerisini tek tıkla görmek istiyor; ardından e-posta ya da DM taslağını bu öneriye dayandırarak
ilk teması dakikalar içinde hazırlamak istiyor. Bunun için markaya ürün/hizmet, hedef kitle ve marka tonu
alanları eklenir. Başarı: ekip "neden biz, ne yapacağız" sorusunu veriyle cevaplayan bir öneri görür,
taslak bu öneriden beslenir ve dışarı giden her metin yine Yöneticinin onayından geçer (BR-5). Bilerek
yapılmayanlar: markanın Instagram hesabını okumak, fiyat ya da bütçe önerisi, otomatik gönderim, öneri
geçmişi.

## Requirements

### Marka alanları
- R-1 — Creator türündeki şirketin markasında üç yeni, isteğe bağlı alan vardır: **Ürün/hizmet**,
  **Hedef kitle**, **Marka tonu ve değerleri**; her biri en fazla 300 karakter (C-1). Editör ve Yönetici
  markayı eklerken ve düzenlerken bu alanları girer; İzleyici görür, değiştiremez (0012 marka kuralları).
- R-2 — Alanlar baştaki/sondaki boşluklardan arındırılarak saklanır; yalnızca boşluktan oluşan değer boş
  sayılır; 300 karakteri aşan değer alan adıyla reddedilir ve marka değişmez.

### İş birliği önerisi
- R-3 — Bir marka için öneriyi Editör ve Yönetici istek üzerine üretir; her rol okur (C-5). Öneri
  yalnızca creator türündeki şirketlerin markalarında vardır.
- R-4 — Öneri üretmek için şirketin bir creator analizi (0018) bulunmalıdır; yoksa "Önce creator
  analizini başlatın" denir ve hiçbir şey üretilmez (C-3).
- R-5 — Öneri dört bölümden oluşur (C-2): (1) **Uyum özeti** — creator'ın bu markaya neden uyduğu,
  analizden en az bir sayıyla; (2) **İçerik fikirleri** — tam olarak 3 fikir, her biri başlık ve kısa
  açıklama; (3) **Format ve sıklık** — önerilen içerik türü (Reels/video, carousel, görsel) ve dönem
  içindeki sayı; (4) **Takip edilecek ölçütler** — 2–4 ölçüt. Fiyat, bütçe ya da ücret içermez.
  Öneri yalnızca Türkçe üretilir (G-4).
- R-6 — Öneride hangi analizin kullanıldığı (analiz tarihi), üreten üye ve üretim zamanı görünür.
  Kullanılan analiz 30 günden eskiyse "Analiz 30 günden eski; önce yenilemeyi düşünün" uyarısı görünür,
  üretim engellenmez (C-3).
- R-7 — Her markanın yalnızca son önerisi tutulur; yeniden üretilen öneri öncekinin yerini alır (C-4).
  Marka silinince önerisi de silinir. Instagram bağlantısı kaldırılınca ya da farklı bir hesapla yeniden
  bağlanınca (analiz silinince, BR-9) şirketin bütün önerileri de silinir. Analiz aynı hesapla yenilenirse
  öneriler kalır ve "Öneri önceki analize dayanıyor" notu görünür (G-2).
- R-8 — Şirket başına günde en fazla 10 öneri üretilir (gün Türkiye saatine göre); kalan hak görünür.
  Başarısız üretim hak düşürmez ve markanın önceki önerisini bozmaz. Aynı marka için aynı anda yalnızca
  bir öneri üretilir; ikincisi "Bu marka için öneri hazırlanıyor" ile reddedilir (C-5). Üretim en fazla
  60 saniye sürer; aşılırsa sabit hata mesajı, hak düşmez (G-3). Üretim sürerken marka silinir, Instagram
  bağlantısı kaldırılır ya da başka hesaba bağlanırsa sonuç kaydedilmez ve hak düşmez (G-7).
- R-9 — AI'a yalnızca şunlar gider (C-7): markanın adı, kategorisi, Instagram kullanıcı adı, web sitesi,
  ürün/hizmet, hedef kitle, marka tonu; şirketin adı ve açıklaması; creator analizinin türetilmiş sonucu
  (sayılar ve analiz metinleri). Markanın notu, iletişim kişileri, e-posta adresleri, gönderim ve cevap
  kayıtları, Instagram erişim bilgisi, ham gönderiler ve gönderi açıklamaları gitmez.
- R-10 — AI öneri üretemezse (zaman aşımı, servis hatası, isteğin reddedilmesi, beklenen biçime
  uymayan çıktı) sabit bir hata mesajı gösterilir; AI'ın ham çıktısı gösterilmez, loglanmaz.

### Öneriye dayalı taslaklar
- R-11 — Markanın önerisi varsa taslak üretme formunda **"Öneriye dayandır"** seçeneği görünür ve
  varsayılan olarak işaretlidir; öneri yoksa seçenek görünmez (C-6). İşaretliyse AI'a ek olarak önerinin
  uyum özeti ve içerik fikirleri gider; işaretsizse taslak 0013'teki gibi üretilir. Yeni marka alanları
  (R-1) öneriye dayanmayan taslağa gitmez (G-6).
- R-12 — Öneriye dayalı taslakta, taslağın hangi öneriye (öneri zamanı) dayandığı görünür. Öneri sonradan
  yenilense ya da silinse de taslak değişmez.
- R-13 — Taslakların durumu, düzenleme, Yönetici onayı, kopyalama, gönderim ve günlük 30 taslak sınırı
  0013–0016'daki gibidir (BR-5, BR-7, BR-8); öneri hiçbir şeyi kendiliğinden göndermez ya da onaylamaz.

### Erişim ve izolasyon
- R-14 — Başka şirketin markası, önerisi ve analizi görünmez; istek "şirket yok" ile reddedilir. Yerel
  işletme türündeki şirkette yeni alanlar, öneri ve "Öneriye dayandır" yoktur.

## User experience
- **Flow:** creator şirketi → marka sayfası → (yeni alanlar markanın bilgilerinde) → "İş birliği önerisi"
  bölümü → (Editör/Yönetici) "Öneri hazırla" → hazırlanıyor → öneri kartı. Sonraki ziyarette kart, analiz
  tarihi, üreten ve "Öneriyi yenile" ile açılır. "Taslak hazırla" formunda "Öneriye dayandır" işaretli
  gelir. "Creator x Marka" sekmesinde analiz kartının altında markalar, öneri durumlarıyla (var / yok,
  tarih) listelenir ve marka sayfasına bağlanır (0018 UX: "kartın altı 0019'da dolar").
- **States:**
  - marka formu: yeni alanlar boş · dolu · 300 karakter aşımı (alan hatası) · İzleyici (yalnızca okuma)
  - öneri: analiz yok ("Önce creator analizini başlatın", analiz sekmesine bağlantı) · henüz öneri yok
    (Editör/Yönetici: "Öneri hazırla"; İzleyici: açıklama) · hazırlanıyor (duyurulur) · hazır (dört
    bölüm, analiz tarihi, üreten, zaman) · analiz 30 günden eski uyarısı · günlük hak doldu (kalan hak
    görünür) · bu marka için öneri hazırlanıyor (başka üye) · hata (önceki öneri yerinde kalır)
  - taslak formu: öneri var (seçenek işaretli) · öneri yok (seçenek yok) · öneriye dayalı taslakta
    dayandığı öneri zamanı
  - Creator x Marka sekmesi: marka yok (marka eklemeye bağlantı) · markalar, öneri var/yok
  - telefon genişliği: tek sütun
- **Design reference:** https://claude.ai/artifact/6oPYrDfQJ2a4P4CVeegiKh — sürüm `1797369856-e53c`,
  2026-12-16; artboard'lar: `Main` (marka sayfası, öneri hazır), `BrandForm` (yeni alanlar, 301 karakter
  hatası, İzleyici), `ProposalStates` (dokuz öneri durumu), `DraftForm` (öneriye dayandır, öneriye dayalı
  taslak etiketi), `CxmBrands` (sekmedeki marka listesi, boş durum), `Phone` (tek sütun). Ekran metinleri
  tasarımdaki gibidir; öneri metinleri ve sayılar örnek veridir. Bu sürümden sonraki tasarım değişikliği
  bir spec değişikliğidir (R-08).
- **Accessibility:** akış yalnızca klavyeyle tamamlanır; "hazırlanıyor" ve sonuç duyurulur; alan
  hataları alana bağlı ve duyurulur; metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: external-accounts` — öneri, bağlı Instagram hesabından türetilen analize dayanır ve
  bu türetilmiş veri AI'a gider. `Sensitive area: contact-data` — markanın notu ve iletişim kişileri AI'a
  gitmemeli (R-9). VERIFY yetki, izolasyon ve "AI'a giden alanlar" kriterlerinde kodu bilerek bozar; her
  fix turundan sonra review; tek geçişli review yok.
- Veri aktarımı: türetilmiş analizin (sayılar, analiz metni) model sağlayıcısına tekrar gitmesi PLAN'da
  ADR 0009'a not olarak eklenir; hukuki görüş alınmadı, karar insanın (G-5).
- Testlerde gerçek AI çağrılmaz; sahtesiyle taklit edilir. VERIFY'da insan: gerçek modelle bir marka
  için öneri ve öneriye dayalı taslak (0018'in gerçek analizi ön koşul; 0018 HUMAN-PENDING ile aynı park
  riski).
- Split: proposed 0019 (marka alanları + öneri) + 0020 (öneriye dayalı taslaklar); kept as one —
  Galip Badem, 2026-12-16, taslak tarafı ince (bir seçenek, AI'a iki ek alan, bir etiket); ayrı döngü
  iki kriter için tam plan/review/verify eklerdi (G-8).
- Out of scope:
  - Fiyat, bütçe, ücret önerisi (`payments-and-escrow` hassas alanı; ayrı spec).
  - Markanın Instagram hesabını ya da web sitesini okumak.
  - Önerinin geçmiş sürümleri, öneriyi elle düzenlemek, öneriyi markaya göndermek.
  - Otomatik öneri üretimi (analiz yenilenince ya da marka eklenince).
  - Yerel işletme türündeki şirketler.

## Acceptance criteria
- [x] AC-1 — Editör ve Yönetici markaya ürün/hizmet, hedef kitle ve marka tonu girer, düzenler ve
  temizler; değerler baştaki/sondaki boşluklardan arındırılır; 300 karakter kabul, 301 karakter alan adıyla
  reddedilir ve marka değişmez; İzleyici alanları görür ama değiştiremez (istek reddedilir).
- [x] AC-2 — Analizi olan creator şirketinde Editör ya da Yönetici öneri hazırlar; öneri tam dört bölümle
  (uyum özetinde en az bir sayı, tam 3 içerik fikri, format ve sıklık, 2–4 ölçüt), analiz tarihi, üreten
  ve zamanla görünür; her rol okur; fiyat/bütçe alanı yoktur.
- [x] AC-3 — Analizi olmayan şirkette öneri istenince "Önce creator analizini başlatın" görünür, AI
  çağrılmaz, hak düşmez. Kullanılan analiz 30 günden eskiyse uyarı görünür ve öneri yine üretilir
  (29 gün: uyarı yok, 31 gün: uyarı var).
- [x] AC-4 — Yeniden üretilen öneri öncekinin yerini alır (markada tek öneri); marka silinince önerisi de
  silinir; Instagram bağlantısı kaldırılınca ya da farklı hesapla yeniden bağlanınca şirketin bütün
  önerileri silinir; analiz aynı hesapla yenilenince öneriler kalır ve "önceki analize dayanıyor" notu
  görünür.
- [x] AC-5 — Şirket başına günde 10 öneri: 11. istek reddedilir ve kalan hak 0 görünür; gün Türkiye
  saatine göre döner; 60 saniyeyi aşan üretim zaman aşımıdır; başarısız üretim (zaman aşımı, servis
  hatası, ret, biçim dışı çıktı) hak düşürmez,
  sabit mesaj gösterir, önceki öneriyi bozmaz; AI'ın ham çıktısı ne ekranda ne logda görünür.
- [x] AC-6 — Aynı marka için aynı anda ikinci öneri isteği "Bu marka için öneri hazırlanıyor" ile
  reddedilir; farklı markalar için eşzamanlı istekler birbirini engellemez. Üretim sürerken marka silinir
  ya da Instagram bağlantısı kaldırılır/başka hesaba bağlanırsa sonuç kaydedilmez ve hak düşmez.
- [x] AC-7 — AI'a giden öneri isteği yalnızca R-9'daki alanları taşır: markanın notu, iletişim kişileri,
  e-posta adresleri, Instagram erişim bilgisi, ham gönderi ve gönderi açıklaması yoktur; fazla alan AI
  tarafında reddedilir.
- [x] AC-8 — Öneri varken taslak formunda "Öneriye dayandır" işaretli gelir; işaretliyken AI'a önerinin
  uyum özeti ve içerik fikirleri de gider ve taslakta dayandığı öneri zamanı görünür; işaretsizken ve öneri
  yokken (seçenek görünmez) AI isteği 0013'tekiyle aynıdır (yeni marka alanları dahil değil). Öneri
  sonradan yenilenince var olan taslak değişmez. Öneri yalnızca Türkçedir; taslak dili TR/EN kalır.
- [x] AC-9 — Öneriye dayalı taslak 0013–0016'daki gibi Taslak durumunda doğar; yalnızca Yönetici onaylar;
  günlük 30 taslak sınırı ortaktır; hiçbir şey kendiliğinden gönderilmez.
- [x] AC-10 — İzleyici öneri hazırlayamaz (kontrol yok, istek reddedilir); başka şirketin markası ve
  önerisi "şirket yok" ile reddedilir; yerel işletme şirketinde yeni alanlar, öneri ve "Öneriye dayandır"
  yoktur.
- [x] AC-11 — Ekran durumları (marka formu, öneri, taslak formu, Creator x Marka sekmesindeki marka
  listesi) tasarımdaki metinlerle görünür; akış klavyeyle tamamlanır, "hazırlanıyor" ve sonuç duyurulur,
  telefonda tek sütun, otomatik erişilebilirlik taramasında ihlal yoktur.

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 0 |
| Fix rounds | 1 (review 1 → fix-1) |
| Review findings: real / noise / deferred | 4 / 2 / 4 (review 1–2 + VERIFY 1; investigate 3 → SHIP'te insan gözlemi; B-064, B-065, B-066, B-067) |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 (ev sunucusunda 0020 dal derlemesiyle çalışıyor) |
