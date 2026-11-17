# Spec 0002 — Creator x Brand İş Birliği & Kampanya Brief Yönetimi

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0002-plan.md`
- Self-critique: done

## Intent
BDM Media platformunda Marka (Brand) ile İçerik Üreticileri (Creator) arasındaki iş birliği sürecinin uçtan uca yürütülmesini sağlamak. Markalar hedef kitle, bütçe, teslim tarihi ve kreatif yönergeleri içeren kampanyalar ve briefler tanımlayabilir. İçerik üreticileri açık briefleri listeleyebilir, başvuru yapabilir ve içerik teslimat durumunu (Draft → InReview → Approved → Completed) takip edebilir. Başarı; marka ve creator arasındaki brief oluşturma, başvuru, onay ve durum geçişlerinin iş kurallarına (BR-1: bütçe escrow kilidi, BR-2: brief onay zorunluluğu) uygun olarak güvenli biçimde çalışmasıdır.

## Requirements
1. **Kampanya & Brief Modeli:** Marka kullanıcısı başlık, açıklama, niş/kategori (örn. `fashion`, `tech`, `fitness`, `saas`), bütçe (tam sayı cent/kuruş cinsinden pozitif), son teslim tarihi ve yönergeleri belirterek brief oluşturabilir.
2. **Durum Makinesi (State Machine):** Brief yaşam döngüsü:
   - `draft`: Markanın henüz yayınlamadığı taslak brief.
   - `published`: Açık brief, üreticilerin başvurularına hazır.
   - `assigned`: Belirli bir Creator'a atandı, içerik üretimi başladı.
   - `submitted`: Creator içeriği teslim etti, marka incelemesinde.
   - `approved`: Marka içeriği onayladı, ödeme serbest bırakılmaya hazır.
   - `completed`: İş birliği başarıyla tamamlandı.
   - `cancelled`: İptal edildi (yalnızca teslimat öncesi geçerli).
3. **Rol ve Yetkilendirme Kuralları (OWASP):**
   - Yalnızca `brand` rolü brief oluşturabilir, yayınlayabilir ve teslimatı onaylayabilir.
   - Yalnızca `creator` rolü açık briefe başvurabilir ve içerik teslim edebilir.
   - Her kullanıcı yalnızca yetkili olduğu kampanyalara erişebilir (IDOR koruması).
4. **Veri ve İş Kuralları Doğrulaması:**
   - Negatif veya sıfır bütçe, geçmiş teslim tarihi ve boş başlıklar reddedilir.
   - Geçersiz durum geçişleri (örn. `draft` doğrudan `approved` olamaz) engellenir.
5. **Kullanıcı Deneyimi:**
   - Web tarafında (`apps/web`): Brief oluşturma/yönetim arayüzü, brief listesi, filtreler, durum kartları (`ui-ux-pro-max` tasarım tokenları ile koyu tema).
   - Mobil tarafında (`apps/mobile`): Creator için açık briefleri görüntüleme, durum rozetleri ve başvuru ekranı.

## User experience
- **Flow:**
  1. Marka kullanıcısı Web Paneline girer, "Yeni Kampanya Briefi" oluşturur ve bütçe/yönergeleri girerek yayınlar (`published`).
  2. Creator Web veya Mobil uygulamada açık briefleri listeler; detay kartını inceleyip "Başvur" aksiyonunu tetikler.
  3. Marka başvuruyu onaylayarak briefi üreticiye atar (`assigned`).
  4. Creator içerik bağlantısını teslim eder (`submitted`); Marka içeriği onayladığında durum `approved` olur.
- **States:**
  - Empty: Henüz yayınlanmış brief yokken rehber kartı ve "İlk Briefinizi Oluşturun" aksiyonu.
  - Loading: Veriler çekilirken UI/UX Pro Max tasarım tokenlarına uygun skeleton loading.
  - Error: Geçersiz bütçe, yetkisiz işlem veya backend hatasında kullanıcı dostu bilgilendirme.
  - Success: Kampanya kartları, bütçe formatı ve durum rozetleri (badge) ile net görünüm.
- **Design reference:** `ui-ux-pro-max` koyu tema (Slate-900 `#0B0F19`, Surface `rgba(17, 24, 39, 0.7)`, Indigo `#6366F1`, Emerald `#10B981`, Amber `#F59E0B`, Inter/Roboto yazı tipi).
- **Accessibility:** WCAG AAA kontrast standartları, ARIA durum etiketleri ve klavye ile gezinilebilir aksiyonlar.

## Constraints & out of scope
- **Kapsam Dışı (V1):** Gerçek banka veya Stripe ödeme entegrasyonu V1 kapsamı dışındadır; bütçe ve escrow mantığı simüle durum makinesi ile yürütülür.
- **Hassas Alan:** `Sensitive area: payments-and-escrow` (docs/domain.md uyarınca bütçe ve onay durum geçişleri hassas alan kapsamında titizlikle test edilir).
- **Boyut Sınırı:** 7 bağımsız test edilebilir kabul kriteri.

## Acceptance criteria
- [x] **AC-1:** `packages/shared` içerisinde `BriefSchema`, `CampaignSchema` ve `BriefStatusSchema` Zod modelleri tanımlanır; tam alan ve tip doğrulaması birim testleri ile kanıtlanır.
- [x] **AC-2:** Brief doğrulama kuralları: Negatif bütçe, geçmiş son teslim tarihi ve boş başlıklar şema düzeyinde reddedilir, geçerli veriler onaylanır.
- [x] **AC-3:** Brief durum makinesi kuralları: Geçersiz durum atlamaları (örn. `draft` -> `completed` veya `submitted` olmadan `approved`) açıkça engellenir ve testle kanıtlanır.
- [x] **AC-4:** Rol bazlı yetkilendirme doğrulayıcısı: `creator` rolünün brief oluşturması veya `brand` harici bir rolün brief onaylaması engellenir.
- [x] **AC-5:** `apps/web` Marka Brief Paneli: `ui-ux-pro-max` standartlarında brief listesi, boş durum, yükleme skeletonu ve durum kartlarını render eder; `tsc --noEmit` hatasız geçer.
- [x] **AC-6:** `apps/mobile` Creator Brief Görünümü: Açık brief listesini ve durum rozetlerini Expo React Native bileşenleriyle listeler; `tsc --noEmit` hatasız geçer.
- [x] **AC-7:** `./scripts/check` tüm 8 adımda (Python + TypeScript + Lint + Test + Güvenlik) yeşil tamamlanır; `./scripts/residue` sıfır artık süreç kanıtlar.

## Self-critique
- **Soru 1 (Çoklu Başvuru):** Bir briefe birden fazla creator başvurduğunda süreç nasıl işler?
  *Öneri:* V1 sürümünde bir briefe tek bir creator atanabilir (`assignedCreatorId`). Çoklu teklif ve ihale sistemi sonraki sürüme ertelenmiştir.
- **Soru 2 (İptal ve Bütçe):** Hangi aşamada iptal edilebilir?
  *Öneri:* İptal (`cancelled`) yalnızca `submitted` öncesinde mümkündür; teslimat yapıldıktan sonra iptal edilemez, revizyon talep edilir veya onaylanır.
- **Soru 3 (Görselleştirme):** UI tasarımı nasıl incelenecek?
  *Öneri:* Antigravity Artifacts ve Generative UI ile zengin interaktif brief yönetim paneli ve durum akışı bileşeni oluşturulacaktır.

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
| Fix rounds | 1 |
| Review findings: real / noise / deferred | 5 / 0 / 0 |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 |
