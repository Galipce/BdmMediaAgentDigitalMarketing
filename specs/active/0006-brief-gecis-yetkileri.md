# Spec 0006 — Brief geçiş yetkileri sertleştirmesi (mini)

- Status: In progress
- Mode: lite
- Plan: `specs/plans/0006-plan.md`
- Self-critique: done
- Source: Denetim 2026-11-17 (Claude Code oturumu) — netleştirme kararları: denetim S6 ve 0006 S1–S6, Galip Badem, 2026-11-17
- Design: — (arayüz değişikliği yok)
- Supersedes: 0002/AC-3 (aynı duruma geçiş artık geçerli bir geçiş değildir), 0002/AC-4 (yetki kuralları geçişe özgü alanları da kapsar)

## Intent
Denetimde, brief yaşam döngüsünde rol ve sahiplik kontrollerinin geçişe eşlik eden bilgileri
korumadığı görüldü. Bir creator teslim sırasında briefi başka bir creator'a atayabiliyor, teslimattan
sonra linki değiştirebiliyor; aynı duruma "geçiş" ise hiçbir yetki kontrolünden geçmiyor. Brief onayı
ödemenin serbest bırakılmasına giden adım olduğu için ürün sahibi bu açıkların kapanmasını, her birinin
önce hatayı gösteren bir testle kanıtlanmasını istiyor. Web'in backend'e bağlanması, kalıcı veri ve
yeni brief özellikleri (çoklu başvuru, gerçek escrow) bu işin kapsamı dışındadır.

## Changed behavior
- [ ] CB-1 — Bir briefi bulunduğu durumla aynı duruma geçirme isteği, isteyen kim olursa olsun (admin
  dahil) reddedilir ve brief hiçbir alanıyla (güncellenme zamanı dahil) değişmez.
- [ ] CB-2 — Atanan creator yalnızca `assigned` durumuna geçişte ve yalnızca briefin sahibi marka (ya
  da admin) tarafından belirlenebilir. Başka herhangi bir geçişle birlikte atama bilgisi gönderilirse
  istek reddedilir ve brief değişmez. Revizyonla (`submitted` → `assigned`) dönüşte creator
  değiştirilemez; farklı bir creator gönderilirse istek reddedilir.
- [ ] CB-3 — Teslimat linki yalnızca `submitted` durumuna geçişte ve yalnızca briefe atanmış creator (ya
  da admin) tarafından verilebilir. Başka herhangi bir geçişle birlikte teslimat linki gönderilirse
  istek reddedilir ve brief değişmez; `submitted` durumundaki bir briefin linki değiştirilemez.
  Teslimat linki geçerli bir `http`/`https` adresi olmalıdır; değilse istek reddedilir.
- [ ] CB-4 — Atanmış creator'ı olmayan bir briefe teslimat yapılamaz; istek, isteyenin rolünden
  bağımsız olarak reddedilir.
- [ ] CB-5 — Revizyon: sahibi marka `submitted` durumundaki briefi `assigned` durumuna geri aldığında
  önceki teslimat linki temizlenir; atanmış creator ardından yeni bir linkle yeniden teslim edebilir.

## Constraints
- Sensitive area: payments-and-escrow (`docs/domain.md`).
- Her ret, hangi kuralın uygulandığını ayırt eden bir Türkçe sebep taşır; ret durumunda brief hiçbir
  alanıyla değişmez (yarım güncelleme yok). Testler ret sebebini de doğrular.
- Boş metin olarak gelen creator kimliği ya da teslimat linki "verilmemiş" sayılır.
- VERIFY'da her CB için kod geçici bir kopyada bilerek bozulur ve ilgili testin kırmızıya döndüğü
  gösterilir (`prompts/verify.md`, hassas alan).

## Preserved behavior
- [ ] PB-1 — Sahibi marka ve atanmış creator ile tam yaşam döngüsü (taslak → yayında → atandı → teslim
  edildi → onaylandı → tamamlandı) bugünkü gibi çalışır; teslimat öncesi iptal bugünkü gibi mümkündür,
  teslimat sonrası iptal bugünkü gibi reddedilir. İptal ve tamamlamayı bugünkü gibi yalnızca sahibi
  marka ya da admin yapabilir.
- [ ] PB-2 — 0002'nin mevcut testlerinin tamamı değiştirilmeden geçer (rol ve başka markanın briefi
  kontrolleri dahil); hiçbir test silinmez, atlanmaz, assert'i zayıflatılmaz.
- [ ] PB-3 — Web Brief Paneli'nde teslim edilmiş bir briefin "Onayla" aksiyonu bugünkü gibi briefi
  onaylandı durumuna geçirir (önce/sonra ekran görüntüsü).

## Out of scope
- Web ve mobildeki kopya iş mantığı (sesli komut ayrıştırıcısı, story üretimi) → 0008'de web backend'e
  bağlanınca silinir; backlog B-003.
- Editör ve story doğruluk hataları (komut önceliği, aralık kalıbı, hız sınırları, geri al/yinele, uzun
  konu) → spec 0007.
- Kalıcı veri, kimlik doğrulama, gerçek ödeme/escrow, çoklu başvuru → sonraki spec'ler.
- Arayüz değişikliği; hata mesajlarının metni dışında yeni kullanıcı geri bildirimi.

## Definition of Done
- [ ] `scripts/check` green
- [ ] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [ ] Criterion ↔ evidence table complete for CB-* **and** PB-* (UI: before/after screenshots, agent-captured, judged at SHIP)
- [ ] Spec moved to `specs/done/` (immutable there)
