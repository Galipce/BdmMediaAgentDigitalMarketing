# ADR 0011 — Instagram bağlantısı Meta'nın birleşik girişiyle (Unified Login)

- Status: Accepted — madde 1–2 ADR 0014 ile genişletildi (Facebook sayfası, izin listesi, her şirket türü)
- Date: 2026-12-16

## Context
ADR 0009, creator'ın Instagram bağlantısını "Instagram API with Instagram Login" üzerine kurdu (madde
1–3: iki `instagram_business_*` izni, 60 günlük uzun ömürlü token ve her kullanımda yenileme,
`graph.instagram.com`). Spec 0018'in Meta kurulumunda (2026-12-16) yeni oluşturulan uygulamanın
panelinde şu çıktı: "API setup with Instagram login is not available for newer apps. Your app uses API
setup with Unified login instead." Instagram Login'in yetki adresi yeni uygulamalara "Invalid platform
app", Facebook diyaloğundaki `scope` listesi "Invalid Scopes" döndürüyor (açık kaynak projelerdeki
raporlar). Yani 0018'in bağlantı katmanı bu uygulamayla çalışmaz; analiz, AI'a giden veri ve saklama
kuralları (ADR 0009 madde 4–6) bundan etkilenmez.

Meta'nın belgesine göre (developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login,
2026-12-16 okundu) birleşik giriş Facebook Login for Business üzerine kuruludur; müşteri Instagram ya da
Facebook ile girer; Facebook sayfası gerekmez, işletme portföyü gerekir. Giriş adresi
`facebook.com/dialog/oauth` + `client_id`, `config_id`, `redirect_uri`, `response_type=code`; izinler
istekten değil paneldeki yapılandırmadan gelir. Kod `graph.facebook.com/<sürüm>/oauth/access_token` ile
Meta uygulama kimliği ve sırrına karşı değiştirilir; dönen erişim bilgisi bir "Business Integration System
User Access Token"dır (işletme portföyüne aittir, giren kişiye değil), süresi yapılandırmada seçilir,
yenileme akışı yoktur. Hesap `GET /me/assigned_instagram_accounts?fields=id,username` ile bulunur; okumalar
`graph.facebook.com/<IG hesabı>/…` üzerinden yapılır. Dönüş adresi HTTPS olmak zorundadır. Belgede yazmayan
ve gerçek kurulumda doğrulanacaklar: yapılandırmadan mesaj izninin çıkarılıp çıkarılamadığı, sunulan süre
seçenekleri, `business_management`ın hesap bulmak için gerekip gerekmediği, kitle dağılımının bu token ile
gelip gelmediği.

## Decision
ADR 0009'un 1–3. maddelerinin yerine:
1. Bağlantı Meta'nın birleşik girişiyle yapılır. Panel, yapılandırma kimliğiyle (`INSTAGRAM_CONFIG_ID`)
   giriş adresi üretir; `scope` göndermez. Yapılandırmanın izinleri yalnızca `instagram_basic`,
   `instagram_manage_insights` ve (hesap bulmak için gerekiyorsa) `business_management`'tır; mesaj, yorum,
   yayın ve reklam izinleri yapılandırmadan çıkarılır. Panel, dönüşte verilen izinleri ve token bilgisini
   Meta'nın `debug_token` ucuna (uygulama erişim bilgisiyle) sorarak doğrular; eksik izin bağlantıyı reddeder.
2. Bağlanan hesap `/me/assigned_instagram_accounts`'tan okunur; tam bir hesap yoksa (sıfır ya da birden
   fazla) bağlantı sabit sebep koduyla reddedilir. Profesyonel olmayan hesap Meta'nın `#10` hata
   koduyla tanınır ve reddedilir.
3. Saklanan tek erişim bilgisi bu token'dır; ADR 0005'in şifrelemesiyle (sağlayıcı `instagram` + şirket
   kimliği AAD), Meta'nın bildirdiği bitiş zamanıyla (süresizse boş). Token yenilenmez; süresi dolan,
   çözülemeyen ya da Meta'nın reddettiği token bağlantıyı "koptu" yapar ve Yönetici yeniden bağlar.
   Yapılandırmada 60 güne en yakın süreli seçenek seçilir; yalnızca süresiz sunulursa kabul edilir.
4. Dönüş adresi HTTPS'tir. Yerel geliştirmede panel, sabit adresli bir HTTPS tünelinden açılır; dönüş
   sayfası panele göreli adresle yönlendirdiği için oturum çerezi aynı adreste kalır. Webhook kurulmaz.
5. ADR 0009'un 4–6. maddeleri (Instagram'dan okunan alanlar, AI'a giden alanlar, saklanan yalnızca son
   analiz, aktarım kararı) aynen geçerlidir; okumalar artık `graph.facebook.com` üzerinden yapılır.

## Consequences
- Bağlantı bu uygulamayla çalışır; Meta'nın yeni özellikleri yalnızca birleşik girişe geldiği için yol
  haritasındaki sonraki işler (yayın, yorum, Facebook) aynı girişi genişletebilir (yeni izin = yeni karar).
- İşletme portföyü bir önkoşul olur (insanın kurulumu).
- Token yenilenmediği için ADR 0009'daki yenileme mantığı ve "analizi yenileyerek uzatın" yolu kalkar;
  bağlantı yalnızca yeniden bağlamayla uzar. Süresiz token seçilirse sızıntının etkisi zamanla sınırlanmaz;
  koruma (AES-GCM + AAD, loglanmaz, kaldırınca silinir) ve Meta işletme ayarlarından erişimi kaldırma
  talimatı bunu karşılar. Panelden kaldırma Meta'daki erişimi kendiliğinden geri almaz.
- `business_management` gerekirse panel hesabın işletme varlıklarını görme yetkisi alır; kullanılan tek
  çağrı hesap bulmaktır. Gerekmediği doğrulanırsa yapılandırmadan çıkarılır.
- `services/api` artık `graph.facebook.com`'a çıkar; `graph.instagram.com` ve `api.instagram.com`
  çağrıları kalkar. Facebook Graph'ın IG Media alanları açıklamayı ve Reels ayrımını verdiği için spec
  R-7a'daki eksik alan yolu büyük olasılıkla tetiklenmez; güvenlik ağı olarak kalır.
- Yerel geliştirmede bir tünel aracı gerekir (adres değişirse Meta'daki dönüş adresi de değişir).

## Alternatives considered
- **Instagram Login'de kalmak:** bu uygulamada sunulmuyor; daha önce oluşturulmuş bir uygulama
  kullanmak geçici bir çıkış olurdu ve Meta yeni özellikleri yalnızca birleşik girişe veriyor.
- **Klasik Facebook Login (`scope` ile):** yeni uygulamalarda Instagram izinleri "Invalid Scopes" ile
  reddediliyor; ayrıca Facebook sayfası ister.
- **Panelin "Generate access tokens" düğmesiyle elle token alıp `.env`'e koymak:** geliştirme modunda
  denemek için yeter ama ürün akışı değil; token panelin dışında elde dolaşır.

## Revisit triggers
- Meta, birleşik girişte kullanıcı token'ı ya da yenileme akışı sunduğunda.
- Yapılandırma mesaj iznini zorunlu tutarsa (izinler genişler — insan kararı).
- Başka creator'lar bağlanacağında (Advanced Access, uygulama incelemesi, Live mod).
- Panel internete açıldığında (sabit HTTPS adresi, Meta veri silme callback'i — ADR 0009).
