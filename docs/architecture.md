# Architecture

## System overview
BDM Media Digital Marketing, bir organizasyonun birden çok şirketinin (örn. creator hesabı thedidivibe, yerel işletme Badem Kahvaltı) pazarlamasını uçtan uca yöneten, yapay zeka destekli çok platformlu bir dijital pazarlama ve video kurgu sistemidir (ADR 0002): marka iş birliği iletişimi, içerik üretimi, sosyal medya ve Google İşletme Profili yönetimi. Dışarıya giden her içerik insan onayından geçer. Önce ürün sahibinin şirketlerinde denenir, sonra SaaS olur.
Sistem, monorepo mimarisi altında:
1. İçerik üreticileri için mobil öncelikli bir stüdyo (`apps/mobile` - React Native Expo),
2. Marka ve ajanslar için yönetim paneli (`apps/web` - Next.js 15),
3. Ağır video işleme (FFmpeg), sesli komut çözümleme (Whisper STT) ve LLM ajanlarını yöneten yapay zeka arka ucu (`services/ai-engine` - Python FastAPI)
olarak yapılandırılmıştır. Önizlemeler istemci tarafında sıfır gecikmeyle (WebGL/Canvas) simüle edilirken, nihai yüksek çözünürlüklü video render işlemleri Redis kuyruğu üzerinden sunucuda gerçekleştirilir.

## Modules / components and ownership

| Module | Single responsibility | Owns |
|---|---|---|
| `apps/mobile` | (Ertelendi — kendi spec'iyle döner) İçerik üreticisi mobil deneyimi: kamera çekimi, sesli komut yakalama, anlık timeline önizlemesi ve story üretimi. | Yerel taslaklar, mikrofon/kamera oturumu, mobil istemci durumu. |
| `apps/web` | Ekip paneli: şirket seçimi, marka iş birliği hattı, içerik ve paylaşım yönetimi, video revizyonları ve onay süreçleri (ADR 0002). | Web UI oturumu, kampanya arayüz durumu. |
| `services/ai-engine` | Ses/STT (Whisper), LLM ajan mantığı, video kurgu motoru (FFmpeg) ve niş şablon render. Dil modeli çağrılarının tek yeri (ADR 0004): Anthropic SDK ile Claude Opus 5.5; spec 0013'ten beri iç uç `POST /internal/v1/outreach/draft`, spec 0018'den beri `POST /internal/v1/creator/analysis` (`X-Internal-Token`, yalnızca `services/api` çağırır). | Video render işleri, transkriptler, şablon kütüphanesi, AI istemleri; `ANTHROPIC_API_KEY` yalnızca burada. |
| `services/api` | Kimlik doğrulama, organizasyon/şirket/üye yönetimi, şirket rolleri ve izolasyon, oturum yönetimi (ADR 0001: FastAPI + PostgreSQL 16 + SQLAlchemy 2 + Argon2id + JWT HttpOnly çerezler). | Kullanıcılar, oturumlar (sessions), giriş kilidi; organizasyon (tek satır, kurulum komutu `python -m app.setup_cli init-org`), şirketler, organizasyon üyelikleri ve şirket rolleri (spec 0010: rol ve şirket erişimi her istekte veritabanından okunur, `app/access.py`; görünmeyen şirket = var olmayan şirket, 404 `WORKSPACE_NOT_FOUND`); creator türü şirketlerin marka hattı (spec 0012: `brands` ve değiştirilemez `brand_stage_events` tabloları, `app/routes_brands.py`, alan kuralları ve anahtarlar `app/brand_rules.py`; yerel işletme türü şirkette her marka isteği 404 `BRAND_NOT_FOUND`, markalar silinmez); şirketin Gmail bağlantısı ve onaylı e-postanın gönderimi (spec 0014, ADR 0005: `gmail_connections` — refresh token AES-256-GCM ile şirkete bağlı şifreli, anahtar `EXTERNAL_TOKEN_KEY` yalnızca burada; tek kullanımlık `oauth_states`; `app/routes_gmail.py`, `app/gmail_client.py`, gönderim `routes_outreach.py` `/send`, `/mark-sent`; gelen cevap kontrolü spec 0016 / ADR 0006: `app/routes_replies.py` `/gmail/replies/check`, kurallar `app/reply_rules.py`, şirket başına `reply_checks`); marka başına AI iletişim taslakları (spec 0013: `outreach_drafts`, günlük hak `outreach_daily_usage`, `app/routes_outreach.py`; modele gidecek alanları yalnızca `app/outreach_rules.model_input` seçer; ai-engine'e `app/ai_client.py` ile `AI_ENGINE_URL` + `AI_ENGINE_TOKEN`); creator türü şirketin Instagram bağlantısı ve creator analizi (spec 0018, ADR 0009 + ADR 0011: `instagram_connections` — Meta'nın işletme sistem kullanıcısı token'ı aynı şifrelemeyle, yenilenmez; `creator_analyses` yalnızca son analiz, `creator_analysis_runs` tek çalışan analiz, günlük hak `creator_analysis_daily_usage`; `app/routes_instagram.py`, `app/instagram_client.py`, `app/routes_creator.py`, modele gidecek alanlar ve sayılar `app/creator_rules.py`), veritabanı kayıtları. 0009 brief'leri 0012'de kodu ve verisiyle kalktı (`0004_drop_briefs`). |
| `packages/shared` | Web ve Mobil arasında paylaşılan Zod şemaları, veri modelleri ve API istemci tipleri. | Ortak TypeScript tip tanımları ve doğrulama kuralları. |

## Communication rules
- `apps/mobile` ve `apps/web`, arka uç ile yalnızca REST API ve WebSocket (canlı mesajlaşma ve render ilerlemesi için) üzerinden haberleşir.
- `apps/web` tarayıcıya yalnızca kendi kökenini gösterir; `/api/auth/*`, `/api/me`, `/api/me/*`, `/api/org/*`, `/api/workspaces`, `/api/workspaces/*` (markalar dahil: `/api/workspaces/{id}/brands*`; Gmail bağlantısı `/api/workspaces/{id}/gmail*`) ve Google dönüşü `/api/oauth/google/callback` ile Instagram dönüşü `/api/oauth/instagram/callback` istekleri Next `rewrites` ile `services/api` servisine iletilir (spec 0008, 0010, 0012, 0014, 0018). Açık kayıt yoktur: kullanıcıyı yalnızca organizasyon sahibi üye olarak ekler (spec 0010). Marka aşamasını değiştiren istek marka satırını kilitler (`SELECT … FOR UPDATE`) ve istemcinin gördüğü aşamayı (`expectedStage`) karşılaştırır; farklıysa 409 `BRAND_STAGE_CHANGED` (spec 0012 R-9). Marka adı ve Instagram adı benzersizliği veritabanındaki tekil indekslerle sağlanır.
- `services/api` → `services/ai-engine` iç çağrısı (yalnızca AI iletişim taslağı, spec 0013 / ADR 0004): iç ağdan `POST /internal/v1/outreach/draft`, `X-Internal-Token` başlığıyla (iki tarafta da kırpılır; 32 karakterden kısa değer "ayarlanmamış" sayılır, istek reddedilir), 30 sn zaman aşımıyla. Gövde yalnızca `outreach_rules.model_input` ile kurulur; örneği `services/contracts/outreach-draft-request.json`'dadır ve iki servisin testi de onu okur. Modelin cevabı güvenilmez metindir: iki tarafta da sınır ve karakter (NUL, tek başına surrogate, konuda satır sonu) denetiminden geçmeden kaydedilmez. Model sağlayıcısına yalnızca `services/ai-engine` gider.
- `services/api` → Google (spec 0014 / ADR 0005): OAuth token ucu, izin geri alma, Gmail `messages.send` ve (spec 0016 / ADR 0006) panelin gönderdiği yazışmalar için `threads.get` `format=metadata`, `httpx` ile 30 sn zaman aşımıyla. Cevap kontrolü şirket başına dakikada bir Gmail'e gider; `reply_checks` satırı kısa kilitle alınır, Google beklenirken kilit tutulmaz. Yalnızca `services/api` dış hesaplara gider; kısa ömürlü erişim token'ı saklanmaz. Google dönüşü (`/api/oauth/google/callback`) oturum çerezi taşımaz: web middleware'i bu tek yolu geçirir, API kimliği tek kullanımlık `state` satırından okur ve rolü o anda yeniden kontrol eder. Gönderim taslak satırını kilitleyip `sending` durumunu Google çağrısından ÖNCE commit eder; aynı taslak en fazla bir kez gider.
- `services/api` → Meta (spec 0018 Revision 2 / ADR 0011, birleşik giriş): `graph.facebook.com` (kod → token, `debug_token` ile izin ve bitiş, `/me/assigned_instagram_accounts` ile hesap, IG hesabının profili, son 50 gönderisi ve istatistikleri), `httpx` ile; giriş sayfası `www.facebook.com/dialog/oauth` (yapılandırma kimliğiyle). Dönüş adresi HTTPS olmak zorundadır; yerelde panel sabit adresli bir HTTPS tünelinden açılır. Bir creator analizi tek eşzamanlı istektir ve en fazla 90 sn sürer; `creator_analysis_runs` satırı aynı anda tek analizi sağlar, Instagram ve AI beklenirken kilit tutulmaz; sonuç yazılmadan önce bağlantının hâlâ aynı hesap olduğu kontrol edilir. Ham Instagram verisi yalnızca istek boyunca bellekte durur.
- Video işleme ve transkripsiyon gibi ağır işlemler senkron HTTP yerine Redis kuyruğu (Celery/Arq) üzerinden asenkron işletilir.
- İstemciler (Web/Mobile) doğrudan S3/R2 depolamasına erişemez; yükleme ve indirmeler sunucu tarafından üretilen süreli imzalı URL'ler (Presigned URLs) ile yapılır.

## Forbidden dependencies (make them testable)
- `apps/mobile` ve `apps/web` hiçbir koşulda doğrudan veritabanına bağlanamaz veya sunucu tarafı gizli anahtarlarını (`SECRET_KEY`, LLM API anahtarları) içeremez.
- `services/ai-engine`, istemcilerden gelen ham metinleri doğrudan işletim sistemi komut satırına parametresiz iletemez; tüm FFmpeg komutları doğrulanmış argüman listeleriyle çalıştırılır.
- Modüller arası veri transferinde doğrulanmamış ham JSON kullanılamaz; TypeScript tarafında Zod, Python tarafında Pydantic modelleri zorunludur.

## Deployment (spec 0021, ADR 0013)
- Panel ev sunucusunda (192.168.1.111) Compose projesi `bdm` olarak çalışır: `db` (PostgreSQL 17),
  `api`, `ai-engine`, `web`, `ngrok`; her birinin bellek üst sınırı vardır, sunucu açılınca kendiliğinden
  döner. Ev ağına yalnızca `web` açılır (`3100`, tanı için); HTTPS adresi `ngrok` kapsayıcısıdır.
  Veritabanı, API ve ai-engine yalnızca Compose ağında görünür. API, istemci adresini yalnızca `web` ve
  `ngrok`'un sabit adreslerinden gelen `X-Forwarded-For` ile okur (`TRUSTED_PROXIES`).
- Kalıplar CI'da derlenir (`.github/workflows/images.yml`, `deploy/docker/*.Dockerfile`) ve GHCR'da durur;
  sunucu derlemez. Sunucu `deploy/bdm.sh` ile yeni `:main` sürümünü kendisi çeker (crontab): yedek →
  göç → yenileme → sağlık; olmazsa önceki sürüm. Dışarıdan sunucuya yönetim bağlantısı yoktur. Bir
  sürümün `compose.yml` ve `bdm.sh` dosyaları o sürümün API kalıbındadır (`/deploy/`). Adımlar:
  `docs/deploy.md`.
- Göçler ileri gider, geri alınmaz; bu yüzden her göç bir önceki sürümün koduyla çalışabilecek şekilde
  (geriye uyumlu) yazılır.

## Deliberately out of scope
- Canlı yayın (live streaming) anlık video kurgusu (v1 kapsamı dışıdır; yüklenen veya çekilen videolar işlenir).
- Otomatik reklam bütçesi harcama/kart çekimi (bütçe onayları her zaman marka tarafından manuel onaylanır).
- Masaüstü yerel uygulama (Electron/Tauri) ilk aşamada kapsam dışıdır; web ve mobil tam olarak tamamlandıktan sonra değerlendirilecektir.
