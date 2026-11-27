# Spec 0009 — Kalıcı briefler

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0009-plan.md`
- Self-critique: done
- Source: ANALYZE 2026-11-23 — niyet ve netleştirme kararları 0009 S1–S7 (tüm öneriler kabul) ve self-critique G-1–G-9 (tüm öneriler kabul), Galip Badem, 2026-11-23; spec ve tasarım sürüm 5 onayı, Galip Badem, 2026-11-23
- Design: https://claude.ai/artifact/6P2Fdexpz6Sn2pXr5bbwCM — sürüm 5 (version id `1795428929-d6ca`), 2026-11-23, ui-ux-pro-max kurallarıyla (arama betiği Python olmadığı için çalışmadı; kontrol listesi elle uygulandı), 0008 görsel diliyle

## Intent
Bugün Briefler sekmesi bir demodur: üç sabit örnek brief tarayıcı belleğinde durur, sayfa
yenilenince her şey sıfırlanır ve her işlem sabit bir "brand-bdm" kimliğiyle yapılır. Ürün sahibi,
0008'de gelen hesapların üzerine gerçek bir iş birliği akışı istiyor: marka kendi briefini oluşturup
yayınlar, creator açık briefleri görüp başvurur, marka başvuranlardan birini atar, creator teslim
eder, marka onaylar ve tamamlar. Her adım kalıcıdır, işlemi yapan hesaba bağlıdır ve 0006'daki geçiş
kuralları sunucuda uygulanır. Başarı: veri oturumlar ve tarayıcılar arasında korunur, hiçbir marka
hiçbir yoldan başka bir markanın briefini ya da başvuranlarını göremez. Bilerek yapılmayanlar: gerçek
ödeme/escrow, kampanya yönetimi, mesajlaşma, dosya yükleme, mobil, TR/EN dil desteği (0011).

## Requirements
- R-1 — `brand` rolündeki kullanıcı başlık, açıklama, kategori, bütçe, son teslim tarihi ve
  yönergelerle bir brief oluşturur ve onu "taslak" olarak kaydeder ya da doğrudan yayınlar. Brief,
  onu oluşturan markaya aittir; sahiplik istemcinin söylediğinden değil, oturumdaki hesaptan gelir.
- R-2 — Brief yalnızca taslak durumundayken ve yalnızca sahibi marka tarafından düzenlenebilir.
  Yayınlandıktan sonra içerik alanları değişmez; yalnızca durum geçişleri yapılır. Brief silinmez;
  vazgeçmek için iptal edilir.
- R-3 — Taslak yayınlanırken alan kuralları (son teslim tarihi dahil) yeniden denetlenir; kuralı
  artık sağlamayan bir taslak yayınlanamaz.
- R-4 — Görünürlük: marka yalnızca kendi briefleri (taslaklar dahil) ile kendi briefleri için gelen
  başvuruları görür. Creator yayındaki tüm briefleri ve kendisine atanmış briefleri görür; başka
  creator'ların başvurularını, taslakları ve başkasına atanmış briefleri göremez. Creator kendisine
  atanmış bir briefi atandığı andan itibaren sonraki tüm durumlarda (atamadan sonra iptal dahil)
  görür. Admin tüm briefleri ve başvuruları okuyabilir. Görme yetkisi olmayan bir briefe yapılan her istek, var olmayan bir
  briefe yapılan istekle aynı yanıtı alır.
- R-5 — Creator yayındaki bir briefe başvurur. Bir creator bir briefe en fazla bir etkin başvuru
  yapabilir; brief atanana kadar başvurusunu geri çekebilir ve geri çektikten sonra yeniden
  başvurabilir. Yayında olmayan ya da son teslim tarihi geçmiş bir briefe başvurulamaz. Son teslim
  tarihi geçmiş olsa da atama, teslim ve onay yapılabilir; brief kendiliğinden kapanmaz.
- R-6 — Sahibi marka, yalnızca o briefe etkin başvurusu olan creator'lardan birini atar. Atamadan
  sonra brief açık listeden çıkar; diğer başvuranlar briefin detayını artık göremez.
- R-6a — Creator kendi başvurularını, brief başlığı ve sonucuyla görür: beklemede · seçildi ·
  seçilmedi · brief iptal edildi · geri çekildi. Açık listeden çıkmış bir briefin detayı yalnızca
  atanmış creator'a görünür.
- R-7 — Teslim, onay, revizyon, tamamlama ve iptal 0006'nın kurallarıyla aynen çalışır ve sunucuda
  uygulanır; her sonuç kalıcıdır. Ret durumunda brief hiçbir alanıyla değişmez.
- R-8 — Aynı brief üzerinde birbiriyle çelişen iki işlem aynı anda gelirse ilk işlenen geçerli olur;
  ikincisi briefin güncel durumuna göre değerlendirilir ve kurala aykırıysa reddedilir. Hiçbir zaman
  iki işlemin yarısı birden uygulanmış bir brief oluşmaz.
- R-9 — Her ret sabit bir sebep kodu ve Türkçe bir mesajla döner. Brief işlemlerinde `null` olarak
  gönderilen bir alan geçersiz sayılır ve sabit bir sebep koduyla reddedilir (B-004 kararı); boş metin
  0006'daki gibi "verilmemiş" sayılır.
- R-10 — Kimlik gösterimi: creator'a markanın kimliği (e-postası dahil) hiçbir yerde gösterilmez.
  Marka, kendi briefine başvuran creator'ın e-postasını görür; başvuru ekranı bunu başvurudan önce
  açıkça söyler. Başvurmamış bir creator'ın kimliği hiçbir markaya görünmez.
- R-11 — Admin brief oluşturamaz; 0006'daki geçiş yetkisini korur. Admin için yeni ekran yoktur.
- R-12 — Panelde demo veri bulunmaz; brief listesi yalnızca gerçek kayıtlardan oluşur. Panelde tek
  bir sekme gezinmesi bulunur (B-013).

## User experience
- **Flow (marka):**
  1. Briefler sekmesi → kendi briefleri, durum filtresiyle, son güncellenme zamanına göre yeniden
     eskiye.
  2. "Yeni Brief" → form → "Taslak kaydet" ya da "Yayınla" → liste.
  3. Taslak brief → "Düzenle" / "Yayınla" / "İptal et".
  4. Yayındaki brief → detay → başvuranlar listesi → bir creator için "Ata".
  5. Teslim edilmiş brief → teslimat linki → "Onayla" ya da "Revizyon iste"; onaylanmış brief →
     "Tamamla". Teslimat öncesi her durumda "İptal et".
- **Flow (creator):**
  1. Briefler sekmesi → "Açık briefler" ve "Başvurularım / İşlerim" görünümleri.
  2. Açık brief → detay → e-postasının markaya görüneceği bilgisi → "Başvur"; başvurmuşsa
     "Başvuruyu geri çek".
  3. Atanmış brief → teslimat linki formu → "Teslim et"; revizyon istenmişse yeniden teslim.
- **States (her liste ve detay ekranı):** boş (rol ve filtreye özgü metin ve sonraki adım) ·
  yükleniyor · liste/detay başarılı · işlem gönderiliyor (ilgili düğme devre dışı, ikinci gönderime
  izin yok) · alan hatası (alanın yanında, sebebiyle) · işlem reddedildi (sebep mesajı) · brief bu
  arada değişti (bilgi ve güncel hali) · bulunamadı / yetkisiz (aynı görünüm) · sunucuya ulaşılamıyor
  (girilen bilgiler korunur, "Tekrar dene").
- **Design reference:** https://claude.ai/artifact/6P2Fdexpz6Sn2pXr5bbwCM — sürüm 5 (version id
  `1795428929-d6ca`), 2026-11-23. Durum başına bir çalışma alanı: marka listesi (dolu, boş,
  yükleniyor, sunucuya ulaşılamıyor), brief formu (boş, alan hataları, gönderiliyor), marka detayı
  (başvuranlar, başvuru yok, teslimat inceleme, işlem gönderiliyor, işlem reddedildi), creator (açık
  briefler, başvurularım ve işlerim, açık brief yok, başvuru ve e-posta bilgisi, başvurdu, teslim ve
  geçersiz link, brief bu arada değişti), bulunamadı/yetkisiz, telefon genişliği. Bu sürümden sonraki
  tasarım değişikliği bir spec değişikliğidir (R-08).
- **Accessibility:** tüm akışlar yalnızca klavyeyle tamamlanır; her alanın görünür etiketi var; hata
  ve durum mesajları ilgili alanla ilişkilendirilir ve ekran okuyucuya duyurulur; durum rozetleri
  yalnızca renge dayanmaz (metin taşır); metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: payments-and-escrow` (`docs/domain.md`) — bütçe ve onay geçişleri. One-pass review
  uygulanmaz; VERIFY her yetki, para ve eşzamanlılık kriteri için kodu bilerek bozar
  (`prompts/verify.md`).
- Alan kuralları:
  - Başlık 3–120, açıklama 10–5000 karakter (baştaki/sondaki boşluk sayılmaz).
  - Kategori 0002'deki listeden biri.
  - Bütçe kuruş cinsinden tam sayı, 100 (1 TL) ile 1.000.000.000 (10.000.000 TL) arası, sınırlar dahil.
  - Son teslim tarihi en erken kayıt/yayın anından 24 saat sonra, en geç 365 gün sonra. Form tarih ve
    saati tarayıcının yerel saatiyle alır ve gösterir; kurallar mutlak zaman anı üzerinden hesaplanır.
  - Yönergeler 0–10 madde, her madde 1–300 karakter.
- Kimlik ve rol yalnızca sunucu kaydından gelir (0008 R-7); istemcinin gönderdiği marka kimliği,
  sahiplik ya da durum bilgisi yok sayılır.
- Süreye bağlı kurallar (son teslim tarihi sınırları) zaman kaydırılarak doğrulanır; testler gerçek
  süre beklemez.
- Mevcut testler (`packages/shared`, `services/ai-engine`, `services/api`) değiştirilmeden geçer;
  0006'nın davranışı korunur.
- Bütçe ve escrow simüledir: onay ya da tamamlama hiçbir para hareketi yapmaz.
- Out of scope:
  - Gerçek ödeme, escrow, fatura → sonraki spec.
  - Kampanya kavramı ve kampanya yönetimi; brief kendi başına durur → sonraki spec.
  - Birden fazla creator'a atama, teklif/pazarlık, mesajlaşma, bildirim (e-posta, anlık).
  - Teslimat için dosya yükleme; teslimat yalnızca link (0006).
  - Brief arama, sayfalama, liste üst sınırı (ölçüm gelince ayrı iş); liste durum filtresiyle sınırlı.
  - Son teslim tarihi geçince otomatik kapanma.
  - Kullanıcı adı / profil (marka adı, creator adı) → sonraki spec.
  - Mobil (ertelendi); admin ekranı.
  - Story ve Editör sekmelerinin bağlanması → 0010; dil desteği → 0011.
- Split: proposed 0009 (kalıcı brief yönetimi) · ayrı bir spec (başvuru, atama, teslim zinciri); kept
  as one — Galip Badem, 2026-11-23, başvuru→atama→teslim tek zincir, ilk yarı tek başına iş değeri
  taşımaz; bölmek değişmez 0008 spec'inin 0010/0011 atıflarını kaydırır.

## Acceptance criteria
- [x] AC-1 — Marka geçerli alanlarla taslak kaydeder ve yayınlar; brief sayfa yenilendikten,
  çıkış-giriş yapıldıktan ve başka bir tarayıcıdan girildikten sonra aynı alanlar ve durumla görünür.
  Brief'in sahibi oturumdaki markadır; istekte gönderilen başka bir marka kimliği yok sayılır.
- [x] AC-2 — Alan sınırları: bütçe 100 ve 1.000.000.000 kabul, 99, 1.000.000.001, 0, negatif ve kesirli
  red; son teslim tarihi tam 24 saat sonrası ve tam 365 gün sonrası kabul, bir dakika eksiği/fazlası
  red; yönerge 10 madde kabul, 11 madde red; başlık 2 ve 121 karakter red. Her ret alanı ve sebebi
  sabit bir kodla söyler, brief oluşmaz/değişmez.
- [x] AC-3 — Taslak yalnızca sahibi marka tarafından düzenlenir; yayındaki ya da sonraki bir
  durumdaki briefin içerik alanlarını değiştirme isteği reddedilir ve brief değişmez. Son teslim
  tarihi artık kuralı sağlamayan bir taslağın yayınlanması reddedilir.
- [x] AC-4 — İzolasyon: marka B, marka A'nın briefini (taslak ya da yayında), başvuranlarını ve
  geçişlerini hiçbir istekle göremez ya da değiştiremez; yanıt var olmayan bir brief kimliğiyle aynıdır
  (durum kodu, sebep kodu, mesaj). Creator taslakları ve başkasına atanmış briefleri göremez, başka
  creator'ların başvurularını göremez; creator hiçbir yanıtta markanın e-postasını görmez. Marka
  yalnızca kendi briefine başvuran creator'ların e-postasını görür. Admin tümünü okuyabilir, brief
  oluşturamaz.
- [x] AC-5 — Rol: creator brief oluşturamaz, düzenleyemez, atayamaz, onaylayamaz; marka başvuramaz ve
  teslim edemez. Her ret sabit bir sebep koduyla döner.
- [x] AC-6 — Başvuru: creator yayındaki briefe başvurur; aynı briefe ikinci etkin başvuru reddedilir;
  atamadan önce geri çekip yeniden başvurabilir; taslak, atanmış, iptal ya da sonraki durumdaki briefe
  ve son teslim tarihi geçmiş briefe başvuru ile atanmış briefte geri çekme reddedilir. Son teslim
  tarihi geçmiş briefte atama, teslim ve onay kabul edilir.
- [x] AC-7 — Atama: marka yalnızca etkin başvurusu olan creator'ı atayabilir; başvurusu olmayan ya da
  geri çekmiş bir creator'ın atanması reddedilir. Atamadan sonra brief açık listeden çıkar; diğer
  başvuranlar başvurularını "seçilmedi" olarak görür ve brief detayını göremez; atanmış creator briefi
  sonraki tüm durumlarda görür. İptal edilen bir briefin başvuranları "brief iptal edildi" görür.
- [x] AC-8 — Yaşam döngüsü uçtan uca kalıcıdır: yayın → başvuru → atama → teslim → revizyon →
  yeniden teslim → onay → tamamlama, ve teslimat öncesi iptal; her adımın sonucu yenilemeden sonra
  korunur. 0006'nın kuralları (CB-1…CB-5) sunucuda aynı sebep kodlarıyla uygulanır.
- [x] AC-9 — Eşzamanlılık: aynı brief üzerinde aynı anda gönderilen çelişen işlem çiftleri (iptal ↔
  teslim, onay ↔ revizyon, iki farklı creator'ın ataması) sonunda yalnızca birinin sonucunu taşır;
  diğeri sabit bir sebep koduyla reddedilir; brief'te iki işlemin karışımı hiçbir zaman oluşmaz.
- [x] AC-10 — Brief işlemlerinde `null` gönderilen her alan sabit bir sebep koduyla reddedilir ve brief
  değişmez; boş metin "verilmemiş" sayılır (B-004).
- [x] AC-11 — Ekranlar User experience'taki her durumu tasarım bağlantısındaki gibi gösterir; işlem
  gönderiliyorken düğme ikinci gönderime izin vermez; "brief bu arada değişti" durumu güncel hali
  gösterir (ekran görüntüleri, SHIP'te).
- [x] AC-12 — Marka ve creator akışları yalnızca klavyeyle tamamlanır; etiketler, mesaj-alan ilişkisi,
  ekran okuyucu duyuruları ve WCAG AA kontrastı otomatik erişilebilirlik denetimi + ekran görüntüsüyle
  kanıtlanır.
- [x] AC-13 — Panelde demo brief yoktur: yeni bir markanın ilk girişinde boş durum görünür. Panelde
  tek bir sekme gezinmesi vardır (B-013). Mevcut testlerin tamamı değiştirilmeden geçer.

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 0 (spec onaydan sonra değişmedi; sapmalar planda A-1…A-6 olarak kayıtlı) |
| Fix rounds | 3 (fix-1…fix-3; review round 1–5, verify round 1; A-4…A-6 fix-3 içinde CI eşzamanlılık testi altyapısı) |
| Review findings: real / noise / deferred | 16 / 6 / 6 (B-016, B-017, B-018, B-019, B-020, B-021) |
| Regressions introduced | 1 (review round 3 L-1, fix-2 kaynaklı; ship öncesi yakalandı) |
| Bugs escaped to production | 0 (henüz canlıda değil) |
