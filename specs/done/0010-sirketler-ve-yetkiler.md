# Spec 0010 — Şirketler ve yetkiler

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0010-plan.md`
- Self-critique: done
- Source: ANALYZE 2026-11-28 — ürün yönü ADR 0002 (Galip Badem, 2026-11-28: yön B, DM elle
  gönderilir, öncelik önce thedidivibe, Gmail, Google İşletme Profili yönetimde); netleştirme
  kararları 0010 S1–S4 (tüm öneriler kabul) ve self-critique G-1–G-8 (tüm öneriler kabul), Galip
  Badem, 2026-11-28
- Design: https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm 5 (version id `1795889185-379e`),
  2026-11-28, 0008/0009 görsel diliyle

## Intent
Ürün sahibi, kendi şirketlerini (ilk olarak thedidivibe ve Badem Kahvaltı ve Gözleme Evi) 2–3 kişilik
bir ekiple tek panelden yönetmek istiyor (ADR 0002). Bugün herkes kendi kendine Brand ya da Creator
olarak kayıt oluyor ve veri kullanıcı başına ayrılıyor; bu model ekip çalışmasına ve ileride SaaS'a
uymuyor. Bu iş, sonraki her modülün (iş birliği hattı, içerik, paylaşım, şablonlar) üzerine kurulacağı
temeli getirir: bir organizasyon, onun şirketleri, şirket bazlı rollerle üyeler ve şirketler arası
kesin veri izolasyonu. Başarı: organizasyon sahibi iki şirketi panelden oluşturur, ekip üyelerini
ekleyip her şirkette ayrı rol verir; her üye yalnızca yetkili olduğu şirketleri görür ve aralarında
geçiş yapar. Bilerek yapılmayanlar: e-posta daveti, birden fazla organizasyon / SaaS kaydı,
faturalama, şirket içi içerik modülleri (0011+), şablon paylaşımı (0017).

## Requirements
- R-1 — Açık kayıt kapanır: kayıt ekranı ve kayıt isteği kaldırılır; yeni hesap yalnızca organizasyon
  sahibi tarafından açılır. Var olan giriş, oturum, yenileme, çıkış, kilit ve hız sınırı davranışı
  (0008) aynen sürer.
- R-2 — Tek organizasyon ve tek sahip vardır. İlk kurulumda bir kez çalışan bir terminal komutu
  organizasyonu (ad) ve sahibini (e-posta + şifre) oluşturur; şifre komut tarafından gizli girişle
  sorulur, ekrana, komut geçmişine ya da loglara düşmez. Organizasyon zaten varsa komut hiçbir şeyi
  değiştirmeden reddeder. Sahip değiştirilemez ve silinemez; ikinci bir sahip olamaz (G-1, G-3).
  Organizasyon adı panelin başlığında görünür ve bu işte değiştirilemez (G-6).
- R-3 — Sahip panelden şirket oluşturur: ad (zorunlu), tür (creator hesabı · yerel işletme) ve kısa
  açıklama (isteğe bağlı). Şirket adı organizasyon içinde benzersizdir (büyük/küçük harf ve baştaki/
  sondaki boşluk farkı yok sayılır). Sahip şirketin adını, türünü ve açıklamasını düzenleyebilir.
  Şirket bu işte silinmez.
- R-4 — Sahip organizasyona üye ekler: e-posta ve geçici şifre. Eklenen üye ilk girişinde, başka
  hiçbir şey yapamadan önce, kendi şifresini belirlemek zorundadır. Sahip bir üyenin organizasyon
  erişimini kaldırabilir; kaldırılan üyenin açık oturumları sona erer ve tekrar giriş yapamaz.
- R-5 — Her üyenin her şirkette en fazla bir rolü vardır: **Yönetici**, **Editör** ya da
  **İzleyici**; ya da o şirkette hiç erişimi yoktur. Sahip her şirkette her zaman Yönetici'dir ve bu
  rol değiştirilemez.
  - Yönetici: şirketteki her şeyi görür ve yapar, dışarı giden içeriği onaylar (BR-5; onay akışları
    sonraki işlerde gelir), şirkete organizasyonun mevcut üyelerini ekler, rollerini değiştirir ve
    erişimlerini kaldırır.
  - Editör: şirkette görür, oluşturur ve düzenler; onay veremez, üye yönetemez.
  - İzleyici: şirkette yalnızca görür.
  Yeni hesap açmak ve şirket oluşturmak yalnızca sahibe aittir.
- R-5a — 0008/0009 platform `admin` rolü kalkar; her şeyi okuma yetkisi yalnızca sahibe (her şirkette
  Yönetici) geçer. Admin atama komutu kaldırılır (G-2).
- R-6 — İzolasyon: üye yalnızca rolü olan şirketleri ve onların verisini görür. Erişimi olmayan bir
  şirkete ya da onun verisine yapılan her istek, var olmayan bir şirkete yapılan istekle aynı yanıtı
  alır. Rol ve şirket bilgisi yalnızca sunucu kaydından gelir; istemcinin gönderdiği rol, sahiplik ya
  da şirket üyeliği yok sayılır. Rol değişikliği ve erişim kaldırma bir sonraki istekte geçerlidir.
- R-7 — Panelde şirket seçici bulunur: üye erişebildiği şirketler arasında geçiş yapar; panel seçili
  şirketin bağlamında çalışır. Son seçilen şirket yalnızca aynı tarayıcıda hatırlanır (başka
  cihazda erişilebilen ilk şirket açılır); erişimi kalkmışsa erişilebilen ilk şirkete geçilir (G-4).
  Hiçbir şirkette rolü olmayan üye yalnızca "erişim yok" durumunu görür; Story ve Editör dahil hiçbir
  sekmeye erişemez (G-7).
- R-8 — Briefler ekranı 0011'e kadar panelden kalkar; brief verisi ve kodu silinmez, brief uçları
  dışarıdan erişilemez hale gelir. Story ve Editör sekmeleri bugünkü gibi kalır.
- R-9 — Geçiş: var olan hesaplar silinmez; organizasyona üye olarak bağlanır, hiçbir şirkette rolleri
  olmaz. Brand/Creator rolünün yetki anlamı kalkar.
- R-10 — Her ret sabit bir sebep kodu ve Türkçe bir mesajla döner; `null` gönderilen alan geçersiz
  sayılır (0009 R-9 kuralı).

## User experience
- **Flow (sahip):**
  1. Giriş → şirket yoksa "İlk şirketini oluştur" boş durumu → şirket formu → şirket seçili panel.
  2. Ayarlar → Şirketler: liste (ad, tür, üye sayısı) → "Yeni şirket" / "Düzenle".
  3. Ayarlar → Üyeler: organizasyon üyeleri ve her şirketteki rolleri → "Üye ekle" (e-posta, geçici
     şifre, isteğe bağlı şirket rolleri) → "Rolü değiştir" / "Şirketten çıkar" / "Organizasyondan
     kaldır" (onay sorusuyla).
- **Flow (Yönetici):** şirketin Üyeler ekranı → organizasyonun mevcut üyelerinden birini rolüyle ekle,
  rol değiştir, şirketten çıkar.
- **Flow (yeni üye):** giriş (geçici şifre) → "Şifreni belirle" (yeni şifre iki kez) → panel → şirket
  seçici.
- **States:** şirket seçici (tek şirket · çok şirket · erişim yok) · şirket listesi (dolu · boş ·
  yükleniyor · sunucuya ulaşılamıyor) · şirket formu (boş · alan hatası · ad zaten var ·
  gönderiliyor) · üye listesi (dolu · yalnızca sahip · yükleniyor) · üye formu (alan hatası · e-posta
  zaten kayıtlı · gönderiliyor) · rol işlemi (gönderiliyor · reddedildi) · ilk giriş şifre ekranı
  (boş · şifre kurala uymuyor · şifreler eşleşmiyor · gönderiliyor) · yetkisiz ekran (Editör/İzleyici
  ayarlara girmeye çalışır: "bulunamadı" ile aynı görünüm).
- **Design reference:** https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm 5 (version id
  `1795889185-379e`), 2026-11-28. Durum başına bir çalışma alanı: panel (şirket seçici açık, tek
  şirket, erişim yok, bulunamadı/yetkisiz), ilk giriş parolası (boş, kurala uymuyor, eşleşmiyor,
  gönderiliyor), şirketler (liste, ilk şirket, yükleniyor, sunucuya ulaşılamıyor), şirket formu (boş,
  alan hataları, ad zaten var, gönderiliyor), üyeler (sahip görünümü, yalnızca sahip, yükleniyor,
  Yönetici görünümü, rol işlemi reddedildi, kaldırma onayı), üye formu (boş, alan hataları, e-posta
  kayıtlı, gönderiliyor), telefon genişliği. Bu sürümden sonraki tasarım değişikliği bir spec
  değişikliğidir (R-08).
- **Accessibility:** tüm akışlar yalnızca klavyeyle tamamlanır; şirket seçici erişilebilir bir
  seçim listesidir ve seçili şirketi duyurur; her alanın görünür etiketi var; hata mesajları alanla
  ilişkilendirilir; rol rozetleri metin taşır; metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: user-authentication` — kayıt kapanışı, geçici şifre, ilk giriş şifre değişimi,
  erişim kaldırmada oturum sonlandırma. VERIFY her yetki kriteri için kodu bilerek bozar
  (`prompts/verify.md`).
- Geçici şifre ve yeni şifre 0008'in şifre kurallarına uyar; geçici şifre hiçbir yanıtta, logda ya da
  ekranda (girildiği alan dışında) tekrar gösterilmez.
- Davranışı bilerek değişen 0008/0009 kriterleri: açık kayıt (0008), Brand/Creator rol yetkileri ve
  brief ekranı (0009). Bu kriterlerin testleri silinmez; plan her birini tek tek listeler ve yeni
  davranışı kanıtlayan teste dönüştürür (`docs/testing.md`, korumalı testler). Diğer tüm mevcut
  testler değiştirilmeden geçer; yalnızca kullanıcıyı kayıt ucuyla oluşturan testlerde (plan R-2
  listesi) kullanıcı oluşturma kurulumu bir test yardımcısına taşınır, tek bir assert değişmez ya da
  silinmez (plan 0010 R-2; Galip Badem, 2026-12-01).
- Out of scope:
  - E-posta ile davet ve şifre sıfırlama (Gmail bağlantısı 0012'den sonra).
  - Birden fazla organizasyon, organizasyonlar arası geçiş, SaaS kaydı, faturalama.
  - Şirket silme / arşivleme, sahipliği devretme.
  - Şirketler arası şablon paylaşımı (0017); onay akışları (0011+); iş birliği hattı (0011).
  - Denetim kaydı (kim neyi değiştirdi) → sonraki spec.
  - Mobil; dil desteği.
- Split: proposed 0010a (organizasyon, şirketler, şirket seçici, kayıt kapanışı) · 0010b (üyeler,
  roller, ilk giriş şifresi); kept as one — Galip Badem, 2026-11-28, şirketsiz rol ve rolsüz şirket
  tek başına iş değeri taşımaz (G-8).
- Alan sınırları (G-5): şirket adı 1–80, açıklama 0–500 karakter (baştaki/sondaki boşluk sayılmaz).

## Acceptance criteria
- [x] AC-1 — Kayıt kapalı: kayıt ekranı ve kayıt isteği hiçbir yoldan hesap oluşturmaz; giriş,
  yenileme, çıkış, kilit ve hız sınırı 0008'deki gibi çalışır.
- [x] AC-2 — Kurulum komutu boş sistemde organizasyonu (ad) ve tek sahibi oluşturur; şifre çıktıda
  ve loglarda görünmez; ikinci çalıştırma sabit bir sebep koduyla reddedilir ve hiçbir kayıt
  değişmez. Organizasyon adı panel başlığında görünür.
- [x] AC-3 — Sahip şirket oluşturur ve düzenler; ad 1 ve 80 karakter kabul, boş ve 81 karakter red;
  açıklama 0–500 karakter, 501 red; aynı ad (büyük/küçük harf ve boşluk farkıyla) red. Sahip
  olmayan herkesin şirket oluşturma/düzenleme isteği reddedilir.
- [x] AC-4 — Sahip üye ekler; aynı e-posta ikinci kez eklenemez; şifre kuralına uymayan geçici şifre
  reddedilir. Yeni üye geçici şifreyle girer ve şifresini belirlemeden hiçbir şirket verisine ya da
  ayara erişemez; yeni şifreyle sonraki girişler doğrudan panele açılır. Geçici şifre hiçbir yanıtta
  görünmez.
- [x] AC-5 — Roller: Yönetici şirkete organizasyon üyesi ekler, rol değiştirir, şirketten çıkarır;
  Editör ve İzleyici bunları yapamaz; İzleyici hiçbir değiştirme isteği yapamaz; kimse sahibin
  rolünü değiştiremez ya da onu çıkaramaz; Yönetici yeni hesap açamaz, şirket oluşturamaz. Her ret
  sabit bir sebep koduyla döner.
- [x] AC-6 — İzolasyon: A şirketinde rolü olup B'de olmayan üye, B'yi ve verisini hiçbir istekle
  göremez ve değiştiremez; yanıt var olmayan bir şirketle aynıdır (durum kodu, sebep kodu, mesaj).
  İstekte gönderilen rol, şirket ya da sahiplik bilgisi yok sayılır.
- [x] AC-7 — Rol değişikliği ve şirketten çıkarma, üyenin bir sonraki isteğinde geçerlidir;
  organizasyondan kaldırılan üyenin açık oturumları sona erer ve giriş yapamaz.
- [x] AC-8 — Şirket seçici yalnızca erişilebilir şirketleri listeler; geçiş paneli seçili şirkete
  taşır; son seçim aynı tarayıcıda hatırlanır; erişimi kalkan şirket hatırlanmışsa erişilebilen ilk
  şirket açılır; hiçbir şirkette rolü olmayan üye "erişim yok" durumunu görür.
- [x] AC-9 — Briefler sekmesi panelde görünmez ve brief istekleri dışarıdan yanıt vermez; brief
  kayıtları veritabanında korunur. Story ve Editör sekmeleri önceki gibi çalışır.
- [x] AC-10 — Geçiş: var olan hesaplar giriş yapabilir, organizasyon üyesidir ve hiçbir şirkette rolü
  yoktur; yalnızca "erişim yok" durumunu görür, Story ve Editör dahil hiçbir sekmeye erişemez.
  Platform `admin` rolü ve admin atama komutu yoktur; sahip her şirketin tüm verisini okur.
- [x] AC-11 — Ekranlar User experience'taki her durumu tasarım bağlantısındaki gibi gösterir; işlem
  gönderiliyorken düğme ikinci gönderime izin vermez; akışlar yalnızca klavyeyle tamamlanır ve
  otomatik erişilebilirlik denetimi (WCAG AA) + ekran görüntüleriyle kanıtlanır.
- [x] AC-12 — `null` gönderilen her alan sabit bir sebep koduyla reddedilir; değişmesi planda
  listelenen 0008/0009 testleri dışındaki tüm mevcut testler değiştirilmeden geçer.

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 1 (BUILD başında test kurulumu notu, plan R-2; Galip Badem, 2026-12-01) |
| Fix rounds | 3 (fix-1…fix-3; review round 1–4, verify round 1; R-06 tetiklenmedi) |
| Review findings: real / noise / deferred | 23 / 7 / 8 (B-024…B-031) |
| Regressions introduced | 0 (round 2 L-E ve round 3 L-2: fix-1 ile eklenen organizasyon görünümünde eksik tazeleme; önceden çalışan davranış bozulmadı) |
| Bugs escaped to production | 0 (henüz canlıda değil) |
