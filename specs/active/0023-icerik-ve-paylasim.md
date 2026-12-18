# Spec 0023 — İçerik hazırlama ve paylaşım: AI taslağı, onay, Instagram ve Facebook sayfası

- Status: In progress
- Mode: lite
- Plan: `specs/plans/0023-plan.md`
- Self-critique: done — G-1–G-4, önerilerin aynen kabulü (Galip Badem, 2026-12-19, "evet tasarım yap, tek spec iki dilim, onaylıyorum")
- Source: ADR 0010 yol haritası madde 4 (AI içerik stüdyosu) ve madde 7 (onay + yayın); ürün sahibinin isteği
  (2026-12-19): "şimdi önceliğimiz badem kahvaltı ve gözleme evi için sosyal medya yönetimi içerik oluşturma
  paylaşma kısımları". CLARIFY kararları C-1–C-8: Galip Badem, 2026-12-19:
  C-1 kapsam: AI metin + onay + paylaşım; tek görsel, carousel, reels ve hikâye ("1 + reels videoları + hikaye");
  C-2 onaylanan içerik anında paylaşılır (planlı yayın sonraki spec);
  C-3 AI seçilen görsel/videoya ve kısa nota bakar; C-4 yalnızca Türkçe, şirkete "marka sesi" alanı;
  C-5 kanal gönderi başına seçilir: Instagram ve/veya Facebook sayfası;
  C-6 video hazır yüklenir; fotoğraflardan otomatik video ayrı spec (öneri 0025, "bazen 2 de olabilir");
  C-7 "AI hazırlar, ben sadece kontrol edip paylaş derim": taslağı AI yazar, Yönetici kontrol eder, düzenler, paylaşır;
  C-8 numara: bu iş 0023, Google İşletme Profili 0024'e kayar.
- Design: https://claude.ai/artifact/DydXLVsQNVFA7pVrDAnbPt — sürüm `1797634229-8cc7`, 2026-12-19, uygulamanın koyu
  teması (0022 ile aynı); artboard'lar `Main` (içerik listesi), `Editor` (yeni içerik · AI taslağı), `Share` (onay
  penceresi · kanal sonuçları), `States` (marka sesi · durumlar) (G-1).
- Depends on: 0017 (medya kütüphanesi), 0022 (Meta bağlantısı). Dal 0022'nin üstünde; merge sırası 0017 → 0022 → 0023.

## Intent
Badem Kahvaltı & Gözleme Evi'nin sosyal medyası bugün panelden yönetilemiyor: içerik elle yazılıp telefondan
paylaşılıyor. Ürün sahibi, medya kütüphanesindeki fotoğraf ya da videoyu seçip kısa bir not yazınca AI'ın
işletmenin sesiyle Türkçe açıklamayı ve etiketleri hazırlamasını, kendisinin yalnızca kontrol edip "Paylaş"
demesini istiyor; içerik tek tıkla Instagram'a ve/veya Facebook sayfasına gider. Başarı: bir gönderi, carousel,
reels ya da hikâye panelden hazırlanıp onaylanır ve iki kanalda da yayında görünür; onaysız hiçbir şey çıkmaz
(BR-5). Bilerek yapılmayanlar: planlı yayın, aylık içerik planı, AI ile görsel ya da video üretimi, fotoğraftan
video, yorum/DM, reklam, ölçüm, Google İşletme Profili.

## Requirements
### Marka sesi
- R-1 — Her şirketin bir "marka sesi" vardır: ton (serbest metin), kaçınılacak sözcük/konular, en fazla 3 örnek
  gönderi metni. Yönetici düzenler; Editör ve İzleyici görür. Boş marka sesiyle de taslak hazırlanır (AI genel,
  sıcak ve sade bir Türkçe kullanır).

### Taslak
- R-2 — Editör ya da Yönetici bir içerik taslağı başlatır: içerik türü (gönderi · carousel · reels · hikâye),
  medya kütüphanesinden medya, kısa not (en fazla 500 karakter, isteğe bağlı) ve kanallar (Instagram, Facebook
  sayfası; en az biri, yalnızca şirkette bağlı olanlar).
- R-3 — Tür ile medya uyumu: gönderi 1 görsel; carousel 2–10 görsel ve/veya video; reels 1 video; hikâye 1 görsel
  ya da 1 video. Uymayan seçim taslak oluşmadan Türkçe mesajla reddedilir. Meta'nın biçim sınırları (oran, süre,
  boyut) plan'da belgeden okunur ve paylaşımdan önce denetlenir.
- R-4 — "AI ile hazırla": AI seçilen görselleri (videoda bir kapak karesini), notu ve marka sesini kullanarak
  Türkçe açıklama ve 3–15 etiket önerir; hikâyede açıklama yoktur (yalnızca medya). AI'a şirket adı, marka sesi,
  not, içerik türü ve görseller gider; token, üye e-postaları ve başka şirketin verisi gitmez.
- R-5 — Taslak düzenlenebilir: açıklama (Instagram sınırı 2.200 karakter, en fazla 30 etiket), kanallar, medya
  sırası. AI yeniden çalıştırılabilir; her çalıştırma önceki metnin yerine geçer, elle yapılan değişiklik
  "AI ile yeniden hazırla" onayı olmadan silinmez.
- R-6 — Şirket başına günde en fazla 30 AI hazırlığı (Türkiye saati), aynı taslakta aynı anda bir tane, en fazla
  60 saniye; başarısız hazırlık hak düşürmez ve taslağı bozmaz.

### Onay ve paylaşım
- R-7 — Yalnızca Yönetici "Paylaş"a basar; onay ekranı kanalları, türü, medyayı ve son metni gösterir. Paylaş =
  onay (BR-5); onaylanan içerik artık değişmez.
- R-8 — Paylaşım her kanala ayrı gider ve kanal başına sonuç tutulur: paylaşılıyor · paylaşıldı (yayın bağlantısıyla)
  · başarısız (sabit sebep, Türkçe mesaj). Bir kanalın başarısızlığı diğerini geri almaz; başarısız kanal aynı
  içerikle "Yeniden dene" ile tekrar denenir, başarılı kanal ikinci kez paylaşılmaz.
- R-9 — Sonucu bilinmeyen paylaşım (zaman aşımı) kendiliğinden tekrar denenmez; "sonuç bilinmiyor" görünür ve
  Yönetici kanalda bakıp "paylaşıldı say" ya da "yeniden dene" seçer (çift gönderi riskine karşı).
- R-10 — Meta bağlantısı koptuysa ya da kanalın paylaşım izni yoksa o kanal seçilemez ve sebebi görünür
  ("Facebook sayfasına paylaşım için yeniden bağlayın"); izin 0022'nin fazla izinlerinden okunur, yeni izin
  yalnızca o kanal için gerekir.

### Liste ve görünürlük
- R-11 — "İçerik" sekmesi şirketin taslaklarını ve paylaşımlarını en yeni üstte listeler: tür, ilk medya küçük
  resmi, metnin başı, kanal durumları, hazırlayan ve zaman. Her rol görür; Editör ve Yönetici taslak açar,
  düzenler ve siler (paylaşılmış içerik silinmez, kayıt olarak kalır; Meta'dan silme yok).
- R-12 — Şirket izolasyonu: başka şirketin taslağı, medyası ve kanalı görülmez ve kullanılmaz ("şirket yok", 0010);
  creator ve yerel işletme şirketlerinin ikisinde de çalışır.

## User experience
- **Flow:** şirket → "İçerik" → "Yeni içerik" → tür seç → medya kütüphanesinden seç (0017 seçici) → not yaz,
  kanalları işaretle → "AI ile hazırla" → metni ve etiketleri kontrol et/düzenle → (Yönetici) "Paylaş" → onay
  penceresi → kanal başına durum → yayın bağlantıları.
- **States:** liste boş ("Henüz içerik yok") · taslak (AI hazırlamadı) · AI hazırlıyor · AI hazırlığı başarısız ·
  günlük hak bitti · kanal seçilemez (bağlı değil / koptu / izin yok) · tür–medya uyumsuz · paylaşılıyor ·
  kanal başına paylaşıldı / başarısız / sonuç bilinmiyor · İzleyici (yalnızca görür) · Editör (Paylaş yok).
- **Design reference:** https://claude.ai/artifact/DydXLVsQNVFA7pVrDAnbPt (sürüm `1797634229-8cc7`; G-1).
- **Accessibility:** tüm akış klavyeyle; durum değişiklikleri duyurulur (role="status"/"alert"); medya seçicide
  alternatif metin olarak medya adı; otomatik erişilebilirlik denetimi ihlal göstermez. Mobil düzen B-082
  (responsive spec) kapsamında.

## Constraints & out of scope
- `Sensitive area: external-accounts` — Meta'ya içerik yayımlama (dışarı giden içerik, BR-5); Meta erişim bilgisi.
  VERIFY onay, yetki (yalnızca Yönetici paylaşır), şirket izolasyonu, çift paylaşım ve "onaysız çıkmaz"
  kriterlerinde kodu bilerek bozar; her fix turundan sonra review.
- Meta, medyayı panelin verdiği bir adresten kendisi indirir: medya dosyası paylaşım süresince Meta'nın
  erişebileceği süreli bir bağlantıyla verilir (0017 nesne deposu); kalıcı açık bağlantı yok.
- Facebook sayfasına paylaşım `pages_manage_posts` gerektirir (0022'de verilmedi): Meta yapılandırmasına insan
  ekler, şirket bir kez yeniden bağlanır. Instagram paylaşımı `instagram_content_publish` ile (0022'de verildi,
  B-079). İzin listesi değişikliği ADR 0014'e ek ya da yeni ADR ile, PLAN'da.
- Meta uygulaması geliştirme modunda kalır (0022 S-7): yalnızca uygulamada rolü olan kişilerin hesapları.
- AI çağrısı ai-engine üzerinden; görsel girdi model maliyeti PLAN'da hesaplanır (günlük 30 hak üst sınırı).
- Testlerde gerçek Meta ve gerçek model çağrılmaz. VERIFY'da insan sunucuda Badem Kahvaltı için gerçek bir
  gönderi, carousel, reels ve hikâyeyi Instagram'a ve Facebook sayfasına paylaşır.
- Out of scope: planlı yayın ve takvim; aylık plan/story planı; AI görsel/video üretimi; fotoğraftan video (0025);
  yorum, DM, reklam; paylaşım sonrası istatistik; Meta'dan silme/düzenleme; birden fazla şirkete aynı anda
  paylaşım; Google İşletme Profili (0024); mobil düzen (B-082).
- Split: 12 kriter, tek yetenek (içeriği hazırlayıp paylaşmak); tek spec, build iki dilimde (G-2): dilim 1 marka sesi +
  taslak + AI (AC-1–AC-5, AC-10 taslak kısmı); dilim 2 onay + paylaşım (AC-6–AC-9, AC-11, AC-12). Dilim 1 kendi
  başına kullanılabilir (AI taslakları elle kopyalanabilir).
- Self-critique boşlukları (G-3, G-4, PLAN'da kapanır): Meta'nın reels/hikâye biçim sınırları ve Facebook sayfasının
  API ile hikâye desteği belgeden okunur (desteklemiyorsa Facebook'ta hikâye türü seçilemez); 0017'nin 5–10 dakikalık
  süreli bağlantısı Meta'nın video işleme süresine yetiyor mu, yetmezse paylaşıma özel daha uzun süreli bağlantı.

## Acceptance criteria
- [ ] AC-1 — Yönetici marka sesini (ton, kaçınılacaklar, en fazla 3 örnek) düzenler; Editör ve İzleyici görür ama
  düzenleyemez; boş marka sesiyle de AI taslağı hazırlanır.
- [ ] AC-2 — Editör ya da Yönetici tür, medya, not ve kanal seçerek taslak oluşturur; tür–medya uyumsuzluğu
  (ör. reels'e görsel, carousel'e 1 ya da 11 medya) taslak oluşmadan Türkçe mesajla reddedilir.
- [ ] AC-3 — "AI ile hazırla" seçilen görseller, not ve marka sesiyle Türkçe açıklama ve 3–15 etiket üretir;
  hikâyede metin üretilmez; AI'a giden veri yalnızca R-4'teki alanlardır (token, e-posta, başka şirket verisi yok).
- [ ] AC-4 — Taslak düzenlenir (açıklama ≤2.200 karakter, ≤30 etiket, kanal, medya sırası); AI'ı yeniden çalıştırmak
  elle yapılan değişikliği onaysız silmez.
- [ ] AC-5 — Günde 30 AI hazırlığı sınırı, aynı taslakta tek hazırlık ve 60 saniye sınırı uygulanır; başarısız
  hazırlık hak düşürmez ve taslağı bozmaz.
- [ ] AC-6 — Yalnızca Yönetici paylaşır; Editör ve İzleyici paylaşım isteği reddedilir; onaylanan içerik değişmez.
  Onay ekranı kanal, tür, medya ve son metni gösterir.
- [ ] AC-7 — Gönderi, carousel, reels ve hikâye seçilen kanallara gider; her kanalın sonucu ve yayın bağlantısı
  görünür.
- [ ] AC-8 — Bir kanal başarısız olursa diğeri etkilenmez; "Yeniden dene" yalnızca başarısız kanalı dener;
  başarılı kanal ikinci kez paylaşılmaz; sonucu bilinmeyen paylaşım kendiliğinden tekrar denenmez.
- [ ] AC-9 — Bağlı olmayan, kopmuş ya da paylaşım izni olmayan kanal seçilemez ve sebebi görünür; Meta'nın biçim
  sınırını aşan medya paylaşımdan önce sabit sebeple reddedilir.
- [ ] AC-10 — "İçerik" listesi taslak ve paylaşımları durumlarıyla gösterir; paylaşılmış içerik silinemez;
  taslak silinir.
- [ ] AC-11 — Başka şirketin taslağı, medyası ve kanalı görülmez ve kullanılmaz ("şirket yok"); erişim bilgisi
  log'a, hata mesajına ve tarayıcıya gitmez; medya Meta'ya yalnızca süreli bağlantıyla verilir.
- [ ] AC-12 — Ekran durumları tasarımdaki gibi; akış klavyeyle tamamlanır; durumlar duyurulur; otomatik
  erişilebilirlik denetimi ihlal göstermez. VERIFY'da insan sunucuda Badem Kahvaltı için dört türü iki kanala
  paylaşır.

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
