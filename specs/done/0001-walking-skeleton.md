# Spec 0001 — Walking Skeleton Monorepo Setup

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0001-plan.md`
- Self-critique: done

## Intent
BDM Media Digital Marketing projesinin uçtan uca çok platformlu monorepo iskeletini oluşturmak.
Bu iskelet:
1. `apps/web` (Next.js 15 Web & Marka Paneli),
2. `apps/mobile` (Expo React Native Creator Stüdyosu),
3. `services/ai-engine` (Python 3.11+ FastAPI AI & Medya Servisi),
4. `packages/shared` (Ortak Zod şemaları ve TypeScript modelleri)
bileşenlerinin temel dizin yapılarını, paket bağımlılıklarını ve test altyapılarını kurar.
Başarı kriteri: ANEW'in tek doğrulama sözleşmesi olan `scripts/check` (ve `scripts/check --fast`) komutlarının aktifleşmesi ve tüm lint/tip/test kontrollerinin yeşile dönmesidir.

## Requirements
- **Monorepo Yapısı:** Kök dizinde çoklu paket yönetimi (`package.json` workspaces + `services/ai-engine` için `pyproject.toml` / `requirements.txt`).
- **Paylaşılan Katman (`packages/shared`):** Ortak Zod veri şemaları (örn. `HealthCheckSchema`, `UserRoleSchema`), TypeScript tip tanımları ve vitest testleri.
- **Web İskeleti (`apps/web`):** Next.js 15 (App Router), Tailwind CSS yapılandırması ve `/api/health` veya anasayfa sağlık göstergesi.
- **Mobil İskeleti (`apps/mobile`):** Expo SDK 51+ tabanlı temel React Native projesi, `App.tsx` ve tip tanımları.
- **AI & Medya Arka Ucu (`services/ai-engine`):** Python 3.11+ FastAPI uygulaması, `/health` endpoint'i, `ruff` linting, `mypy` tip denetimi ve `pytest` test paketi.
- **Doğrulama ve Hijyen (`scripts/check.conf`):** Yorum satırındaki adımların projeye göre aktifleştirilmesi; `scripts/check` ve `scripts/residue` testlerinin temiz geçmesi.
- **Güvenlik (OWASP):** Kök ve servis dizinlerinde `.env.example` şablonları; `.env` dosyalarının gitignore güvencesi.

## User experience
- **Flow:**
  - Geliştirici veya kullanıcı `apps/web` uygulamasını açtığında modern, şık bir BDM Media karşılama arayüzü ve API bağlantı durumunu görür.
  - Mobil emülatörde veya Expo Go'da `apps/mobile` açıldığında BDM Media Creator stüdyosu açılış kartı görüntülenir.
- **States:**
  - Success: Servisler ve arayüzler çalışır durumda, "Sistem Hazır / Tüm Modüller Aktif" ibaresi görünür.
  - Loading: İstemciler API sağlık kontrolünü sorgularken hafif bir iskelet (skeleton) yükleme göstergesi.
  - Error: Backend erişilemezse kullanıcı dostu hata mesajı (OWASP uyarınca iç hata sızıntısı olmadan).
- **Design reference:** `ui-ux-pro-max` tasarım sistemi doğrultusunda modern koyu tema (Dark mode: Slate-900 zemin, Indigo/Violet vurgu renkleri, Inter yazı tipi ailesi).
- **Accessibility:** Kontrast oranı WCAG AAA standardına uygun, tüm interaktif elemanlarda açık etiketler.

## Constraints & out of scope
- **Kapsam Dışı (V1):** Ağır video FFmpeg kurgu pipeline'ı, gerçek Whisper ses modeli yüklemesi, veritabanı migrasyonları ve canlı ödeme/iletişim entegrasyonu bu spec'in kapsamı dışındadır (sonraki feature spec'lerinde ele alınacaktır).
- **Performans Sınırı:** `scripts/check --fast` yürütme süresi yerel ortamda 15 saniyenin altında kalmalıdır.

## Acceptance criteria
- [x] **AC-1:** `packages/shared` paketi kurulur; örnek Zod şeması ve birim testi `scripts/check --fast` içinde başarıyla geçer.
- [x] **AC-2:** `services/ai-engine` FastAPI uygulaması `/health` endpoint'i sunar; `pytest` birim testi HTTP 200 ve doğru JSON yanıtını doğrular.
- [x] **AC-3:** `apps/web` Next.js 15 projesi oluşturulur; TypeScript tip denetimi (`tsc --noEmit`) `scripts/check` içinde hatasız geçer.
- [x] **AC-4:** `apps/mobile` Expo React Native projesi oluşturulur; TypeScript tip denetimi `scripts/check` içinde hatasız geçer.
- [x] **AC-5:** `scripts/check.conf` dosyası aktif adımlarla güncellenir; `scripts/check --fast` ve `scripts/check` komutları 0 hata ile yeşil tamamlanır.
- [x] **AC-6:** `scripts/residue` çalıştırıldığında testlerin arkasında hiçbir çalışan zombi süreç veya port bırakmadığı kanıtlanır (`Residue: clean`).

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship)
| Metric | Value |
|---|---|
| Spec revisions | 0 |
| Fix rounds | 1 |
| Review findings: real / noise / deferred | 4 real / 0 noise / 1 deferred |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 |
