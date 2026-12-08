# Spec 0012 — Marka hattı

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0012-plan.md`
- Self-critique: done
- Source: ADR 0002 yol haritası (iş birliği hattı); 0011 ANALYZE kararları (Galip Badem, 2026-12-08:
  yalnızca creator türü şirket, elle giriş, sabit aşamalar, bedel yok, rol yetkileri, brief kodu
  silinir — B-022). Bu spec'in netleştirme kararları C-1–C-7, Galip Badem, 2026-12-08
  (önerilerin hepsi kabul).
- Revision 1 (PLAN, R-10; Galip Badem, 2026-12-08): eski Brand/Creator hesap rolü oturum
  yanıtlarında da döndüğü için kaldırılması 0008 oturum sözleşmesini değiştirir; rol bu işten
  çıkarıldı (R-12, AC-13 daraltıldı). Rol ve kayıt şemaları B-022 / B-023 olarak backlog'da kalır.
- Design: https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm `1796737021-4df5`,
  2026-12-08, 0010/0011 görsel diliyle; "Spec 0012" bölümü

## Intent
thedidivibe'nin ekibi iş birliği yapmak istediği markaları bugün aklında ya da dağınık notlarda
tutuyor; kime yazıldığı, kimle görüşüldüğü ve hangisinin anlaştığı tek yerden görünmüyor. Bu iş,
creator türündeki şirketlere bir marka hattı ekler: ekip markaları elle girer, her markanın
aşamasını (Aday → İletişime geçildi → Görüşülüyor → Anlaşıldı → Tamamlandı, ya da Olumsuz) takip
eder, kimin ne zaman aşama değiştirdiğini görür ve not düşer. Başarı: Editör yeni bir markayı bir
dakikadan kısa sürede ekler; ekip hangi markanın hangi aşamada olduğunu tek ekranda görür; bir
şirketin markaları başka bir şirkete hiçbir yoldan görünmez; silinen bir markanın kişisel verisi
sistemde kalmaz. Bilerek yapılmayanlar: AI ile e-posta/DM taslağı (0013), Gmail bağlantısı (0014),
CSV içe aktarma, anlaşma bedeli ve ödeme takibi. Park edilmiş eski brief kodu ve verisi bu işte
tamamen kalkar.

## Requirements
- R-1 — Markalar ekranı yalnızca türü creator olan şirketlerde vardır. Yerel işletme türündeki
  şirkette sekme görünmez ve o şirket için yapılan her marka isteği "marka yok" gibi yanıtlanır.
  Sahip şirketin türünü değiştirirse markalar silinmez; yalnızca erişim kapanır ve tür yeniden
  creator olunca markalar olduğu gibi geri gelir (G-5).
- R-2 — Bir marka şu bilgileri taşır: ad (zorunlu), Instagram kullanıcı adı, e-posta, web sitesi,
  kategori, not (hepsi isteğe bağlı) ve aşama. Ayrı bir "iletişim kişisi adı" yoktur (C-1).
  Instagram adı `https://www.instagram.com/<ad>` adresine, web sitesi kendi adresine bağlanır; iki
  bağlantı da yeni sekmede, açan sayfaya erişim vermeden açılır (G-6).
- R-3 — Aşamalar sabittir: Aday · İletişime geçildi · Görüşülüyor · Anlaşıldı · Tamamlandı ·
  Olumsuz. Her aşamadan her aşamaya geçilebilir, Olumsuz'dan geri dönmek dahil (C-3). Yeni marka
  eklenirken başlangıç aşaması seçilir (varsayılan Aday); sonraki değişiklikler yalnızca markanın
  sayfasından yapılır.
- R-4 — Her aşama değişikliği geçmişe yazılır: kim (üyenin e-postası), ne zaman, hangi aşamadan
  hangisine. Markanın eklenmesi de geçmişin ilk satırıdır ("Eklendi · <aşama>"). Geçmiş markanın
  sayfasında en yenisi üstte görünür ve değiştirilemez (C-4). Üye organizasyondan kaldırılsa da
  geçmişteki e-postası kalır (G-2).
- R-5 — Aynı şirkette aynı adla ya da aynı Instagram kullanıcı adıyla ikinci bir marka olamaz;
  büyük/küçük harf (Türkçe kurallarıyla), baştaki/sondaki boşluk ve Instagram adındaki baştaki `@`
  farkı yok sayılır. Başka bir şirkette aynı marka serbesttir (C-5).
- R-6 — Yetkiler (0010 rolleri): Editör ve Yönetici marka ekler, bilgilerini düzenler ve aşamasını
  değiştirir; yalnızca Yönetici (sahip dahil) markayı siler; İzleyici listeyi ve marka sayfasını
  görür, hiçbir değişiklik yapamaz. Rol her istekte sunucu kaydından gelir.
- R-7 — Silme kalıcıdır: Yönetici onay sorusundan sonra siler; markanın bilgileri, notu ve geçmişi
  geri alınamaz biçimde gider; çöp kutusu yoktur (C-2).
- R-8 — Liste: aşamaya göre filtre (her aşamanın marka sayısıyla), ada ya da Instagram kullanıcı
  adına göre arama; en son değişen marka üstte. Sayfalama yoktur (C-6).
- R-9 — Aşama değiştirilirken, üye sayfayı açtığından beri marka başka bir üye tarafından
  değiştirildiyse değişiklik yapılmaz; üye güncel aşamayı görür ve yeniden karar verir. Bilgi
  düzenlemesinde böyle bir denetim yoktur: son kaydeden kazanır (G-4).
- R-10 — Kişisel veri (C-1): e-posta ve not kişisel veri sayılır; yalnızca o şirkette rolü olan
  üyelere görünür; loglara ve hata yanıtlarına yazılmaz.
- R-11 — Her ret sabit bir sebep kodu ve Türkçe bir mesajla döner; `null` gönderilen alan geçersiz
  sayılır (0009 R-9 kuralı). Başka şirketin markası ya da rolü olmayan şirketin markası, var olmayan
  markayla aynı yanıtı alır (0010 izolasyon kuralı).
- R-12 — Park edilmiş 0009 brief özelliği kalkar: brief ekranı, brief istekleri, brief verisi ve
  brief özellik bayrağı silinir (B-022'nin brief kısmı). Hesapların eski Brand/Creator rolü ve oturum
  yanıtlarındaki karşılığı bu işte değişmez (Revision 1). Var olan hesaplar giriş yapmaya ve
  0010/0011 davranışına aynen devam eder.

## User experience
- **Flow (Editör / Yönetici):**
  1. Şirket seçicide creator türü şirket (thedidivibe) → "Markalar" sekmesi → liste.
  2. "Marka ekle" → form (ad zorunlu; Instagram, kategori, e-posta, web sitesi, başlangıç aşaması,
     not) → "Markayı ekle" → markanın sayfası.
  3. Listeden marka → marka sayfası: bilgiler, "Aşamayı değiştir" (yeni aşama + "Aşamayı kaydet"),
     aşama geçmişi, "Düzenle" (bilgiler; aşama formda yok).
  4. Yönetici: marka sayfası → "Markayı sil" → onay sorusu → "Kalıcı olarak sil" → liste.
- **Flow (İzleyici):** Markalar → liste → marka sayfası; ekleme, düzenleme, aşama ve silme
  kontrolleri hiç görünmez.
- **States:**
  - liste: dolu · boş (Editör/Yönetici: "İlk markayı ekle"; İzleyici: düğmesiz açıklama) · arama/
    filtre eşleşmedi ("Filtreleri temizle") · yükleniyor · sunucuya ulaşılamıyor ("Tekrar dene")
  - form: boş · alan hataları (özet + alan mesajları) · aynı marka var (var olan markaya bağlantı) ·
    kaydediliyor · düzenleme
  - marka sayfası: Yönetici · İzleyici · aşama kaydediliyor · aşama çakışması (R-9) · silme onayı ·
    marka bulunamadı (silinmiş, başka şirketin ya da hiç olmayan marka)
  - telefon genişliği: liste kartlara döner; marka sayfası tek sütun
- **Design reference:** https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm `1796737021-4df5`,
  2026-12-08; "Spec 0012" bölümündeki artboard'lar: `BrandsLoaded`, `BrandsEmpty`,
  `BrandsFilterEmpty`, `BrandsLoading`, `BrandsOffline`, `BrandsViewerEmpty`, `BrandFormEmpty`,
  `BrandFormErrors`, `BrandFormDuplicate`, `BrandFormSubmitting`, `BrandFormEdit`, `BrandDetail`,
  `BrandDetailViewer`, `BrandStageSaving`, `BrandStageConflict`, `BrandConfirmDelete`, `BrandGone`,
  `BrandsPhone`, `BrandDetailPhone`. Ekran metinleri tasarımdaki gibidir. Bu sürümden sonraki
  tasarım değişikliği bir spec değişikliğidir (R-08).
- **Accessibility:** akışlar yalnızca klavyeyle tamamlanır; her alanın görünür etiketi vardır; alan
  hataları alanla ilişkilidir ve formun üstündeki özet ekran okuyucuya duyurulur, odak ilk hatalı
  alana gider; filtre düğmeleri seçili olup olmadıklarını bildirir ve sonuç sayısı duyurulur;
  aşama rozetleri metin taşır (yalnızca renk değil); silme onayı açılınca odak "Vazgeç"tedir ve
  Esc onayı kapatır; metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: contact-data` — dış markaların iletişim bilgileri ve notlar (kişisel veri;
  KVKK). VERIFY yetki ve izolasyon kriterlerinde kodu bilerek bozar (`prompts/verify.md`); her fix
  turundan sonra review; tek geçişli review yok.
- Alan sınırları (baştaki/sondaki boşluk sayılmaz): ad 1–80 · Instagram kullanıcı adı 1–30, yalnızca
  harf, rakam, nokta ve alt çizgi (baştaki `@` kabul edilir ve atılır) · e-posta geçerli bir adres,
  en fazla 254 · web sitesi `http://` ya da `https://` ile başlayan adres, en fazla 2048 · kategori
  0–40 · not 0–2000.
- Performans: 500 markalı bir şirkette liste ilk açılışta 1 saniyeden kısa sürede görünür (C-6).
  Şirket başına marka sayısına sert sınır yoktur; 500'ün üstü bu işin hedefi değildir (G-7).
- Saatler panelde Türkiye saatiyle (Europe/Istanbul) gösterilir.
- Davranışı bilerek değişen kriterler: 0009'un brief kriterleri ve 0010'un "Briefler sekmesi
  görünmez, brief istekleri dışarıdan yanıt vermez" kriteri (0010 AC-9). Bu davranışların testleri
  plan tarafından tek tek listelenir ve kaldırılan özelliği kanıtlayan teste ("brief isteği yok")
  dönüştürülür; diğer tüm mevcut testler değiştirilmeden geçer (`docs/testing.md`, korumalı testler).
- Out of scope:
  - AI ile e-posta/DM taslağı, onay, DM kopyalama (0013); Gmail bağlantısı (0014).
  - CSV ya da başka kaynaktan içe aktarma; dışa aktarma.
  - Anlaşma bedeli, ödeme, fatura (`payments-and-escrow` alanı).
  - Kanban/sürükle-bırak görünümü; sayfalama; toplu işlem (C-6).
  - Marka başına dosya/görsel; marka ile medya kütüphanesi bağlantısı.
  - Silinen markayı geri alma; çöp kutusu (C-2).
  - Yerel işletme türü şirketlere özel ekranlar (0015+).
  - Mobil uygulama; dil desteği.
  - Hesapların eski Brand/Creator rolünün ve kayıt şemalarının kaldırılması (B-022 rol kısmı, B-023;
    user-authentication alanı, kendi işinde).
- Split: proposed 0012a (marka hattı) · 0012b (brief özelliğinin kaldırılması, R-12 / AC-13); kept
  as one — Galip Badem, 2026-12-08, brief silme mekanik ve B-022/B-023 bu işe bağlı; bölmek yol
  haritasını yeniden kaydırır. Planda brief kaldırma ilk ve ayrı adımdır, review'da ayrı okunur (G-1).
- Self-critique G-1–G-7 (2026-12-08): hepsi önerildiği gibi işlendi, Galip Badem ("devam et"),
  2026-12-08.

## Acceptance criteria
- [x] AC-1 — Creator türü şirkette "Markalar" sekmesi görünür; yerel işletme türü şirkette görünmez
  ve o şirket için her marka isteği var olmayan markayla aynı yanıtı alır; markası olan şirketin türü
  yerel işletmeye çevrilip geri creator yapılınca markalar ve geçmişleri aynen durur (G-5).
- [x] AC-2 — Editör ve Yönetici yalnızca adla da, bütün alanlarla da marka ekler; başlangıç aşaması
  seçilmezse Aday olur; eklenen marka listede ve kendi sayfasında görünür ve geçmişin ilk satırı
  "Eklendi · <aşama>", ekleyen üye ve zamanla yazılır.
- [x] AC-3 — Alan sınırları: ad 1 ve 80 karakter kabul, boş ve 81 red; Instagram adı 30 kabul, 31,
  boşluklu ya da izin dışı karakterli ad red, `@lavanta` ile `lavanta` aynı kaydedilir; geçersiz
  e-posta, `http(s)://` ile başlamayan web adresi, 41 karakter kategori, 2001 karakter not ve `null`
  gönderilen her alan sabit bir sebep koduyla reddedilir.
- [x] AC-4 — Aynı şirkette aynı ad ya da aynı Instagram adı (büyük/küçük harf, Türkçe `İ/i`, boşluk
  ve `@` farkıyla) eklemede de düzenlemede de reddedilir ve ret var olan markayı gösterir; başka
  şirkette aynı marka eklenebilir; aynı anda gönderilen iki eş ekleme tek kayıt bırakır.
- [x] AC-5 — Editör ve Yönetici markanın bilgilerini düzenler; düzenleme aşamayı değiştirmez ve
  geçmişe satır eklemez.
- [x] AC-6 — Aşama her aşamadan her aşamaya (Olumsuz'dan geri dahil) değiştirilir; her değişiklik
  geçmişe kim, ne zaman, eski → yeni olarak yazılır ve en yenisi üstte gösterilir; aynı aşama
  seçilirse hiçbir şey değişmez ve geçmişe satır eklenmez.
- [x] AC-7 — Üye sayfayı açtıktan sonra başka bir üye aşamayı değiştirdiyse aşama kaydı reddedilir,
  marka değişmez ve ekran güncel aşamayı gösterir; aynı anda gönderilen iki aşama değişikliğinden
  yalnızca biri uygulanır.
- [x] AC-8 — Yalnızca Yönetici (sahip dahil) onay sorusundan sonra markayı siler; silinen markanın
  bilgileri, notu ve geçmişi kalıcı olarak gider (veritabanında satırı kalmaz); silinmiş markanın
  sayfası "Marka bulunamadı" gösterir ve o marka için açık kalmış bir düzenleme ya da aşama isteği
  aynı yanıtı alır (G-3). Editör ve İzleyici'nin silme isteği reddedilir.
- [x] AC-9 — İzleyici listeyi ve marka sayfasını görür; ekleme, düzenleme, aşama değiştirme ve silme
  istekleri reddedilir ve ekranda bu kontroller hiç yoktur. Rolü olmayan şirketin ya da başka
  şirketin markasına yapılan her istek (okuma dahil) var olmayan markayla aynı yanıtı alır; istekte
  gönderilen şirket, rol ya da sahiplik bilgisi yok sayılır.
- [x] AC-10 — Liste: aşama filtresi her aşamanın sayısını gösterir ve listeyi süzer; arama ad ve
  Instagram adında büyük/küçük harf ve Türkçe karakterden bağımsız eşleşir; sıralama en son
  değişen üstte; 500 markalı şirkette liste 1 saniyeden kısa sürede açılır.
- [x] AC-11 — Kişisel veri: markanın e-postası ve notu hiçbir log satırına ve hata yanıtına
  yazılmaz; ret mesajları bu alanların değerini içermez.
- [x] AC-12 — Ekranlar User experience'taki her durumu tasarım bağlantısındaki gibi gösterir
  (telefon genişliği dahil); gönderilirken düğmeler ikinci gönderime izin vermez; akışlar yalnızca
  klavyeyle tamamlanır ve gerçek tarayıcıda otomatik erişilebilirlik denetimi (WCAG AA, kontrast
  dahil) + ekran görüntüleriyle kanıtlanır.
- [x] AC-13 — Brief özelliği kalkar: brief istekleri yoktur, brief verisi veritabanından silinir,
  brief bayrağı açılsa bile hiçbir brief yolu çalışmaz; var olan hesaplar giriş yapar, oturum
  yanıtları değişmez ve 0008/0010/0011 testleri (plan listesindeki brief dönüşümleri dışında)
  değiştirilmeden geçer.

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 1 (Revision 1, PLAN R-10: hesap rolünün kaldırılması kapsamdan çıktı) |
| Fix rounds | 3 (review 1 → fix-1, review 2 → fix-2, verify 1 → fix-3; R-06 sınırında durdu) |
| Review findings: real / noise / deferred | 18 / 11 / 4 (B-035, B-037 ×2, B-030 genişletildi); ek: B-036 açıldı, B-019 yeniden açıldı; B-016/B-018/B-020 kapandı |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 (henüz canlıda değil) |
| Builder · Claude subagent tokens (review + verify) | Claude Code (ADR 0003 kural 7 istisnası) · ~265k review (4 tur) + ~317k verify (2 tur) |
