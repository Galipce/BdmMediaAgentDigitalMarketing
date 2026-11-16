# Conventions

## Language
- **Chat language (interviews, sessions):** Turkish (`tr`)
- **Document language (docs/, specs, plans, ADRs, review and verify reports):** Turkish (`tr`)
- **Always English (protocol, not prose):** ANEW core files, template headings and field labels, `Status:` values (Draft / Approved / In progress / Shipped), `Approved by / on:`, `Source:`.
- **Code identifiers, branch names, commit messages:** English (sektör standardı, kod ve commit mesajları İngilizce yazılır).
- **Agent messages (handoff summaries, refusals, `Next:` lines):** Türkçe; komut adları (`/new-feature`, `$bootstrap`), dosya yolları ve protokol alanları aynen korunur.

## Language & framework versions
- **Python:** 3.11+
- **Node.js:** 20+ LTS
- **TypeScript:** 5.4+
- **Next.js:** 15+ (App Router)
- **Expo (React Native):** SDK 51+
- **FastAPI:** 0.110+
- **Pydantic:** v2.7+

## Naming
- **Python:** Fonksiyon ve değişkenler `snake_case`, sınıflar ve Pydantic modelleri `PascalCase`, sabitler `UPPER_SNAKE_CASE`. Dosya adları `snake_case.py`.
- **TypeScript / React:** Değişken ve fonksiyonlar `camelCase`, React bileşenleri ve tipler `PascalCase`. Dosya adları `kebab-case.ts` veya `kebab-case.tsx`.
- **Veritabanı:** Tablo adları çoğul `snake_case` (`campaigns`, `creators`), sütun adları `snake_case`.
- **Git Dalları:** `feat/<spec-no>-<kisa-ad>`, `fix/<id>-<kisa-ad>`, `chore/bootstrap`.

## Error handling
- Tüm API hata yanıtları standart yapılandırılmış JSON formatında döner:
  ```json
  {
    "error": {
      "code": "VIDEO_PROCESSING_FAILED",
      "message": "Belirtilen video formatı desteklenmiyor.",
      "details": []
    }
  }
  ```
- İstemciye asla veritabanı hata mesajı, iç sunucu dosya yolu veya stack trace sızdırılmaz.
- Video render ve arka plan işçilerinde sessiz hata bastırma (`except: pass` veya boş `catch`) kesinlikle yasaktır; tüm hatalar loglanır ve iş durumu `failed` olarak güncellenir.

## Data rules
- **Zaman Bilgisi:** Tüm zamanlar veritabanında ve API transferlerinde UTC ISO 8601 (`YYYY-MM-DDTHH:MM:SSZ`) olarak tutulur.
- **Kimlikler (IDs):** Sıralı ve zamana duyarlı `UUIDv7` formatı kullanılır.
- **Para ve Bütçe:** Para değerleri kesinlikle `float` ile tutulamaz; tam sayı cinsinden kuruş/cent (`cents`) veya `Decimal` tipi kullanılır.

## Known traps
<!-- Starts empty. Her triyajda eklenen tuzaklar buraya kaydedilir. -->
- **scripts/check.conf Platform Bağımlılığı:** Windows üzerinde .venv ikili dosyaları `Scripts/` altında (`.exe`), Linux/macOS üzerinde `bin/` altındadır. CI ortamında çapraz platform komut sarmalayıcısı (`sh` wrapper veya python modül çağrısı) kullanılmalıdır.

## Enforced by tooling
- Python: `ruff` (linting ve formatting), `mypy` (statik tip kontrolü).
- TypeScript: `eslint`, `prettier`, `tsc --noEmit` (katı tip denetimi `strict: true`).
