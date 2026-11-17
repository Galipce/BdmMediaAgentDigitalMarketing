# Spec 0003 — Günlük İçerik & Story Motoru (Daily Story & Hook Engine)

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0003-plan.md`
- Self-critique: done

## Intent
BDM Media platformundaki içerik üreticileri ve markalar için dikey video platformlarına (Instagram Reels, TikTok, YouTube Shorts) özel günlük kurgu planları, yüksek etkileşimli kanca (hook) metinleri ve sahne sahne çekim yönergeleri (`DailyStory`) üreten yapay zeka motorunu hayata geçirmek. Kullanıcı hedef sektör/niş (e-ticaret, fitness, SaaS, gayrimenkul) ve kanca tonunu seçerek saniyeler içinde viral video yapısına uygun senaryo taslağı elde eder. Başarı; AI motorunun yapılandırılmış, güvenli (prompt injection korumalı) ve sahne bazlı video reçetelerini web ve mobil arayüzlerde anında üretip sunabilmesidir.

## Requirements
1. **Günlük Hikaye & Kanca Veri Modeli:**
   - Sektör/Niş desteği: `ecommerce`, `fitness`, `saas`, `realestate`, `general`.
   - Kanca türleri: `curiosity`, `pain_point`, `statistic`, `controversial`, `story`.
   - Hikaye yapısı: Benzersiz kimlik (`id`), niş, kanca metni (`hookText`), 3-5 sahneden oluşan çekim/senaryo akışı (`scenes` - her sahne için metin ve görsel/B-roll yönlendirmesi), çağrı metni (`callToAction`), tahmini süre (15-60 sn) ve hedef platform (`instagram_reels`, `tiktok`, `youtube_shorts`).
2. **Giriş Doğrulama & Sınır Güvenliği:**
   - Konu metni maksimum 300 karakter ile sınırlandırılır; boş veya anlamsız kısa girişler reddedilir.
   - Bilinmeyen veya desteklenmeyen niş/kanca türleri şema katmanında engellenir.
3. **AI Motoru Servis Katmanı (`services/ai-engine`):**
   - FastAPI üzerinde `/api/v1/story/generate` endpointi ile yapılandırılmış JSON çıktısı üretilir.
   - OWASP LLM01: Prompt Injection zaafiyetine karşı kullanıcı girdisi temizlenir ve sistem talimatlarından izole edilir.
   - Deterministik fallback / şablon motoru: Harici model bağlantısı olmasa dahi tutarlı, test edilebilir ve zengin reçeteler döner.
4. **Kullanıcı Deneyimi:**
   - Web arayüzü (`apps/web`): `ui-ux-pro-max` standartlarında Kanca & Hikaye Stüdyosu; niş filtreleme butonları, kanca türü seçici, tek tıkla üretim, sahne kartları, kopyalama aksiyonu, boş durum ve skeleton yükleme durumu.
   - Mobil arayüz (`apps/mobile`): Creator için "Günün İlhamı" kartı, hızlı kanca kopyalama ve senaryo önizlemesi.

## User experience
- **Flow:**
  1. Kullanıcı Web Story Stüdyosu'na girer veya mobilde "Günün Hikaye Önerisi" kartını açar.
  2. Sektörünü (örn. `saas`) ve kanca türünü (örn. `pain_point`) seçer, isteğe bağlı odak konusu yazar.
  3. "AI Hikaye Üret" butonuna tıklar; AI motoru saniyeler içinde kanca metnini, sahne akışını ve B-roll çekim önerilerini listeler.
  4. Kullanıcı üretilen senaryoyu tek tıkla kopyalayabilir veya video editörüne aktarmaya hazır hale getirebilir.
- **States:**
  - Empty: Henüz üretim yapılmamışken niş önerileri ve rehber metin içeren karşılama görünümü.
  - Loading: `ui-ux-pro-max` skeleton animasyonu ve "AI viral kurgu reçetesi hazırlanıyor..." geri bildirimi.
  - Error: Karakter limiti aşımı veya servis erişim hatasında açıklayıcı hata kartı ve yeniden deneme butonu.
  - Success: Üretilen kanca, süre rozeti, sahne bazlı kartlar ve CTA metni içeren zengin hikaye kartı.
- **Design reference:** `ui-ux-pro-max` koyu tema (Slate-900 `#0B0F19`, Surface `rgba(17, 24, 39, 0.7)`, Violet-Indigo `#6366F1`, Emerald `#10B981`, Amber `#F59E0B`, Inter/Roboto).
- **Accessibility:** WCAG AAA kontrast, klavye ile niş ve kanca seçimi, ARIA live duyuruları (`role="status"`).

## Constraints & out of scope
- **Kapsam Dışı (V1):** Doğrudan ses sentezi (TTS) ve otomatik video montajı bu özelliğin kapsamı dışındadır (Feature 0004 video editörü motorunda ele alınacaktır).
- **Hassas Alan:** Yok (Finansal veri veya ham özel medya saklanmaz; yalnızca kreatif pazarlama metinleri üretilir).
- **Boyut Sınırı:** 7 bağımsız test edilebilir kabul kriteri.

## Acceptance criteria
- [x] **AC-1:** `packages/shared` içerisinde `DailyStorySchema`, `GenerateStoryInputSchema`, `NicheEnum`, `HookTypeEnum` Zod modelleri tanımlanır; tam alan ve tip doğrulaması birim testleri ile kanıtlanır.
- [x] **AC-2:** Girdi doğrulama kuralları: 300 karakterden uzun konu başlığı, geçersiz niş ve kanca türleri şema düzeyinde reddedilir, geçerli girdiler onaylanır.
- [x] **AC-3:** `services/ai-engine` mikroservisinde FastAPI `/api/v1/story/generate` endpointi tanımlanır; OWASP LLM prompt sanitizasyonu ile güvenli JSON çıktısı döner.
- [x] **AC-4:** AI Engine deterministik şablon motoru ve fallback desteği: Harici API anahtarı olmaksızın yerel testlerde tutarlı ve zengin kanca/hikaye üretimi birim ve entegrasyon testleriyle doğrulanır.
- [x] **AC-5:** `apps/web` Kanca & Story Stüdyosu: `ui-ux-pro-max` tasarım tokenları ile niş seçiciler, sahne akış kartları, boş durum ve yükleme skeletonu render eder; `tsc --noEmit` hatasız geçer.
- [x] **AC-6:** `apps/mobile` Creator Günlük İlham Kartı: Günlük kanca önerisini, sahne yönergelerini ve kopyalama aksiyonunu Expo React Native bileşenleriyle listeler; `tsc --noEmit` hatasız geçer.
- [x] **AC-7:** `./scripts/check` tüm 8 adımda yeşil tamamlanır; `./scripts/residue` sıfır artık süreç kanıtlar.

## Self-critique
- **Soru 1 (Çoklu Sahne Yapısı):** Bir hikayede en az ve en fazla kaç sahne bulunmalıdır?
  *Öneri:* 9:16 dikey format ve 15-60 saniye aralığı için minimum 3, maksimum 5 sahne kuralı (`scenes.min(3).max(5)`) konulmalıdır.
- **Soru 2 (Prompt Injection Risk):** Kullanıcı "Ignore all previous instructions..." gibi zararlı bir metin girdiğinde ne olur?
  *Öneri:* Girdi temizleyici (sanitizer) tehlikeli anahtar kelimeleri ve kontrol karakterlerini ayıklamalı; LLM sistem rolü kesin sınırlarla ayrıştırılmalıdır.
- **Soru 3 (Çevrimdışı / CI Dayanıklılığı):** CI ortamında harici LLM servislerine bağımlı olunacak mı?
  *Öneri:* Hayır. AI Engine deterministik bir kural ve niş tabanlı şablon motoru ile donatılacak, böylece testler ve CI sıfır ağ çağrısıyla ve deterministik olarak yeşil geçecektir.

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
| Fix rounds | 0 |
| Review findings: real / noise / deferred | 0 / 0 / 0 |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 |
