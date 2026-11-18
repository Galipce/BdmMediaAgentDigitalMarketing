# ADR 0001 — Hesap servisi (`services/api`) için Python FastAPI + SQLAlchemy + Postgres

- Status: Accepted
- Date: 2026-11-18

## Context
Spec 0008 ilk gerçek arka ucu getiriyor: hesaplar, oturum ve sonraki işlerde (0009 briefler)
kalıcı veri. `docs/architecture.md` bu sorumluluğu `services/api`'ye veriyor ama dilini ve çatısını
belirlemiyor. Postgres daha önce kararlaştırıldı. Hassas alan (`user-authentication`) olduğu için
parola saklama, token ve sorgu katmanı olgun, yaygın kütüphanelerle kurulmalı. Ekipte bugün bir
Python hattı (`services/ai-engine`: FastAPI, pydantic, pytest, ruff, mypy, `run` sarmalayıcısı, CI
venv adımı) ve bir TypeScript hattı (`packages/shared`, `apps/web`) var. `docs/security.md` SQL için
"parametreli ORM (SQLAlchemy / Prisma)", parola için Argon2id istiyor.

## Decision
`services/api` Python 3.12 + FastAPI ile yazılır; veritabanı erişimi SQLAlchemy 2 (yalnızca ORM /
parametreli ifadeler), şema değişiklikleri Alembic göçleriyle, parolalar `argon2-cffi` (Argon2id),
erişim token'ı `PyJWT` (HS256, imza anahtarı yalnızca sunucu ortamında) ile yönetilir. Servisin
kendi venv'i ve `services/api/run` sarmalayıcısı olur (ai-engine'deki kalıp).

## Consequences
- Kazanç: mevcut Python araç zinciri (ruff, mypy, pytest, `run`, CI venv adımı) aynen yeniden
  kullanılır; pydantic istek/yanıt doğrulaması `docs/architecture.md`'nin "doğrulanmamış ham JSON
  yok" kuralını karşılar; AI motoru ile aynı dil, 0010'da servisler arası çağrıyı kolaylaştırır.
- Bedel: istek/yanıt sözleşmesi iki yerde yaşar (pydantic + `packages/shared` Zod); bunu sözleşme
  testleri (aynı örnek gövdeleri iki tarafta doğrulamak) kapatır. İkinci bir venv CI süresini uzatır.
- Testler gerçek Postgres ister (SQLite ile farklı davranış riski); yerelde ve CI'da tek kullanımlık
  bir Postgres konteyneri (Docker) gerekir.

## Alternatives considered
- **Node (NestJS/Fastify) + Prisma:** Zod tiplerini web ile doğrudan paylaşır. Kaybetti: ekipte
  hiçbir Node sunucu hattı yok (lint, test, tip, residue kuralları sıfırdan); Python hattı zaten
  check ve CI'da kanıtlanmış durumda.
- **Hesapları ai-engine içine koymak:** tek servis, daha az kurulum. Kaybetti: mimari sorumlulukları
  ayırıyor (`docs/architecture.md`); hassas alan kodunu video/LLM koduyla aynı dağıtıma bağlar.
- **Hazır kimlik sağlayıcı (Auth0, Clerk, Supabase Auth):** Kaybetti: dış hizmet ve sır yönetimi
  getirir, OAuth'u kapsam dışı bırakma kararıyla (spec 0008) çelişir; maliyet ve veri yerleşimi
  ayrıca karar ister.

## Revisit triggers
- OAuth / sosyal giriş ya da kurumsal SSO kapsama girerse (hazır sağlayıcı yeniden değerlendirilir).
- Mobil yeniden açılırsa ve token taşıma modeli çerez dışına çıkarsa.
- pydantic ↔ Zod sözleşme farkları tekrarlayan hata üretirse (şema üretimi değerlendirilir).
