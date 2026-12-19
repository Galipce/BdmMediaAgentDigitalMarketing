# ADR 0014 — Meta bağlantısı: Facebook sayfası, kullanılan izinler ve her şirket türü

- Status: Accepted — paylaşım izinleri (`instagram_content_publish`, `pages_manage_posts`) ADR 0015 ile kullanılmaya başlandı
- Date: 2026-12-18

## Context
ADR 0011 madde 1, Meta birleşik girişini yalnızca creator şirketinin Instagram hesabı için kurdu:
yapılandırmada `instagram_basic`, `instagram_manage_insights` ve gerekirse `business_management`; hesap
`/me/assigned_instagram_accounts`'tan. Spec 0022 bağlantıyı her şirket türüne açıyor (Badem Kahvaltı gibi
yerel işletmeler dahil) ve Instagram hesabının yanına bir Facebook sayfası ekliyor (R-1…R-12). Bunun için
sayfanın nereden okunacağı, hangi izinlerin kabul edileceği ve bir hesabın/sayfanın kaç şirkete
bağlanabileceği kararı gerekiyor.

Belgeden okunanlar (developers.facebook.com, 2026-12-18 okundu):
- Birleşik girişin token'ı bir "Business Integration System User Access Token"dır; izinler yapılandırmadan
  gelir (ADR 0011).
- Sayfa listesi `pages_show_list`, sayfanın takipçi sayısı (`followers_count`) ve temel alanları
  `pages_read_engagement` ister. Instagram hesabının `followers_count` alanı `instagram_basic` ile gelir.
- İşletme portföyündeki sistem kullanıcılarına atanmış sayfalar `GET /<sistem kullanıcısı>/assigned_pages`
  ile listelenir; kişisel kullanıcı token'ında aynı iş `GET /me/accounts` ile yapılır.
- `debug_token` cevabı verilen izinleri (`scopes`) ve izin başına hedef varlıkları (`granular_scopes[].target_ids`)
  döndürür.

Belgede yazmayan ve VERIFY'da sunucuda gözlenecekler (plan 0022 O-1…O-3): birleşik giriş token'ında
`/me/assigned_pages`'in gerçekten sayfayı verdiği, sayfa `followers_count`'unun bu token ile okunup
okunmadığı (yoksa ayrı bir sayfa token'ı gerekir), yapılandırmanın okuma izinleri dışında izin ekleyip eklemediği
(gözlendi: ekliyor — spec 0022 Revision 2, madde 2).

## Decision
ADR 0011 madde 1–2'yi genişletir (madde 3–5 aynen geçerli):
1. **Her şirket türü.** Meta bağlantısını creator ve yerel işletme şirketlerinin Yöneticisi kurar; şirket başına
   bir bağlantı, içinde en fazla bir Instagram hesabı ve en fazla bir Facebook sayfası, en az biri. Analiz ve
   marka önerisi creator'a özel kalır.
2. **Kullanılan izinler (spec 0022 Revision 2, 2026-12-19).** Panelin kullandığı izinler yalnızca
   `instagram_basic`, `instagram_manage_insights`, `business_management`, `pages_show_list`,
   `pages_read_engagement`, `public_profile` (`READ_PERMISSIONS`). `debug_token`'ın bildirdiği başka izinler
   (yayın, yorum, mesaj, reklam ya da başka) bağlantıyı engellemez: istemci yalnızca GET okuma uçlarını
   çağırır, fazla izinlerin yalnızca adları log'a yazılır (`extra_permissions=`), erişim bilgisi hiçbir zaman.
   İlk karar (fazla izinde ret, `permission_not_allowed`) sunucu VERIFY'ında Meta yapılandırma daraltılsa da
   fazla izin verdiği ve bağlantı hiç kurulamadığı için bırakıldı; kullanılmayan yetki taşıyan şifreli token
   kabul edilen risktir (B-079). Instagram hesabı
   için `instagram_basic` + `instagram_manage_insights`, sayfa için `pages_show_list` + `pages_read_engagement`
   gereklidir; seçilen varlığın gerekli izni yoksa `missing_permission`.
3. **Sayfanın kaynağı.** Sayfa `GET /me/assigned_pages?fields=id,name` ile okunur. Cevap beklenen biçimde
   değilse (liste değil, `id`/`name` eksik) kayıt yazılmaz ve `failed` döner; birden fazla sayfa
   `many_accounts`, hiç hesap ve sayfa yoksa `none_selected`.
4. **Sayfa token'ı saklanmaz.** Sayfa adı ve takipçi sayısı birleşik giriş token'ıyla okunur; saklanan tek
   erişim bilgisi yine bu token'dır (ADR 0011 madde 3). Takipçi sayıları ekran açılınca okunur, saklanmaz;
   okunamazsa "—" gösterilir ve bağlantı durumu değişmez. Meta'nın token'ı reddetmesi (code 190) bağlantıyı
   "koptu" yapar; geçici hatalar (5xx, zaman aşımı, code 1/2/4/17) yapmaz.
5. **Tek şirket.** Bir Instagram hesabı ya da Facebook sayfası paneldeki yalnızca bir şirkete bağlanabilir;
   veritabanında `ig_user_id` ve `page_id` için tekil indeks vardır. Başka şirkete bağlı varlık
   `account_elsewhere` ile reddedilir; diğer şirketin adı söylenmez.

## Consequences
- Yerel işletmeler (Badem Kahvaltı) kendi Instagram hesabını ve sayfasını bağlayabilir; yol haritasındaki
  okuma/yayın işleri bu bağlantının üstüne kurulur (yeni izni kullanmak = yeni karar, madde 2 genişler).
- Okuma izinleri dışında izin içeren bir Meta yapılandırması bağlantıyı engellemez (Revision 2): panel bu
  izinleri kullanmaz, adlarını log'a yazar; saklanan şifreli token kullanılmayan yetki taşıyabilir (B-079).
  Yayın ya da yorum işi geldiğinde yeniden bağlama gerekmez.
- Sayfa token'ı saklanmadığı için yeni bir şifreli alan ve sızıntı yüzeyi yok. Bedeli: Meta sayfa
  takipçisini yalnızca sayfa token'ıyla veriyorsa sayfa sayısı hep "—" görünür. Bu VERIFY O-3'te çıkarsa
  plana amendment yazılır (sayfa token'ı şifreli saklanır, migration değişir).
- `/me/assigned_pages` birleşik giriş token'ında sayfa döndürmezse sayfa bağlanamaz; varsayım belgeye
  dayanıyor ama bu token türü için açıkça yazılı değil. VERIFY O-2'de görülür; çıkarsa aday `granular_scopes`
  hedefleri ya da `/me/accounts`'tur (amendment).
- Hesap/sayfa → tek şirket kuralı aynı kişinin iki şirkette aynı sayfayı izlemesini engeller; şimdiki tek
  kullanıcılı kurulumda bedeli yok.

## Alternatives considered
- **Sayfayı `debug_token` `granular_scopes[].target_ids`'ten okumak:** ek çağrı gerektirmez ama sayfa adını
  vermez ve izin başına hedef listesinin biçimi token türüne göre değişebiliyor; adı okumak için yine sayfa
  çağrısı gerekir. Yedek aday olarak kalır.
- **`/me/accounts`:** kişisel kullanıcı token'ı için belgelenmiş; sistem kullanıcısı token'ında belgelenmemiş.
  Yedek aday.
- **Sayfa token'ını baştan almak ve saklamak:** sayı okuması için gerekebilir ama gerekmediği bir durumda
  ikinci bir gizli bilgi saklamak olur; önce gerekip gerekmediğini gözlemek daha az risk.
- **Fazla izinde reddetmek (ilk karar, Revision 2 ile bırakıldı):** en az yetki sağlar ama gerçek Meta
  yapılandırmasında bağlantı hiç kurulamadı; ürün sahibi yayın/yorum işine hazırlık için fazla izni kabul etti.

## Revisit triggers
- VERIFY O-2/O-3: sayfa uç ya da takipçi okuması varsayımdan farklı çıkarsa.
- Yayın, yorum ya da mesaj işi geldiğinde (`READ_PERMISSIONS` dışındaki izin kullanılmaya başlar — yeni spec,
  insan kararı).
- Bir varlığın birden fazla şirkete bağlanması gerçek bir ihtiyaç olursa.
