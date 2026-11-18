# Backlog — deferred findings

Findings a human triaged as **defer**: real, but fixed later by decision (`workflows/feature-development.md`,
step 7). Nothing lands here without that decision; noise is rejected in the triage record, not parked here.

- A criterion moved out at the ship gate (R-08, `→ moved to B-<n>`) lands here too, by the
  human's ship decision; the entry names the spec and criterion.
- One entry per finding, newest last. Delete the entry in the commit of the work that closes it.
- An entry that grows into new behavior becomes a spec (`specs/active/`), not a fix.

<!-- Format (labels stay English):
- **B-<n>** — <finding, one line> — Source: spec <NNNN>, review round <n> (<file:line>) — Severity: <…>
  — Recommendation: <the reviewer's action> — Deferred by: <name>, <YYYY-MM-DD>, <why>
  A decision deferred at bootstrap (its REPORT) uses Source: bootstrap <YYYY-MM-DD>.
-->

- **B-002** — `docs/testing.md` mobil test katmanını (jest + @testing-library/react-native) hâlâ aktif anlatıyor; mobil 0005'te park edildi — Source: spec 0005, review round 1 (docs/testing.md:13) — Severity: Info — Recommendation: mobil yeniden açılırken testing.md güncellenir — Deferred by: Galip Badem, 2026-11-17, mobil kendi spec'iyle döndüğünde ele alınacak
- **B-003** — web/mobil kopya iş mantığı (sesli komut ayrıştırıcısı, story üretimi) 0008'de web backend'e bağlanınca silinir — Source: spec 0006, ANALYZE S2 — Severity: Info — Recommendation: 0008'de web backend'e bağlanırken kopya iş mantığı silinir — Deferred by: Galip Badem, 2026-11-17, web backend'e bağlanınca temizlenmiş olur
- **B-004** — `transitionBrief` payload'ında `null` değer (`assignedCreatorId: null`, `deliverableUrl: null`) "verilmemiş" sayılmıyor, reddediliyor — Source: spec 0006, review round 2 (packages/shared/src/schemas/collab.ts:184) — Severity: Info — Recommendation: 0008'de API sınırında `null`'ın "verilmemiş" mi "geçersiz" mi sayılacağına karar verilip testlenir — Deferred by: Galip Badem, 2026-11-17, spec yalnızca boş metni tanımlıyor; karar API sözleşmesiyle birlikte verilmeli
- **B-005** — `scripts/check` git'te takip edilen `apps/web/tsconfig.tsbuildinfo` dosyasını her koşuda değiştiriyor (build artığı, çalışma ağacını kirletiyor) — Source: spec 0006, review round 3 (apps/web/tsconfig.tsbuildinfo) — Severity: Info — Recommendation: dosya takipten çıkarılır (`git rm --cached`) ve `.gitignore`'a eklenir — Deferred by: Galip Badem, 2026-11-17, 0006 kapsamı dışında; ship sonrası küçük bir chore
- **B-006** — `collab-hardening.test.ts`'de `DELIVERABLE_INVALID_URL` için kullanılan `"zorunludur"` alt dizesi koda özgü değil (aynı kelime `UNAUTHORIZED_ROLE` ve `ASSIGNEE_REQUIRED` mesajlarında da geçiyor) — Source: spec 0006, review round 6 (packages/shared/tests/collab-hardening.test.ts:40) — Severity: Info — Recommendation: alt dize `"teslimat URL'si zorunludur"` olarak daraltılır — Deferred by: Galip Badem, 2026-11-18, A-3 ölçüt dışı; hata kodu ayrıca doğrulandığı için kriter riski yok
- **B-007** — sesli komutta aynı eylem türünde iki aralık verilirse ikincisi sessizce düşüyor, komut `interpreted` dönüyor ("10 ile 15 arasını kırp ve 20 ile 25 arasını kes") — Source: spec 0007, review round 1 (services/ai-engine/main.py:426-452) — Severity: Low — Recommendation: yeni bir sebep koduyla (ör. `MULTIPLE_RANGES`) `failed` yapılır — Deferred by: Galip Badem, 2026-11-18, yeni sebep kodu spec değişikliği ister; dil/0008 sırasında ele alınır
- **B-008** — zaman ifadesi dışında harfe bitişik Türkçe ek apostrofu tırnak sanılıyor ("Instagram'a uygun 'X' altyazısı ekle" → metin `a uygun `) — Source: spec 0007, review round 1 (services/ai-engine/main.py:462) — Severity: Low — Recommendation: "harfe bitişik apostrof tırnak değildir" kuralı eklenir ve testlenir — Deferred by: Galip Badem, 2026-11-18, 0007 öncesinden kalan davranış, gerileme değil
- **B-009** — sesli komutta kapalı eylem sözcüğü listesi altyazı/hız sözcüklerinin yaygın hâl eklerini kaçırıyor ("2 ile 6 arasına 'X' altyazısını ekle", "2 ile 6 arasına altyazıya 'X' yaz" → `failed NO_ACTION`) — Source: spec 0007, review round 2 (services/ai-engine/main.py:351-380) — Severity: Low — Recommendation: altyazı/hız listesi genişletilir (`altyazısını`, `altyazıya`, `altyazısına`, `hızlandırır` vb.) ya da yalnızca bu iki aile için `\w*` kullanılır, testle kanıtlanır (kesme için `\w*` kullanılmaz — "kesinlikle") — Deferred by: Galip Badem, 2026-11-18, davranış güvenli (failed), kriter ihlali yok; dil spec'i/0008 bu sözlüğe dokunacak
- **B-010** — `VoiceCommandSchema.interpretedOp` `.optional()`; Python'un döndürdüğü `null`'ı reddediyor — Source: spec 0007, plan R-8 / review round 2 (packages/shared/src/schemas/editor.ts:45) — Severity: Info — Recommendation: 0008'de API sınırında `null` ↔ "verilmemiş" kararı verilir (B-004 ile birlikte) ve testlenir — Deferred by: Galip Badem, 2026-11-18, 0007 kriterlerini etkilemiyor; API sözleşmesiyle birlikte karar verilmeli
