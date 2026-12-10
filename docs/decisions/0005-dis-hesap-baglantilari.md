# ADR 0005 — Dış hesap bağlantıları

- Status: Accepted
- Date: 2026-12-10

## Context
Spec 0014 şirketin Gmail hesabını panele bağlıyor. Yol haritasındaki Meta (Instagram) ve Google
İşletme Profili bağlantıları da aynı soruları soracak: OAuth akışı hangi serviste çalışır, hesap
adına iş yapmayı sağlayan uzun ömürlü erişim bilgisi (refresh token) nerede ve nasıl saklanır,
bir şirketin bilgisi başka bir şirketin işinde kullanılamaz nasıl olur. Kısıtlar: web
paketinde sunucu sırrı olamaz (architecture, Forbidden dependencies); oturum çerezleri
`SameSite=Strict` (security A07) olduğu için Google'dan dönen siteler arası istek çerez taşımaz;
rol ve şirket erişimi her istekte veritabanından okunur (spec 0010).

## Decision
Dış hesap bağlantılarının hepsi `services/api`'dedir: OAuth (yetkilendirme kodu + PKCE, tek
kullanımlık ve 10 dakikalık `state`), bağlantı kaydı ve sağlayıcı çağrıları burada yapılır. Uzun
ömürlü erişim bilgisi yalnızca AES-256-GCM ile şifreli saklanır; anahtar yalnızca `services/api`
ortamındaki `EXTERNAL_TOKEN_KEY`'dir ve şifreleme şirket kimliğini ek doğrulanmış veri (AAD) olarak
bağlar. Kısa ömürlü erişim token'ı saklanmaz, her işte yenilenir. Bağlantı şirkete aittir (şirket
başına sağlayıcı başına bir kayıt); bağlayan üye yalnızca kayıttır.

## Consequences
- Bir şirketin şifreli bilgisi başka şirketin satırına kopyalansa bile çözülemez (AAD); izolasyon
  hem sorguda hem kriptoda sağlanır.
- Anahtar kaybolursa bütün bağlantılar kopar ve yeniden bağlanır; veri kaybı yok, iş kaybı var.
  Anahtar dönüşümü (rotation) bu kararla gelmez: kayıt bir `key_id` taşır, dönüşüm ayrı iştir.
- Google'dan dönüş (callback) oturum çerezi taşımaz; kimlik `state` satırından gelir ve rol o anda
  veritabanından yeniden okunur. Panel'e dönüş, çerezin gitmesi için kendi kökenimizden başlatılan
  bir yönlendirmeyle yapılır.
- Her işte token yenileme bir ağ çağrısı ekler (~yüz ms); ölçek gelince önbellek ayrıca karar ister.
- `services/api` artık dış ağa çıkar (Google); 0013'te dış ağa yalnızca ai-engine çıkıyordu.
- Yeni bağımlılık: `cryptography` (tam sürümle sabit).

## Alternatives considered
- **Token'ı ai-engine'de tutmak:** ai-engine dil modeli ve video için; dış hesap işini oraya
  koymak iki servise sır dağıtır ve şirket/rol bilgisinin olmadığı yerde izolasyon kurmayı ister.
- **Google istemci kütüphaneleri (`google-auth`, `google-api-python-client`):** iki uç (token,
  `messages.send`) ve bir geri alma için ağır bağımlılık; `httpx` ile doğrudan çağrı test için
  sahte taşıyıcıyla (0013 `ai_client` kalıbı) daha kolay.
- **Veritabanı şifrelemesi (pgcrypto) ya da düz saklama + disk şifrelemesi:** anahtar veritabanına
  ya da sorguya girer; yedekte ve loglarda sızıntı yüzeyi büyür. Uygulama katmanında şifreleme
  anahtarı veritabanından ayrı tutar.
- **Üye başına bağlantı:** spec 0014 C-2 şirket başına seçti; üye ayrılınca iş durmasın.

## Revisit triggers
- SaaS açılışı: anahtar yönetim servisi (KMS) ve anahtar dönüşümü.
- Google uygulama doğrulaması ya da kısıtlı izin sınıfı (posta okuma, 0015).
- Meta ya da Google İşletme bağlantısı bu kalıba uymazsa (ör. sayfa başına token).
- Gönderim hacmi token yenilemeyi darboğaz yaparsa.
