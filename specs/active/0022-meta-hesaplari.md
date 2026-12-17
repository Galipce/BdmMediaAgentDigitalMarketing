# Spec 0022 — Meta hesapları: Instagram ve Facebook sayfası bağlantısı (her şirket türü)

- Status: Draft
- Mode: lite
- Plan: `specs/plans/0022-plan.md`
- Self-critique: pending (G-1–G-8 insan onayı)
- Source: ADR 0010 yol haritası madde 3 ("Facebook sayfası ve işletme hesaplarının (Badem Kahvaltı) Meta
  bağlantısı"); ürün sahibinin isteği (2026-12-18): "instagram, facebook ve google işletme hesabı".
  CLARIFY kararları S-1–S-7: Galip Badem, 2026-12-18 (önerilerin aynen kabulü — "onaylıyorum"):
  S-1 Google İşletme Profili ayrı spec (0023), Google API erişim başvurusu şimdiden; S-2 yalnızca bağlama,
  durum ve temel bilgi (yayın yok); S-3 her şirket türü en fazla bir Instagram ve bir Facebook sayfası;
  S-4 tek "Meta hesabını bağla" akışı; S-5 yalnızca Yönetici bağlar/kaldırır; S-6 ad, takipçi, bağlayan,
  zaman, durum, "Kaldır"; S-7 Meta uygulaması geliştirme modunda kalır. Badem Kahvaltı: Instagram
  `@bademkahvaltievi`, profesyonel (işletme) hesap, bir Facebook sayfasına bağlı.
- Design: [NEEDS CLARIFICATION: tasarım bağlantısı — 0017/0018 gibi claude.ai artifact'inde sabit bir sürüm (G-1)]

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
- R-4 — Instagram tarafında yalnızca profesyonel hesap bağlanır (0018 R-3 aynen). Facebook sayfası
  Yönetici'nin Meta'da yönettiği bir sayfa olmalıdır.
- R-5 — İstenen izinler yalnızca okuma içindir: Instagram için 0018'dekiler, Facebook sayfası için
  sayfaları listeleme ve sayfanın temel bilgisini okuma. Yayın, yorum, mesaj ve reklam izinleri
  istenmez; Meta bunlardan birini verirse saklanmaz ve kullanılmaz [ADR 0011 madde 1; B-068 ile ilişki
  G-5].
- R-6 — Bağlantının durumları: bağlı değil · bağlı (Instagram kullanıcı adı ve/veya sayfa adı, takipçi
  sayıları, bağlayan, zaman) · bağlantı koptu ("yeniden bağlayın") · erişim yakında sona eriyor (0018
  kuralı: 10 günden az). Kopma ilk kullanımda anlaşılır (0018 R-5).
- R-7 — Takipçi sayıları ve adlar bağlantı ekranı açıldığında Meta'dan okunur ve gösterilir; sayılar
  saklanmaz. Okunamazsa bağlantı bozulmaz, sayının yerinde "—" ve "Meta'ya şu an ulaşılamıyor" görünür
  [G-4].
- R-8 — Bağlantı kaldırılınca erişim bilgisi silinir; creator şirketinde 0018'in creator analizi de
  silinir (0018 R-5 aynen). Kaldırma onayı, Meta'daki erişimin Meta işletme ayarlarından ayrıca
  kaldırılacağını söyler (0018 R-4a aynen).

### Mevcut davranış
- R-9 — 0018'in creator Instagram bağlantısı bu bağlantıya dönüşür; mevcut bağlantı yeniden bağlamadan
  çalışmaya devam eder (Instagram tarafı, analiz ve 0019 önerileri). Facebook sayfası eklemek için
  Yönetici bir kez yeniden bağlar [G-3].
- R-10 — Creator analizi (0018) ve marka önerisi (0019) yalnızca creator şirketinde kalır; yerel işletme
  şirketi bağlantıyı görür, analiz görmez.

### Görünürlük
- R-11 — Bağlantı ekranını şirketteki her rol görür; Editör ve İzleyici bağlantı düğmelerini görmez,
  "Yönetici bağlayabilir" açıklamasını görür [yer G-2].
- R-12 — Hatalar sabit sebep kodu ve Türkçe mesajla: girişten vazgeçildi · profesyonel olmayan Instagram
  · birden fazla hesap ya da sayfa · hesap ya da sayfa seçilmedi · gerekli izin verilmedi · Meta geçici
  hata · bağlantı koptu. Hiçbirinde yarım bağlantı kalmaz.

## User experience
- **Flow:** şirket → [G-2: "Ayarlar" → "Bağlı hesaplar"] → (Yönetici) "Meta hesabını bağla" → Meta'nın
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
- **Design reference:** [NEEDS CLARIFICATION: tasarım bağlantısı ve sürümü (G-1)]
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
  TheDidiVibe (mevcut bağlantı, sonra yeniden bağlama) gerçek bağlantı, kaldırma, kopma.
- Out of scope:
  - Google İşletme Profili (spec 0023; Google API erişim başvurusu ayrı insan işi).
  - Yayın, planlı gönderi, yorum ve mesaj okuma/cevaplama, reklam (ADR 0010 madde 7, 9).
  - Yerel işletme için analiz ya da istatistik geçmişi; sayıların saklanması.
  - Şirket başına birden fazla Instagram hesabı ya da sayfa.
  - Meta App Review ve canlı mod.
- Split: tek yetenek (Meta bağlantısının her şirket türüne açılması + sayfa); ~11 kriter, bölünmedi.

## Acceptance criteria
- [ ] AC-1 — Yönetici, Meta girişinde bir Instagram hesabı ve bir Facebook sayfası seçince bağlantı
  kurulur; kart kullanıcı adını, sayfa adını, iki takipçi sayısını, bağlayanı ve zamanı gösterir. Yalnızca
  hesap ya da yalnızca sayfa seçilince de kurulur ve yalnızca onu gösterir.
- [ ] AC-2 — Yerel işletme şirketi bağlantı kurar ve görür; Creator x Marka analizi ve marka önerisi
  yalnızca creator şirketinde görünür.
- [ ] AC-3 — 0018'den kalan creator bağlantısı yeniden bağlamadan çalışır (analiz, öneri); sayfası
  yoktur ve Yönetici'ye "Facebook sayfası eklemek için yeniden bağlayın" görünür.
- [ ] AC-4 — Birden fazla hesap ya da sayfa, hiç seçim, profesyonel olmayan hesap, verilmeyen izin ve
  girişten vazgeçme sabit sebep ve Türkçe mesajla reddedilir; hiçbirinde bağlantı kaydı kalmaz.
- [ ] AC-5 — Bağlantı yalnızca okuma izinleriyle kurulur; fazladan izin (yayın, mesaj, yorum, reklam)
  saklanan bilgiye ve kullanıma girmez [G-5].
- [ ] AC-6 — Takipçi sayıları ekran açılınca okunur, hiçbir yerde saklanmaz; Meta'ya ulaşılamazsa "—" ve
  açıklama görünür, bağlantı durumu değişmez.
- [ ] AC-7 — Meta erişimi geri alınınca bağlantı ilk kullanımda "koptu" olur; yeniden bağlama aynı
  kaydı günceller.
- [ ] AC-8 — Kaldırma onayla yapılır; erişim bilgisi ve (creator'da) creator analizi silinir; onay metni
  Meta tarafındaki erişimin ayrıca kaldırılacağını söyler.
- [ ] AC-9 — Yalnızca Yönetici bağlar ve kaldırır; Editör ve İzleyici durumu görür, düğmeleri görmez ve
  istekleri reddedilir; başka şirketin bağlantısı görülmez ve kullanılmaz ("şirket yok" gibi, 0010).
- [ ] AC-10 — Erişim bilgisi şifreli saklanır, log'a, hata mesajına ve tarayıcıya hiç gitmez.
- [ ] AC-11 — Ekran durumları tasarımdaki gibi; akış klavyeyle tamamlanır; dönüş sonucu ve hatalar
  duyurulur; 390 px'te tek sütun; otomatik erişilebilirlik denetimi ihlal göstermez. VERIFY'da insan
  sunucuda Badem Kahvaltı'yı gerçek Meta ile bağlar, kaldırır.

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
