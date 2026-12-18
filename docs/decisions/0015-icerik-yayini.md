# ADR 0015 — İçerik yayını: onayla dondurma, tek uçuş, süreç içi ilerletme

- Status: Accepted
- Date: 2026-12-19

## Context
Spec 0023, şirketin hazırladığı içeriği (gönderi, carousel, reels, hikâye) Yönetici onayıyla Instagram'a ve Facebook
sayfasına yayımlatıyor (BR-5). Meta yayını asenkrondur: Instagram'da önce bir medya konteyneri açılır, video işlenirken
`status_code` yoklanır (belge: dakikada bir, en fazla 5 dk; konteyner 24 sa yaşar), sonra `media_publish` çağrılır;
sayfa reels ve video hikâyesi `start → file_url → finish` ve ardından durum yoklamasıdır. Medya, Meta'nın kendisinin
indirdiği bir adresten verilir. Sunucu belleği dar (ADR 0013; ~1,4 GB boş) ve kalıcı kuyruk/worker yok.

## Decision
1. **Onayla dondurma.** Paylaş = onay. İstek taslağın `version`'ını taşır; uyuşmazsa 409 `CONTENT_CHANGED`. Aynı işlemde
   onaylayan, zaman ve son metin (`final_text`: açıklama + etiketler tek dizge), medya sırası ve kanallar dondurulur;
   Meta'ya yalnızca dondurulan gider.
2. **Tek uçuş.** Kanal başına bir yayın satırı; her Meta adımından önce satır kilidi altında kısa bir kiralama alınır,
   kilit Meta beklenirken tutulmaz. Yayımlayan çağrıdan (IG `media_publish`; sayfa `/photos` yayımlı, `/feed`, reels/hikâye
   `finish`, `/photo_stories`) önce deneme işareti commit edilir; zaman aşımı, kopma ya da 5xx "sonuç bilinmiyor"dur ve
   kendiliğinden tekrar denenmez (Gmail gönderimindeki kalıp, ADR 0006/0007).
3. **Süreç içi ilerletme.** Kalıcı worker yerine: paylaşım isteği süreç içi kısa bir arka plan görevi (≤5 dk) başlatır;
   görev düşerse içerik detayı açıldığında Editör/Yönetici isteği satırı ilerletir. Onaydan (ya da yeniden denemeden) 30 dk
   içinde yayımlanamayan kanal "süresi doldu" olur; içerik saatler sonra habersiz yayımlanmaz. Bu, `docs/architecture.md`'nin
   "uzun iş kuyruğa" kuralından bilinçli bir sapmadır; yayın hacmi küçüktür, sunucu belleği yeni servise yetmez.
4. **Saklanmayanlar.** Sayfa token'ı her paylaşımda sistem kullanıcısı token'ıyla alınır, saklanmaz ve loglanmaz. Medyanın
   süreli bağlantısı (1 sa) çağrı anında üretilir, veritabanına ve loga yazılmaz. Meta'nın ham hata metni saklanmaz,
   sabit sebep koduna çevrilir.
5. **İzinler canlı okunur.** Kanal uygunluğu bağlantının izinlerinden `debug_token` ile okunur (kısa süreli süreç içi
   önbellek; paylaşım anında yeniden). Kullanılan yayın izinleri: Instagram `instagram_content_publish`, sayfa
   `pages_manage_posts` (ADR 0014 madde 2'nin kullanılan izinlerini genişletir; fazla izin kuralı aynen).
6. **Medya dışarı gider.** Paylaşılan medya Meta'ya, AI hazırlığı için küçültülmüş görseller (en fazla 4) ai-engine
   üzerinden modele gider. `docs/security.md`'deki "medya hiçbir dış servise girmez" kuralı bu iki yol için genişler.

## Consequences
- Çift yayın riski "sonuç bilinmiyor" ile insana devredilir; Instagram'da konteyner durumu okunarak kendiliğinden çözülür,
  sayfada karar insanındır.
- Süreç yeniden başlarsa uçuştaki görev düşer; içerik 30 dk içinde açılmazsa yeniden denemek gerekir.
- Facebook sayfası için `pages_manage_posts` yapılandırmaya eklenip bir kez yeniden bağlanılır.
- Instagram yalnızca JPEG görsel kabul eder; PNG/WebP medya Instagram kanalında seçilemez (B-085).

## Alternatives considered
- **Kalıcı worker/kuyruk (Redis, arka plan servisi):** doğru araç ama sunucu belleği dar ve yayın hacmi günde birkaç gönderi.
- **Yalnızca tembel ilerletme (GET'te):** okuma rolünün yayını sürmesi ve geç yayın riski (plan check round 1 M-2, M-3).
- **İzinleri bağlantıda saklamak:** bayatlar ve her şirketin yeniden bağlanmasını gerektirirdi (plan check L-2).

## Revisit triggers
- Planlı yayın (takvim) geldiğinde: kalıcı zamanlayıcı gerekir, madde 3 yeniden ele alınır.
- Yayın hacmi ya da süreç yeniden başlatmaları "süresi doldu"yu sık üretirse.
- Meta geliştirme modunda yayına izin vermezse (plan 0023 O-1): App Review kararı.
