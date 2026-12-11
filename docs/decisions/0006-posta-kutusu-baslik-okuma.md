# ADR 0006 — Posta kutusundan yalnızca başlık okuma (gelen cevaplar)

- Status: Superseded by ADR-0007
- Date: 2026-12-11

## Context
Spec 0016, panelden gönderilen e-postalara gelen cevapları panelde gösterir. Bunun için bağlı
Gmail hesabının posta kutusunu okumak gerekir; ADR 0005'in revisit trigger'ı ("kısıtlı izin
sınıfı (posta okuma)") tetiklendi. Gmail'in okuma izinleri (`gmail.readonly`, `gmail.metadata`,
`gmail.modify`) Google'ın **kısıtlı** (restricted) izin sınıfındadır: yayındaki bir uygulama için
Google'ın uygulama doğrulamasını ve güvenlik denetimini ister. Uygulama test modundadır (0014 C-5;
test kullanıcıları, ~7 günlük bağlantı ömrü). Cevabın metni kişisel veridir ve AI'a aktarılması
KVKK kararı ister (ADR 0004). Google dokümanları (2026-12-11): `gmail.metadata` ile `q` araması
kullanılamaz; `threads.get` yalnızca `format=metadata` (başlıklar, etiketler, kimlikler) döner,
`full`/`raw` reddedilir; izin ekranında kullanıcı izinleri tek tek kaldırabilir ve token yanıtının
`scope` alanı verileni söyler; `threads.get` 40 kota birimi, kullanıcı başına dakikada 6.000.

## Decision
Gmail bağlantısı gönderim iznine ek olarak yalnızca `gmail.metadata` iznini ister. Panel
posta kutusunda arama yapmaz; yalnızca kendi gönderdiği e-postanın Gmail yazışmasını
(gönderim yanıtındaki `threadId`) başlık biçiminde okur. Okunan başlıklardan yalnızca cevap
sayısı, son cevabın gönderen adresi ve zamanı, otomatik yanıt ve teslim edilemedi işaretleri
saklanır; metin, ek, konu ve diğer başlıklar saklanmaz ve loglanmaz. Okuma Editör ya da
Yönetici'nin isteğiyle olur (arka plan işi yok); şirket başına dakikada en fazla bir kez.

## Consequences
- Kazanç: cevap döngüsü panelde kapanır; işlenen kişisel veri en azdır (gövde hiç okunamaz,
  izin bunu Google tarafında da engeller).
- Bedel: eşleştirme yalnızca kayıtlı `threadId` ile olur; bu kararla önce gönderilmiş ve
  "Gönderildi olarak işaretle" ile kapatılan e-postalar izlenemez (arama yok).
- Bedel: mevcut bağlantılar yeniden bağlanana kadar okuyamaz; kullanıcı izin ekranında okumayı
  kaldırabilir — bağlantı yine kurulur, verilen izin kaydedilir ve ekran söyler.
- Bedel: kısıtlı izin, SaaS açılışında Google doğrulaması ve yıllık güvenlik denetimi demektir;
  test modunda bu gerekmez ama izin ekranında "doğrulanmamış uygulama" uyarısı görünür.
- Kota: bir kontrol en fazla 100 yazışma okur (4.000 birim), dakikadaki sınırın altında.

## Alternatives considered
- **`gmail.readonly`:** cevabın metni ve aramayla eski gönderimler de bulunurdu; ama gövdeyi okuma
  yetkisi gereğinden fazla kişisel veri erişimi demek ve aynı kısıtlı sınıfta, bedeli aynı.
  Cevap taslağı (metin gerekir) KVKK kararıyla birlikte ayrı ADR'de değerlendirilir.
- **Gmail push (Pub/Sub `watch`):** anlık olurdu; Google Cloud Pub/Sub, herkese açık bir uç ve
  7 günde bir yenileme ister. Küçük ekip için isteğe bağlı kontrol yeterli (spec 0016 C-3).
- **`history.list` ile artımlı okuma:** daha ucuz (2 birim) ama bütün posta kutusundaki değişimi
  getirir; ilgisiz yazışmaların kimliklerini de işler. Yazışma bazlı okuma yalnızca kendi
  gönderdiğimize dokunur.
- **Cevapları elle işaretletmek:** izin gerekmez ama sorunu çözmez (bugünkü durum).

## Revisit triggers
- SaaS açılışı: Google kısıtlı izin doğrulaması ve güvenlik denetimi; ya da okumanın kaldırılması.
- Cevap taslağı ya da cevap metninin gösterilmesi istenirse: `gmail.readonly` + KVKK kararı.
- Kontrol başına 100 yazışma sınırı düzenli dolarsa ya da kota uyarısı gelirse: `history.list`.
- Google `gmail.metadata` davranışını değiştirirse (kapsam, biçim, kota).
