# Spec 0020 — Creator x Marka: kategoriye göre marka keşfi

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0020-plan.md`
- Self-critique: done — G-1–G-9 önerilerin aynen kabulü; spec onayı: Galip Badem, 2026-12-17 ("onaylıyorum")
- Source: ürün sahibinin isteği (2026-12-17, gerçek analizden sonra): "İş birliğine uygun marka kategorileri
  için Instagram hesaplarıyla iş birliği yapabilecek markaları bulup önersin; tıkladığım markaya marka
  oluşturalım ve iletişime geçelim." Ön kararlar (2026-12-17, Galip Badem): kaynak AI + web araması;
  tıklama marka taslağı + onay; video fikirleri için 0019'un önerisi kullanılır, yetmezse ayrı gereksinim
  (seçenek A). CLARIFY kararları C-1–C-8: Galip Badem, 2026-12-17 (önerilerin aynen kabulü — "kabul ediyorum").
- Depends on: spec 0018 (creator analizi ve kategorileri), spec 0019 (marka alanları, öneri). 0019 ship
  edilmeden bu işin PR'ı main'e açılmaz; dal 0019'un dalından açılır.
- Design: https://claude.ai/artifact/6oPYrDfQJ2a4P4CVeegiKh#page-s0020 — sürüm `1797461281-3c91`, 2026-12-17, 0019 tasarım dosyasında "Spec 0020 — Marka keşfi" sayfası; artboard'lar `CxdDiscovery`, `CxdDiscoveryStates`, `CxdAddBrand`, `CxdPhone`. Onay: Galip Badem, 2026-12-17 ("onaylıyorum devam et")

## Intent
Creator ekibi, creator analizinin önerdiği her iş birliği kategorisi için Instagram'da aktif, gerçek ve
güncel markaları panelde görmek istiyor; hangi markaya yazacağını aramakla vakit kaybetmeden. AI, web
aramasıyla kategori başına markalar bulur; her marka web sitesi, Instagram adı, neden uygun olduğu ve
kaynak bağlantısıyla gelir. Ekip bir markaya tıklayınca marka formu dolu açılır, kontrol edip kaydeder ve
mevcut akışla devam eder (öneri → taslak → onaylı gönderim). Başarı: bir kategoriden ilk taslağa birkaç
dakikada geçilir. Bilerek yapılmayanlar: iletişim e-postası ya da kişi bulmak, markaların Instagram
hesabını Meta üzerinden okumak, otomatik marka oluşturma ya da gönderim.

## Requirements

### Arama
- R-1 — Creator analizindeki her iş birliği kategorisinin yanında "Marka bul" vardır; Editör ve Yönetici
  başlatır (C-1, C-6). Arama yalnızca insan isteğiyle yapılır; kendiliğinden tekrarlanmaz. Creator analizi
  yoksa kategori de yoktur ve arama yapılamaz.
- R-2 — Bir arama o kategori için en fazla 5 marka önerir; Türkiye'de satış yapan markalar öncelikli,
  yabancı marka Türkiye'de satılıyorsa olabilir (C-2). AI, web aramasıyla markaları bulur ve her biri için
  kaynak gösterir; kaynağı olmayan marka önerilmez. Bir arama içinde en fazla 5 web sorgusu yapılır; marka
  başına en fazla 3 kaynak gösterilir (G-7). Alkol, tütün, kumar ve bahis, kripto yatırım ve reçeteli ilaç
  markaları önerilmez (G-8). Aynı marka (ad ya da Instagram adı, BR-1 kuralıyla) bir sonuçta bir kez yer
  alır (G-4).
- R-3 — Her önerilen markada: ad, Instagram adı (varsa), web sitesi, 1–2 cümlelik "neden uygun" ve en az
  bir kaynak bağlantısı vardır (C-3). Instagram adı bulunamazsa ya da panelin Instagram adı kuralına
  uymazsa (baştaki `@` atılır; harf, rakam, `.` ve `_`, 1–30 karakter) marka yine önerilir, Instagram alanı
  boş kalır (G-3).
- R-4 — Şirket başına günde en fazla 10 arama (Türkiye saati); başarısız arama hak düşürmez; bir
  kategoride aynı anda tek arama; arama en fazla 90 saniye sürer, aşarsa zaman aşımıdır (C-4). Kalan
  hak görünür.
- R-5 — AI'a ve web aramasına giden: kategori adı, creator analizindeki niş, konular ve kitle özeti
  metinleri ve hedef pazar (Türkiye). Gitmeyen: gönderi açıklamaları, takipçi verisi, istatistikler,
  erişim bilgisi, şirketin markaları, marka notları ve iletişim kişileri, üye e-postaları (C-7).
- R-6 — Hatalar sabit sebep kodu ve Türkçe mesajla: analiz yok · günlük hak doldu · bu kategoride arama
  sürüyor · zaman aşımı · AI ya da arama şu an kullanılamıyor · sonuç bulunamadı. Hiçbirinde önceki
  sonuç bozulmaz ve hak düşmez; AI hiç marka döndürmezse de "sonuç bulunamadı"dır ve hak düşmez (G-5).

### Sonuçlar
- R-7 — Kategori başına yalnızca son arama sonucu saklanır; yeniden arama öncekinin yerini alır (C-5).
  Sonuç, kimin ve ne zaman aradığını gösterir. Creator analizi yenilenince sonuçlar kalır; Instagram
  bağlantısı kaldırılınca ya da başka hesaba bağlanınca (analizle birlikte) silinir. Yenilenen analizde
  artık olmayan bir kategorinin sonucu da silinir; kategori adları büyük/küçük harf ve Türkçe I/İ farkı yok
  sayılarak karşılaştırılır (G-1).
- R-8 — Panelde zaten olan marka (BR-1: aynı ad ya da Instagram adı) sonuçta "Markalarda var" diye
  işaretlenir ve o markanın sayfasına götürür; yeni marka olarak eklenemez. İşaret sonuç her okunduğunda
  o anki markalara göre hesaplanır (G-6).
- R-9 — Sonuçları şirketteki her rol görür; İzleyici arama yapamaz ve marka oluşturamaz (C-6). Başka
  şirketin sonuçları hiçbir yoldan görünmez.

### Markayı oluşturma
- R-10 — Editör ve Yönetici önerilen bir markada "Marka olarak ekle" der; marka formu ad, Instagram adı,
  web sitesi ve kategoriyle dolu açılır, kullanıcı değiştirip kaydeder (taslak + onay). Kaydetme 0012'nin
  ve 0019'un kurallarıyla yapılır (BR-1 dahil); vazgeçilirse hiçbir şey oluşmaz. Kaydedince markanın
  sayfası açılır; öneri kartı oradadır (0019), öneri istekle hazırlanır. "Neden uygun" ve kaynaklar markaya
  kaydedilmez, yalnızca sonuçta görünür; markanın notuna bir şey yazılmaz (G-2).
- R-11 — Kaydedilen marka sonuçta "Markalarda var" olur. Marka oluşturma iletişim kişisi eklemez; kişiyi
  kullanıcı 0015'teki gibi ekler.

## User experience
- **Flow:** creator şirketi → Creator x Marka → analiz kartında "İş birliğine uygun marka kategorileri" →
  bir kategoride "Marka bul" → aranıyor → o kategorinin altında en fazla 5 marka kartı → "Marka olarak
  ekle" → dolu marka formu → kaydet → markanın sayfası (öneri kartı) → "Öneri hazırla" (0019).
- **States:**
  - kategori: aranmadı ("Marka bul") · aranıyor (duyurulur, düğme pasif) · sonuçlar (arayan, zaman,
    "Yeniden ara") · sonuç bulunamadı · hata (önceki sonuç yerinde kalır) · bu kategoride arama sürüyor ·
    günlük hak doldu (kalan hak görünür) · İzleyici (sonuçlar görünür, düğme yok)
  - marka kartı: yeni ("Marka olarak ekle") · "Markalarda var" (markaya git) · Instagram adı yok · kaynak
    bağlantısı (yeni sekmede açılır)
  - marka formu: dolu açılır · aynı marka zaten var (BR-1 hatası) · vazgeç
  - telefon genişliği: tek sütun
- **Design reference:** https://claude.ai/artifact/6oPYrDfQJ2a4P4CVeegiKh#page-s0020 — sürüm `1797461281-3c91`; ekran metinleri tasarımdaki gibidir; marka adları ve bağlantılar örnek veridir. Bu sürümden sonraki tasarım değişikliği bir spec değişikliğidir (R-08).
- **Accessibility:** akış yalnızca klavyeyle tamamlanır; "aranıyor" ve sonuç duyurulur; dış bağlantılar
  yeni sekmede açıldığını söyler; metin kontrastı WCAG AA.

## Constraints & out of scope
- Yeni dış veri akışı: kategori ve analiz özeti model sağlayıcısına (Anthropic) ve onun web arama aracına
  gider; ADR 0012 PLAN'da yazılır (ADR 0004 Revisit trigger). Web aramasının maliyeti R-4 ile tavanlanır
  (tahmini arama başına $0.10–0.30).
- Web'den gelen metin güvenilmez veridir: sayfalardaki yönergeler AI'ın görevini değiştirmez (LLM01);
  çıktı yapısal ve sınırlıdır (ad, Instagram adı, web sitesi, neden, kaynaklar), kaydedilmeden önce
  doğrulanır (LLM02). Web sitesi ve kaynak bağlantıları yalnızca https.
- Testlerde gerçek AI ve gerçek web araması çağrılmaz; sahteleriyle taklit edilir. VERIFY'da insan gerçek
  aramayı dener.
- Out of scope:
  - İletişim e-postası, PR kişisi ya da telefon bulmak (contact-data; ayrı karar).
  - Markanın Instagram hesabını Meta ile doğrulamak (Business Discovery) — sonraki bir iş.
  - Kategori dışı serbest marka araması; kategori düzenlemek.
  - Bulunan markaya otomatik öneri ya da taslak üretmek (öneri insan isteğiyle, 0019).
  - Önerideki video fikirlerini zenginleştirmek (seçenek B) — gerçek önerilerden sonra ayrı karar.

## Acceptance criteria
- [x] AC-1 — Editör ve Yönetici bir kategoride "Marka bul" der; en fazla 5 marka ad, Instagram adı (varsa),
  https web sitesi, "neden uygun" ve en az bir https kaynakla gelir; kaynağı olmayan öneri gösterilmez.
- [x] AC-2 — AI'a giden istek yalnızca R-5'teki alanları taşır; açıklamalar, istatistikler, erişim bilgisi,
  marka notları, iletişim kişileri ve üye e-postaları taşınmaz.
- [x] AC-3 — Şirket başına günde 10 arama (Türkiye saati); 11. istek reddedilir ve kalan hak görünür;
  başarısız arama hak düşürmez; aynı kategoride aynı anda ikinci arama reddedilir; 90 saniyeyi aşan arama
  zaman aşımıdır.
- [x] AC-4 — Hatalar (R-6) sabit sebep ve Türkçe mesajla görünür; hiçbirinde önceki sonuç bozulmaz.
  Sonuç bulunamazsa "sonuç bulunamadı" durumu görünür.
- [x] AC-5 — Kategori başına yalnızca son sonuç saklanır, arayanı ve zamanı gösterir; Instagram bağlantısı
  kaldırılınca ya da başka hesaba bağlanınca sonuçlar silinir; yenilenen analizde olmayan kategorinin
  sonucu silinir.
- [x] AC-6 — Panelde aynı ad ya da Instagram adıyla olan marka "Markalarda var" görünür ve markanın
  sayfasına götürür; eklenemez.
- [x] AC-7 — "Marka olarak ekle" formu ad, Instagram adı, web sitesi ve kategoriyle dolu açar; kaydedince
  marka oluşur (0012/0019 kuralları, BR-1) ve sayfası açılır; vazgeçilirse hiçbir şey oluşmaz; sonuç
  "Markalarda var" olur.
- [x] AC-8 — İzleyici sonuçları görür, arayamaz ve marka ekleyemez (kontrol yok, istek reddedilir); başka
  şirketin sonuçları hiçbir istekte görünmez; görülemeyen şirket "şirket yok" gibi yanıtlanır.
- [x] AC-9 — Web'den gelen içerikteki yönergeler çıktıyı değiştirmez; biçime uymayan ya da https olmayan
  bağlantı taşıyan öneri atılır; model cevabı ve web içeriği loglanmaz.
- [x] AC-10 — Ekranlar durumları tasarımdaki gibi gösterir; akış klavyeyle tamamlanır; "aranıyor" ve sonuç
  duyurulur; otomatik erişilebilirlik denetimi ihlal göstermez; telefonda tek sütun. VERIFY'da insan gerçek
  bir arama yapar ve bir markayı ekler.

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
| Fix rounds | 3 (review 1 → fix-1, review 2 → fix-2, sunucu gözlemi S-1 → fix-3) |
| Review findings: real / noise / deferred | 13 / 5 / 0 (review 1–3 + VERIFY; investigate 1 (R2-3) → SHIP'te insan gözlemi; review 3 iki notu noise) |
| Regressions introduced | 0 |
| Bugs escaped to production | 1 (S-1: sonuç satırları log'a düşmüyordu; ev sunucusunda bulundu, fix-3) |
