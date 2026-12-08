# Spec 0011 — Üye eklerken şirket başına rol (mini)

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0011-plan.md`
- Self-critique: done
- Source: B-024 (spec 0010 review L-5, verify F-6). ANALYZE 2026-12-08 kararları 1–7, Galip Badem,
  2026-12-08 (önerilerin hepsi kabul): 0011 = B-024 mini-spec'i; 0012 = marka hattı; 0013 = AI
  e-posta/DM taslağı, onay ve DM kopyalama (ayrıntı aşağıda, Out of scope).
- Design: https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm `1796726404-0bda`, 2026-12-08,
  artboard `MemberForm` (durumlar: empty · errors · taken · submitting)
- Supersedes: — (0010 hiçbir kriterde tek rolü şart koşmadı; form spec 0010 R-4 / UX "isteğe bağlı
  şirket rolleri"nin eksik kalan kısmıdır)

## Intent
Sahip yeni bir ekip üyesi açarken bugün yalnızca o an seçili şirket için tek bir rol verebiliyor;
diğer şirketlerdeki rolleri üyeyi ekledikten sonra tek tek vermek zorunda kalıyor. Bu iş, formu
tasarımdaki hâline getirir: hesap açılırken organizasyonun her şirketi için ayrı rol seçilir, hata
olduğunda formun üstünde bir özet görünür ve geçici parolanın kişiye nasıl iletileceği formda
anlatılır. Sunucunun yetki kuralları değişmez; ADR 0003 düzeninin ilk Antigravity build'idir.

## Changed behavior
- [x] CB-1 — Üye ekle formu "Şirket rolleri (isteğe bağlı, sonra da verilebilir)" başlıklı bir
  grupta organizasyonun her şirketi için ayrı bir rol alanı gösterir: etiket şirket adıdır,
  seçenekler Erişim yok · İzleyici · Editör · Yönetici, varsayılan Erişim yok. Şirketler şirket
  seçicideki sırayla listelenir. Form organizasyon Üyeler ekranından da şirket üyeleri panelinden
  de açılsa aynı listeyi gösterir ve hiçbir şirketin rolü önceden seçili gelmez (G-1, G-2). Rol
  alanları geniş ekranda iki sütun, telefon genişliğinde tek sütundur; şirket sayısına sınır yoktur
  (G-4).
- [x] CB-2 — Kaydedilen üye, rol seçilen her şirkette tam o role sahip olur; Erişim yok bırakılan
  şirketlerde rolü olmaz; hiç rol seçilmezse hiçbir şirkette rolü olmaz (0010 davranışı). Kayıttan
  sonra organizasyon görünümü yeni üyenin rollerini sayfa yenilenmeden gösterir.
- [x] CB-3 — Organizasyonda hiç şirket yoksa rol grubu yerine "Henüz şirket yok; roller şirket
  oluşturulunca verilebilir." metni görünür ve üye rolsüz eklenir.
- [x] CB-4 — Alan hatasında ya da "e-posta zaten kayıtlı" reddinde formun üstünde ekran okuyucuya
  duyurulan bir hata özeti çıkar: "Üye eklenmedi: N alanı düzeltin." (N = hatalı alan sayısı) ya da
  "Üye eklenmedi: bu e-postayla bir hesap zaten var."; sunucunun diğer redlerinde ve sunucuya
  ulaşılamadığında aynı yerde "Üye eklenmedi: <sunucu mesajı>" görünür (G-5). Her durumda girilen
  e-posta ve rol seçimleri korunur; alan hatasında odak ilk hatalı alana gider.
- [x] CB-5 — Formda her durumda geçici parola bilgi kutusu görünür: "Geçici parolayı kişiye güvenli
  bir yoldan kendiniz iletin. Kaydettikten sonra hiçbir ekranda tekrar gösterilmez." Gönderilirken
  bütün alanlar (rol alanları dahil) ve düğmeler devre dışıdır, düğme "Ekleniyor…" yazar ve ikinci
  bir gönderim yapılmaz.

## Preserved behavior
- [x] PB-1 — Sunucu kuralları aynen sürer (0010 AC-4, AC-5): yalnızca sahip hesap açar; var olmayan
  ya da erişilemeyen bir şirket kimliğiyle gelen istek reddedilir ve hiçbir hesap ya da rol
  oluşmaz; geçici şifre hiçbir yanıtta görünmez; her ret sabit bir sebep koduyla döner.
- [x] PB-2 — E-posta ve geçici şifre kuralları ile alan mesajları aynıdır: geçerli e-posta, 10–128
  karakter şifre, aynı e-posta ikinci kez eklenemez.
- [x] PB-3 — Yeni üye ilk girişte şifresini belirlemeden hiçbir şirket verisine ya da ayara erişemez
  (0010 AC-4).
- [x] PB-4 — Form yalnızca klavyeyle tamamlanır; her alanın (her şirket rol alanı dahil) görünür
  etiketi vardır; hata mesajları alanla ilişkilidir; gerçek tarayıcıda axe ihlali yoktur, metin
  kontrastı WCAG AA.

## Out of scope
- `Sensitive area: user-authentication` — hesap açma ve rol verme formu; sunucu tarafı değişmez,
  PB-1 bunu korur. VERIFY yetki kriterleri için kodu bilerek bozar (`prompts/verify.md`).
- Sunucu, şema ya da veritabanı değişikliği yok (API çoklu rolü zaten destekliyor).
- Üyeyi ekledikten sonraki rol yönetimi (rol değiştir, şirketten çıkar) — 0010'daki gibi kalır.
- B-025 (kaldırılan üyeyi geri ekleme), B-027 (fazladan liste isteği), B-031 (şirket formu odağı).
- Tasarımdaki "geçici parolayı göster" düğmesi → B-032 (G-3).
- Self-critique G-1–G-7 (2026-12-08): G-1, G-2, G-4 CB-1'e; G-5 CB-4'e; G-3 B-032'ye; G-6 tasarım
  sürümü yukarıdaki Design satırı; G-7 hassas alan etiketi korunur (tek geçişli review yok, her fix
  turundan sonra review). Hepsi önerildiği gibi, Galip Badem, 2026-12-08.
- Yol haritası kararları (ANALYZE 2026-12-08, Galip Badem, hepsi önerildiği gibi) — kendi
  ANALYZE adımlarında spec olur:
  - **0012 — Marka hattı:** yalnızca türü `creator` olan şirketlerde; markalar elle tek tek
    girilir (ad zorunlu; Instagram kullanıcı adı, e-posta, web sitesi, kategori, not isteğe bağlı;
    CSV içe aktarma yok); sabit aşamalar Aday → İletişime geçildi → Görüşülüyor → Anlaşıldı →
    Tamamlandı, her aşamadan "Olumsuz"; anlaşma bedeli yok, yalnızca serbest not (payments alanı
    dışında kalır); Editör ve Yönetici ekler/düzenler/aşama değiştirir, silme yalnızca Yönetici,
    İzleyici görür; park edilmiş brief kodu, `BRIEFS_ENABLED`, `users.role` ve brief verisi silinir
    (B-022, B-023). `Sensitive area: contact-data`.
  - **0013 — AI e-posta/DM taslağı, onay, DM kopyalama:** gerçek Claude çağrısı; önce
    ADR 0004 (AI model katmanı: Anthropic API `services/ai-engine` içinden, anahtar saklama,
    maliyet sınırı, modele giden veri — marka e-postası ve kişi adları gönderilmez).
  - Gmail bağlantısı 0014'e kayar; ADR 0002 sırasının geri kalanı birer numara kayar.

## Definition of Done
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Criterion ↔ evidence table complete for CB-* **and** PB-* (UI: before/after screenshots, agent-captured, judged at SHIP)
- [x] Spec moved to `specs/done/` (immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 0 (onaydan sonra yalnızca Status satırı) |
| Fix rounds | 0 (review round 1 temiz; R-1 ölçümü: 0 tur) |
| Review findings: real / noise / deferred | 0 / 1 / 2 (B-033, B-034) |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 (henüz canlıda değil) |
| Builder · Claude subagent tokens (review + verify) | Claude Code (agy kullanılamadı) · ~73k review + ~102k verify |
