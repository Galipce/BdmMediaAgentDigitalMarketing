# ADR 0002 — Ürün yönü: açık pazar yerinden çok şirketli pazarlama yönetimine geçiş

- Status: Accepted
- Date: 2026-11-28

## Context
0001–0009 ürünü, herkesin **Brand** ya da **Creator** rolüyle kayıt olduğu açık bir pazar yeri olarak
kurdu: marka brief açar, creator başvurur, marka atar, creator teslim eder. Ürün sahibi
(Galip Badem) 2026-11-28'de asıl ihtiyacı netleştirdi:

- Kendi şirketlerinin pazarlamasını uçtan uca yönetmek. İlk iki şirket:
  - **thedidivibe** — bir Instagram creator hesabı; markalarla iş birliği bulmak, konuşmak ve anlaşmak.
  - **Badem Kahvaltı ve Gözleme Evi** — yerel işletme; sosyal medya (story, gönderi, reels),
    Google İşletme Profili ve pazarlama yönetimi. Bilgi, görsel ve videoları ürün sahibi sağlar.
- Bugün 2–3 kullanıcı tüm şirketleri yönetecek; kullanıcı bazlı yetkiler olacak, şirketler
  yetkiye göre birbirinin şablonlarını görebilecek.
- Önce kendi şirketlerinde denenecek, sonra SaaS'a dönüştürülecek.

Dış platform kısıtları (ilgili spec'te güncel dokümanla yeniden doğrulanır):
- Instagram'ın resmi mesaj API'si yalnızca hesaba önce yazmış kişilere, belirli bir zaman
  penceresinde cevap vermeye izin verir; markaya ilk DM'i (soğuk DM) otomatik atmak resmi yoldan
  mümkün değildir. Resmi olmayan otomasyon platform kurallarını ihlal eder ve hesabın
  kapatılması riskini taşır.
- Instagram'a paylaşım (gönderi, carousel, reels, story) resmi API ile Business/Creator hesap +
  bağlı Facebook sayfası üzerinden yapılabilir; günlük sınır vardır.
- Google İşletme Profili API'si Google'ın erişim onayını ister (gün–hafta sürebilir).
- Gmail API ile kendi hesabımızdan gönderim ve gelen kutusu okuma mümkündür.

## Decision
Ürünü **organizasyon → şirketler (çalışma alanları) → üyeler ve şirket bazlı roller** modeline
taşıyoruz. Bugünkü genel Brand/Creator kayıt rolü kaldırılır. Şirketlerin verisi birbirinden
izoledir; paylaşım (örn. şablonlar) yalnızca açık yetkiyle olur. Dışarıya giden her içerik
(e-posta, DM, paylaşım, yorum cevabı) **insan onayından geçmeden gönderilmez**. Instagram DM'de
sistem markaya özel mesajı hazırlar; gönderimi kullanıcı elle yapar.

Not (2026-12-15): Bu sıranın yerini ADR 0010 aldı (Creator x Marka önce; uçtan uca sosyal medya
yönetimi). Aşağıdaki liste kayıt olarak kalır.

Yol haritası (öncelik: önce thedidivibe, sonra Badem Kahvaltı; her biri kendi spec'iyle):
1. 0010 — Şirketler ve yetkiler
2. 0011 — thedidivibe iş birliği hattı: aday markalar, anlaşma durumu, AI ile markaya özel
   e-posta ve DM taslağı, onay, DM'i kopyalayıp elle gönderme (bugünkü brief akışı buna dönüşür)
3. 0012 — Gmail bağlantısı: onaylı e-posta gönderimi, gelen cevapların hatta düşmesi, cevap taslağı
4. 0013 — Medya kütüphanesi (şirket başına görsel/video)
5. 0014 — AI içerik stüdyosu: story/gönderi/reels metni, görsel/video üretim promptları, marka sesi
6. 0015 — Onay kuyruğu + Instagram planlama ve yayın (önce Badem Kahvaltı)
7. 0016 — Google İşletme Profili: gönderi, yorumlara onaylı cevap
8. 0017 — Video şablonları ve editör: şirkete özel şablonlar, yetkiye göre şirketler arası paylaşım
   (ürün sahibinin göndereceği video skill örnekleriyle tasarlanır)
9. Sonra: dil desteği (TR/EN), ödeme/fatura takibi, SaaS açılışı

Not (2026-12-10, spec 0014 G-9): Numaralar kaydı; sıra geçerli. Madde 2, spec 0012 (marka hattı) ve
0013 (AI taslağı) olarak ikiye bölündü; Gmail bağlantısı 0014 oldu, sonraki maddeler de birer kayar.

Önceki planlardaki "0010 web AI motoruna bağlanır" ve "0011 dil desteği" bu sıranın içinde
yeniden yer alır (AI bağlantısı 0011/0014'e, dil desteği sona). `specs/done/` altındaki eski
atıflar değiştirilmez.

## Consequences
- Kazanç: ürün gerçek kullanımla (iki şirket) doğrulanır; "organizasyon = SaaS müşterisi"
  olduğundan SaaS'a geçiş aynı modelin üzerine kurulur. Hesap, oturum, Postgres, eşzamanlılık ve
  erişilebilirlik altyapısı (0008/0009) aynen kalır.
- Bedel: Brand/Creator rol modeli ve brief ekranları yeniden şekillenir; 0009 testlerinin bir kısmı
  yeni modele taşınır. `docs/domain.md`, `docs/architecture.md`, `docs/security.md` güncellenir.
- Dış hesap bağlantıları (Gmail, Meta, Google) yeni bir hassas alan getirir: OAuth token'ları ve
  marka iletişim bilgileri (kişisel veri) korunmalıdır.
- DM gönderimi elle kaldığı için thedidivibe iş birliği hattı tam otomatik değildir; bu bilinçli
  bir risk tercihidir.

## Alternatives considered
- **Pazar yerini koru, yeni modülleri üstüne ekle:** kısa vadede daha az değişiklik. Kaybetti: iki
  ayrı kullanıcı/rol modeli yan yana yaşar; SaaS'a geçişte borç büyür; ürün sahibinin ihtiyacı
  açık pazar yeri değil.
- **Instagram DM'i resmi olmayan otomasyonla göndermek:** tam otomatik hat. Şimdilik kaybetti:
  platform kuralı ihlali ve thedidivibe hesabının kapatılma riski. Ürün sahibi ileride yeniden
  değerlendirmek istedi; değerlendirilirse ayrı bir ADR ile, riskleri yazılı olarak karara bağlanır.

## Revisit triggers
- Meta resmi API'si ilk temas mesajına izin verirse ya da DM otomasyonu ayrı ADR ile ele alınırsa.
- SaaS'a açılış kararı (organizasyonlar arası faturalama, kayıt modeli).
- Google İşletme Profili API erişimi reddedilirse (0016 kapsamı değişir).
