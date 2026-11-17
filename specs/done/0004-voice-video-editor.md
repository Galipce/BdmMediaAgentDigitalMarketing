# Spec 0004 — Ses Kontrollü AI Video Editörü (Voice AI Video Editor)

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0004-plan.md`
- Self-critique: done

## Intent
BDM Media platformundaki içerik üreticileri için CapCut benzeri 9:16 dikey video zaman çizelgesi üzerinde doğal dildeki sesli komutlarla (`VoiceCommand`) kurgu yapmayı sağlayan yapay zeka video düzenleme motorunu hayata geçirmek. Kullanıcı "ilk 3 saniyedeki sessizliği at", "2. saniyeye 'Büyük Fırsat' altyazısı ekle" veya "hızı 1.5 katına çıkar" gibi doğal dildeki talimatlarla karmaşık kurgu araçlarına ihtiyaç duymadan videosunu düzenler. Sistem sesli komutları atomik `TimelineOp` işlemlerine çevirir; istemcide anında yerel geri alma/yineleme (Undo/Redo - BR-2) sağlar ve render kuyruğunda zaman aşımı güvencesiyle (BR-3: 10 dakika) işler.

## Requirements
1. **Sesli Komut & Zaman Çizelgesi Modeli (`VoiceCommand` & `TimelineOp`):**
   - Atomik işlem türleri: `trim`, `cut`, `caption`, `b_roll`, `filter`, `speed`.
   - Her işlem başlangıç/bitiş zamanı milisaniye cinsinden (`startTimeMs`, `endTimeMs`), işlem tipi ve parametreleri (`params`) içerir.
   - Zaman çizelgesi durumu (`TimelineState`): Aktif işlemler dizisi, yerel `undoStack` ve `redoStack` ile istemcide anlık geri alma desteği (BR-2).
2. **Video Render Kuyruğu & Güvenlik:**
   - Render işi modeli (`VideoExportJob`): Durumlar (`queued`, `rendering`, `completed`, `failed`, `timed_out`).
   - Zaman aşımı limiti: Maksimum 10 dakika (600.000 ms) zaman aşımı (BR-3); başarısız işler zombi kalamaz.
   - Değişmezlik ve Gizlilik: Medya çıktıları `UUIDv7` ile tekil adlandırılır, ham medya üzerine yazılmaz; süreli presigned URL'ler maksimum 1 saatlik (3600 sn) erişimle sınırlandırılır (BR-4).
3. **AI Motoru Servis Katmanı (`services/ai-engine`):**
   - FastAPI `/api/v1/editor/voice-command` endpointi: Doğal dil transkript metnini alır, semantik çözümleyici ile yapılandırılmış `TimelineOp` çıktısı üretir.
   - Deterministik çözümleme ve fallback: Kurgu komutları (kırp, altyazı ekle, b-roll koy, hızlandır) harici LLM olmaksızın yerel kurallarla tam deterministik ayrıştırılabilir.
4. **Kullanıcı Deneyimi:**
   - Web arayüzü (`apps/web`): `ui-ux-pro-max` standartlarında CapCut tarzı koyu cam önizleme stüdyosu; 9:16 dikey video oynatıcı alanı, zaman çizelgesi parçaları (track), sesli komut giriş simülatörü, Undo/Redo butonları, boş durum ve render skeletonu.
   - Mobil arayüz (`apps/mobile`): Creator için tek dokunuşla sesli komut verme, anlık TimelineOp rozetleri ve "Geri Al" butonu.

## User experience
- **Flow:**
  1. Kullanıcı Web veya Mobil Video Stüdyosu'nu açar; ham video yükler veya örnek şablonu seçer.
  2. Mikrofona konuşur veya komut yazar: "İlk 3 saniyeyi kırp" ya da "Altyazı ekle: 'Viral Taktiği'".
  3. AI motoru talimatı anında ayrıştırarak zaman çizelgesine `TimelineOp` olarak ekler.
  4. Kullanıcı önizlemede değişikliği görür; isterse tek tıkla "Geri Al" (Undo) veya "Yinele" (Redo) yapar.
  5. "Render Al & Dışa Aktar" aksiyonu ile video export işi başlatılır.
- **States:**
  - Empty: Henüz kurgu işlemi eklenmemişken zaman çizelgesi izi boş durumu ve sesli komut ipuçları.
  - Loading: Sesli komut analiz edilirken parıldayan (shimmer) skeleton ve "Ses komutu çözümleniyor..." geri bildirimi.
  - Error: Anlaşılamayan ses komutunda veya render zaman aşımında kullanıcı dostu bilgilendirme ve yeniden deneme.
  - Success: İşlemlerin renkli zaman blokları olarak çizelgede listelendiği, 9:16 önizleme oynatıcısının hazır olduğu görünüm.
- **Design reference:** `ui-ux-pro-max` koyu cam stili (Slate-900 `#0B0F19`, Surface `rgba(17, 24, 39, 0.75)`, Violet `#8B5CF6`, Cyan `#06B6D4`, Amber `#F59E0B`, Emerald `#10B981`).
- **Accessibility:** Klavye kısayolları (Ctrl+Z: Geri Al, Ctrl+Y: Yinele), ARIA live duyuruları (`role="status"`).

## Constraints & out of scope
- **Kapsam Dışı (V1):** Bulutta 4K fiziksel video render sunucusu GPU kümesi V1 dışındadır; render kuyruğu ve FFmpeg soyut zaman çizelgesi meta verisi seviyesinde doğrulanır.
- **Hassas Alan:** `Sensitive area: raw-media-confidentiality` (Yayınlanmamış ham kayıtların ve kurgu taslaklarının gizliliği; süreli presigned URL ve UUIDv7 değişmezlik ilkeleri uygulanır).
- **Boyut Sınırı:** 7 bağımsız test edilebilir kabul kriteri.

## Acceptance criteria
- [x] **AC-1:** `packages/shared` içerisinde `TimelineOpSchema`, `VoiceCommandSchema`, `TimelineStateSchema` ve `VideoExportJobSchema` Zod modelleri tanımlanır; tam alan ve tip doğrulaması birim testleri ile kanıtlanır.
- [x] **AC-2:** İstemci yerel geri alma motoru (BR-2): `applyTimelineOp`, `undoTimelineOp`, `redoTimelineOp` saf fonksiyonları durum güncellemelerini tutarlı şekilde yürütür ve birim testleriyle kanıtlanır.
- [x] **AC-3:** İş kuralları (BR-3 & BR-4): Video export zaman aşımı (max 10 dakika / 600.000 ms) ve süreli presigned URL sınırı (max 1 saat / 3600 sn) şema ve validatör düzeyinde doğrulanır.
- [x] **AC-4:** `services/ai-engine` mikroservisinde FastAPI `/api/v1/editor/voice-command` endpointi tanımlanır; doğal dil kurgu talimatlarını atomik `TimelineOp` nesnelerine dönüştürdüğü pytest süiti ile kanıtlanır.
- [x] **AC-5:** `apps/web` Ses Kontrollü Editör Stüdyosu: `ui-ux-pro-max` tasarım tokenları ile 9:16 dikey oynatıcı, zaman çizelgesi izleri, Undo/Redo aksiyonları ve boş/yükleme durumlarını render eder; `tsc --noEmit` hatasız geçer.
- [x] **AC-6:** `apps/mobile` Creator Hızlı Sesli Kurgu Ekranı: Sesli komut kartı, son işlem geri alma butonu ve zaman çizelgesi rozetlerini listeler; `tsc --noEmit` hatasız geçer.
- [x] **AC-7:** `./scripts/check` tüm 8 adımda yeşil tamamlanır; `./scripts/residue` sıfır artık süreç kanıtlar.

## Self-critique
- **Soru 1 (Zaman Formatı ve Hassasiyet):** Kurgu zaman aralıkları saniye mi yoksa milisaniye cinsinden mi tutulmalı?
  *Öneri:* Video kurgusunda kare (frame) seviyesinde hassasiyet için tüm zamanlar tam sayı milisaniye (`startTimeMs`, `endTimeMs`) olarak saklanmalı; kayan noktalı float kullanılmamalıdır.
- **Soru 2 (Geçersiz Zaman Aralığı):** Bir işlemde `endTimeMs <= startTimeMs` olursa ne yapılır?
  *Öneri:* `TimelineOpSchema` içinde Zod `refine` kuralı ile `endTimeMs > startTimeMs` zorunlu kılınmalı, hatalı aralıklar engellenmelidir.
- **Soru 3 (Ses Tanıma Belirsizliği):** Kullanıcı anlamsız bir sesli komut verdiğinde AI motoru nasıl davranmalı?
  *Öneri:* Düşük güven skorunda (`confidenceScore < 0.5`) hata dönülmeli ve durum `failed` olarak işaretlenip kullanıcıya öneri sunulmalıdır.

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
