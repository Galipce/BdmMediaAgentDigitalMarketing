# Spec 0022 — Meta hesapları: Instagram ve Facebook sayfası bağlantısı (her şirket türü)

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0022-plan.md`
- Self-critique: done — G-1–G-8, önerilerin aynen kabulü (Galip Badem, 2026-12-18, "onaylıyorum")
- Source: ADR 0010 yol haritası madde 3 ("Facebook sayfası ve işletme hesaplarının (Badem Kahvaltı) Meta
  bağlantısı"); ürün sahibinin isteği (2026-12-18): "instagram, facebook ve google işletme hesabı".
  CLARIFY kararları S-1–S-7: Galip Badem, 2026-12-18 (önerilerin aynen kabulü — "onaylıyorum"):
  S-1 Google İşletme Profili ayrı spec (0023), Google API erişim başvurusu şimdiden; S-2 yalnızca bağlama,
  durum ve temel bilgi (yayın yok); S-3 her şirket türü en fazla bir Instagram ve bir Facebook sayfası;
  S-4 tek "Meta hesabını bağla" akışı; S-5 yalnızca Yönetici bağlar/kaldırır; S-6 ad, takipçi, bağlayan,
  zaman, durum, "Kaldır"; S-7 Meta uygulaması geliştirme modunda kalır. Badem Kahvaltı: Instagram
  `@bademkahvaltievi`, profesyonel (işletme) hesap, bir Facebook sayfasına bağlı.
- Supersedes: 0018/AC-2 (yerel işletme şirketinde Instagram bağlantısı yoktu; 0022 R-1 her şirket türüne açar —
  analiz ve öneri creator'a özel kalır, R-10)
- Revision 1 (2026-12-18, Galip Badem, "onaylıyorum"; plan 0022 plan check round 1 M-3): Supersedes satırı.
- Revision 2 (2026-12-19, Galip Badem, "onaylıyorum"; sunucu VERIFY'ı: Meta yapılandırma daraltılsa da fazla
  izin verdi, TheDidiVibe ve Badem Kahvaltı bağlanamadı; plan 0022 A-11): R-5, R-12 ve AC-5 — fazla izin
  bağlantıyı engellemez, kullanılmaz, yalnızca adı log'a yazılır; risk kabulü B-079 (B-068 yerine).
- Revision 3 (2026-12-19, Galip Badem: "şu an problem değil sonrasında responsive tasarıma uyarlarız", "bu yaşanırsa
  geri döneriz"; VERIFY round 2 L-1, L-2; R-08): AC-11'in "390 px'te tek sütun" ve tasarım karşılaştırması B-082'ye,
  Constraints'teki gerçek Meta "kopma" gözlemi B-083'e taşındı (AC-7 testlerle kanıtlı).
- Design: https://claude.ai/artifact/JMARDuFRduPsKxuvujmYQK — sürüm `1797551831-5679`, 2026-12-18, uygulamanın koyu
  temasıyla (0018 bileşenleri); artboard'lar `Main` (bağlı değil), `Connected`, `Phone` (390 px), `States`,
  `Errors` (G-1). 0019 tasarım dosyası bu hesaptan açılamadığı için yeni dosya.

## Intent
Ekip, her şirketin (creator TheDidiVibe ve yerel işletme Badem Kahvaltı) Instagram hesabını ve Facebook
sayfasını panele bağlamak istiyor; bugün yalnızca creator şirketi Instagram bağlayabiliyor (0018) ve
Facebook sayfası hiç bağlanamıyor. Bu bağlantılar yol haritasındaki içerik stüdyosu, planlı yayın ve
ölçümün temelidir. Başarı: Yönetici tek bir Meta girişiyle şirketin Instagram hesabını ve Facebook
sayfasını bağlar, kaldırır; ekip bağlantının durumunu ve temel bilgileri (ad, takipçi) görür; erişim en
az izinle alınır. Bilerek yapılmayanlar: yayın, yorum, mesaj, reklam, yerel işletme için analiz, Google
İşletme Profili (0023), Meta App Review.

## Requirements

### Bağlantı
- R-1 — Her şirketin (creator ve yerel işletme) en fazla bir Meta bağlantısı vardır; bağlantı şirkete
  aittir, bağlayan üye yalnızca kayıttır (0014/0018 kalıbı). Bir bağlantı en fazla bir Instagram hesabı
  ve en fazla bir Facebook sayfası taşır; en az biri olmalıdır.
- R-2 — Yalnızca Yönetici bağlar ve kaldırır (onayla). Bağlantı Meta'nın birleşik girişiyle tek akışta
  yapılır (ADR 0011): Yönetici Facebook ya da Instagram ile girer, Meta'nın ekranında şirketin
  Instagram hesabını ve/veya Facebook sayfasını seçer, panele döner.
- R-3 — Meta'dan birden fazla Instagram hesabı ya da birden fazla Facebook sayfası gelirse bağlantı
  sabit sebep koduyla reddedilir ve "Meta ekranında yalnızca bir hesap ve bir sayfa seçin" denir (0018
  `many_accounts` kalıbı). Hiç hesap ve sayfa gelmezse de reddedilir.
- R-3a — Bir Instagram hesabı ya da Facebook sayfası paneldeki yalnızca bir şirkete bağlanabilir; başka
  şirkete bağlı olan hesap ya da sayfa "Bu hesap başka bir şirkete bağlı" sabit sebebiyle reddedilir ve
  hangi şirket olduğu söylenmez (G-8).
- R-4 — Instagram tarafında yalnızca profesyonel hesap bağlanır (0018 R-3 aynen). Facebook sayfası
  Yönetici'nin Meta'da yönettiği bir sayfa olmalıdır.
- R-5 (Revision 2) — Panelin kullandığı izinler yalnızca okuma içindir: Instagram için 0018'dekiler, Facebook
  sayfası için sayfaları listeleme ve sayfanın temel bilgisini okuma; seçilen varlığın gerekli izni yoksa
  bağlantı reddedilir. Meta bunların dışında bir izin (yayın, yorum, mesaj, reklam ya da başka) verirse
  bağlantı kurulur: panel bu izinleri hiçbir çağrıda kullanmaz (yalnızca okuma uçları), fazla izinlerin
  yalnızca adları log'a yazılır, erişim bilgisi hiçbir zaman. Gelecekte yayın ya da yorum işi geldiğinde
  yeniden bağlama gerekmez. Saklanan erişim bilgisi kullanılmayan yetki taşıyabilir: kabul edilen risk
  (B-079, AC-10 şifreleme).
- R-6 — Bağlantının durumları: bağlı değil · bağlı (Instagram kullanıcı adı ve/veya sayfa adı, takipçi
  sayıları, bağlayan, zaman) · bağlantı koptu ("yeniden bağlayın") · erişim yakında sona eriyor (0018
  kuralı: 10 günden az; süre dolunca "koptu") (G-6). Kopma ilk kullanımda anlaşılır (0018 R-5).
- R-7 — Takipçi sayıları ve adlar bağlantı ekranı açıldığında Meta'dan okunur ve gösterilir; sayılar
  saklanmaz. Okunamazsa bağlantı bozulmaz, sayının yerinde "—" ve "Meta'ya şu an ulaşılamıyor" görünür
  (G-4).
- R-8 — Bağlantı kaldırılınca erişim bilgisi silinir; creator şirketinde 0018'in creator analizi de
  silinir (0018 R-5 aynen). Kaldırma onayı, Meta'daki erişimin Meta işletme ayarlarından ayrıca
  kaldırılacağını söyler (0018 R-4a aynen). Meta'nın istediği "veri silme talimatları" sayfası
  Facebook sayfasını da anar (G-7).

### Mevcut davranış
- R-9 — 0018'in creator Instagram bağlantısı bu bağlantıya dönüşür; mevcut bağlantı yeniden bağlamadan
  çalışmaya devam eder (Instagram tarafı, analiz ve 0019 önerileri). Facebook sayfası eklemek için
  Yönetici bir kez yeniden bağlar (G-3).
- R-10 — Creator analizi (0018) ve marka önerisi (0019) yalnızca creator şirketinde kalır; yerel işletme
  şirketi bağlantıyı görür, analiz görmez.

### Görünürlük
- R-11 — Bağlantı ekranı "Ayarlar" sekmesinde "Bağlı hesaplar" bölümüdür; Ayarlar'ı yalnızca Yönetici
  görür (0011). Editör ve İzleyici bağlantı durumunu (bağlı / bağlı değil / koptu ve hesap adı) creator
  şirketinde bugünkü gibi "Creator x Marka" sekmesinde görür; bağlantı düğmelerini görmez (G-2).
- R-12 — Hatalar sabit sebep kodu ve Türkçe mesajla: girişten vazgeçildi · profesyonel olmayan Instagram
  · birden fazla hesap ya da sayfa · hesap ya da sayfa başka şirkete bağlı · hesap ya da
  sayfa seçilmedi · gerekli izin verilmedi · Meta geçici
  hata · bağlantı koptu. Hiçbirinde yarım bağlantı kalmaz.

## User experience
- **Flow:** şirket → "Ayarlar" → "Bağlı hesaplar" → (Yönetici) "Meta hesabını bağla" → Meta'nın
  birleşik girişi (hesap ve sayfa seçimi) → panele dönüş → bağlı kartı: Instagram (kullanıcı adı,
  takipçi) ve Facebook sayfası (ad, takipçi), bağlayan, zaman → "Kaldır" (onayla).
- **States:**
  - bağlı değil (Yönetici: "Meta hesabını bağla"; diğerleri: "Yönetici bağlayabilir")
  - yönlendiriliyor
  - bağlı: yalnızca Instagram · yalnızca sayfa · ikisi birden (sayfa yoksa Yönetici'ye "Facebook
    sayfası eklemek için yeniden bağlayın")
  - sayılar okunamadı ("—" ve açıklama)
  - bağlantı koptu ("yeniden bağlayın")
  - erişim yakında sona eriyor
  - kaldırma onayı
  - hatalar (R-12), her biri kendi mesajıyla; "Girişten vazgeçildi; hiçbir şey kaydedilmedi." (0018)
- **Design reference:** Design satırındaki sürüm `1797551831-5679`.
- **Accessibility:** akış yalnızca klavyeyle tamamlanır; dönüş sonucu ve hatalar duyurulur; kaldırma
  onayı odak tuzağı ve Esc ile kapanır; 390 px'te kart tek sütun; otomatik erişilebilirlik denetimi
  ihlal göstermez.

## Constraints & out of scope
- `Sensitive area: external-accounts` — Meta erişim bilgisi, Facebook sayfası bilgisi.
  `Sensitive area: user-authentication` — OAuth üçüncü taraf girişi.
  VERIFY yetki, şirket izolasyonu, "sayılar saklanmaz", izin denetimi ve kaldırma kriterlerinde kodu
  bilerek bozar; her fix turundan sonra review.
- Mimari karar PLAN'da build'den önce: ADR 0011'e ek ya da yeni ADR (sayfa izinleri, tek yapılandırma,
  bağlantı modelinin her şirket türüne açılması).
- Meta uygulaması geliştirme modunda kalır (S-7): yalnızca uygulamada rolü olan kişilerin hesapları
  bağlanır. Badem Kahvaltı'nın sayfası ve Instagram hesabı ürün sahibinin işletme portföyünde olmalı.
  Meta yapılandırmasına sayfa izinleri insan tarafından eklenir (`.env.example` adımları).
- Testlerde gerçek Meta çağrılmaz. VERIFY'da insan sunucuda: Badem Kahvaltı (Instagram + sayfa) ve
  TheDidiVibe (mevcut bağlantı, sonra yeniden bağlama) gerçek bağlantı ve kaldırma; gerçek Meta "kopma" gözlemi
  B-083'e taşındı (Revision 3).
- Out of scope:
  - Google İşletme Profili (spec 0023; Google API erişim başvurusu ayrı insan işi).
  - Yayın, planlı gönderi, yorum ve mesaj okuma/cevaplama, reklam (ADR 0010 madde 7, 9).
  - Yerel işletme için analiz ya da istatistik geçmişi; sayıların saklanması.
  - Şirket başına birden fazla Instagram hesabı ya da sayfa.
  - Meta App Review ve canlı mod.
- Split: tek yetenek (Meta bağlantısının her şirket türüne açılması + sayfa); ~11 kriter, bölünmedi.

## Acceptance criteria
- [x] AC-1 — Yönetici, Meta girişinde bir Instagram hesabı ve bir Facebook sayfası seçince bağlantı
  kurulur; kart kullanıcı adını, sayfa adını, iki takipçi sayısını, bağlayanı ve zamanı gösterir. Yalnızca
  hesap ya da yalnızca sayfa seçilince de kurulur ve yalnızca onu gösterir.
- [x] AC-2 — Yerel işletme şirketi bağlantı kurar ve görür; Creator x Marka analizi ve marka önerisi
  yalnızca creator şirketinde görünür.
- [x] AC-3 — 0018'den kalan creator bağlantısı yeniden bağlamadan çalışır (analiz, öneri); sayfası
  yoktur ve Yönetici'ye "Facebook sayfası eklemek için yeniden bağlayın" görünür.
- [x] AC-4 — Birden fazla hesap ya da sayfa, hiç seçim, profesyonel olmayan hesap, verilmeyen izin ve
  girişten vazgeçme sabit sebep ve Türkçe mesajla reddedilir; başka şirkete bağlı hesap ya da sayfa hangi şirket
  olduğu söylenmeden reddedilir; hiçbirinde bağlantı kaydı kalmaz.
- [x] AC-5 (Revision 2) — Bağlantı gerekli okuma izinleriyle kurulur; fazladan izin (yayın, mesaj, yorum,
  reklam ya da başka) bağlantıyı engellemez; panel yalnızca okuma uçlarını çağırır; fazla izinlerin adları
  log'da görünür; erişim bilgisi log'a, hata mesajına ve tarayıcıya gitmez.
- [x] AC-6 — Takipçi sayıları ekran açılınca okunur, hiçbir yerde saklanmaz; Meta'ya ulaşılamazsa "—" ve
  açıklama görünür, bağlantı durumu değişmez.
- [x] AC-7 — Meta erişimi geri alınınca ya da süresi dolunca bağlantı ilk kullanımda "koptu" olur; süre
  dolmasına 10 günden az kalınca uyarı görünür; yeniden bağlama aynı kaydı günceller.
- [x] AC-8 — Kaldırma onayla yapılır; erişim bilgisi ve (creator'da) creator analizi silinir; onay metni
  Meta tarafındaki erişimin ayrıca kaldırılacağını söyler; veri silme sayfası Facebook sayfasını anar.
- [x] AC-9 — Yalnızca Yönetici "Ayarlar → Bağlı hesaplar"da bağlar ve kaldırır; Editör ve İzleyici
  durumu creator şirketinde "Creator x Marka"da görür, bağlama ve kaldırma istekleri reddedilir; başka şirketin bağlantısı görülmez ve kullanılmaz ("şirket yok" gibi, 0010).
- [x] AC-10 — Erişim bilgisi şifreli saklanır, log'a, hata mesajına ve tarayıcıya hiç gitmez.
- [x] AC-11 (Revision 3) — Ekran durumları bileşen testlerinde tasarımın durumlarıyla aynı; akış klavyeyle
  tamamlanır; dönüş sonucu ve hatalar duyurulur; otomatik erişilebilirlik denetimi ihlal göstermez. VERIFY'da
  insan sunucuda Badem Kahvaltı'yı gerçek Meta ile bağlar, kaldırır. (390 px ve gerçek tarayıcıda tasarım
  karşılaştırması → B-082.)

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 3 (Revision 1 Supersedes satırı; Revision 2 fazla Meta izni kabul edilir, kullanılmaz; Revision 3 390 px ve kopma gözlemi → B-082, B-083; plan amendment'ları A-1…A-13) |
| Fix rounds | 5 (review 1 → fix-1, VERIFY 1 → fix-2, sunucu VERIFY S-1 → fix-3, review 4 → fix-4, sunucu VERIFY S-2 → fix-5) |
| Review findings: real / noise / deferred | 11 / 10 / 9 (review 1, 4, 5 + VERIFY 1–2 ve sunucu gözlemleri; plan check hariç; B-075…B-083) |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 (ev sunucusunda 0022 dal derlemesi @936ce4f; log yapılandırması eksikliği 0014'ten beri vardı, fix-5'te kapandı) |
