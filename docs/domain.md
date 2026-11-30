# Domain

> Ürün yönü ADR 0002 (2026-11-28) ile değişti: açık Brand/Creator pazar yeri yerine
> **organizasyon → şirketler → üyeler** modeli. Kodda Brand/Creator rolleri 0010 ile kalkana kadar
> yaşar; aşağıdaki "Geçiş" notları bu ara dönemi anlatır.

## Ubiquitous language

| Term | Meaning | Notes / not to be confused with |
|---|---|---|
| **Organization** (Organizasyon) | Platformu kullanan en üst birim; şirketleri ve üyeleri barındırır. Bugün tek organizasyon var (ürün sahibinin); SaaS'ta her müşteri bir organizasyondur. | Şirket ile karıştırılmamalıdır. |
| **Workspace** (Şirket) | Organizasyon içinde yönetilen tek bir işletme ya da hesap (örn. thedidivibe, Badem Kahvaltı ve Gözleme Evi). Verisi diğer şirketlerden izoledir. | Organizasyon değildir; bir organizasyonun birden çok şirketi olur. |
| **Member** (Üye) | Organizasyona eklenmiş kullanıcı; her şirkette ayrı bir role sahip olabilir ya da hiç erişimi olmayabilir. | Dış Brand değildir; giriş yapan ekip üyesidir. |
| **WorkspaceRole** (Şirket rolü) | Üyenin bir şirketteki yetki seviyesi. Hangi rollerin olduğu 0010'da belirlenir. | Eski genel Brand/Creator kayıt rolünün yerini alır. |
| **Brand** (Dış marka) | thedidivibe'nin iş birliği yapmak istediği dışarıdaki marka; sistemin kullanıcısı değil, iletişim kurulan taraftır. | Geçiş: 0008–0009 kodunda "brand" hâlâ bir kullanıcı rolüdür. |
| **Creator** | İçerik üreten hesap. Yeni modelde thedidivibe gibi creator tipi bir şirkettir. | Geçiş: 0008–0009 kodunda "creator" hâlâ bir kullanıcı rolüdür. |
| **Outreach** (İletişim taslağı) | Bir dış markaya gidecek, AI ile markaya özel hazırlanmış e-posta ya da DM metni. | Gönderilmiş mesaj değildir; onaydan geçmeden gitmez. |
| **Approval** (Onay) | Dışarıya gidecek her içeriğin (e-posta, DM, paylaşım, yorum cevabı) yetkili bir üye tarafından açıkça kabul edilmesi. | Otomatik kontrol değildir; insan kararıdır. |
| **Campaign** | Belirli bir bütçe, teslim tarihi ve hedef kitleye sahip pazarlama projesi. | Tekil video veya post ile karıştırılmamalıdır. |
| **Brief** | Markanın üreticiden beklediği video formatı, mesajı, kancası (hook) ve yönergeler bütünü. | Geçiş: 0011'de thedidivibe iş birliği hattının (anlaşma) parçasına dönüşür. |
| **DailyStory** | Günlük içerik motoru tarafından üretilen kanca, görsel yönlendirme ve metin içeren dikey hikaye tasarımı. | Nihai video çıktısı değil, kurgulanacak içerik planıdır. |
| **VoiceCommand** | Kullanıcının mikrofona söylediği doğal dildeki kurgu talimatı (örn. "ilk 3 saniyedeki sessizliği at"). | Doğrudan kod değildir; LLM tarafından TimelineOp'a çevrilir. |
| **TimelineOp** | Video zaman çizelgesine uygulanan atomik kurgu işlemi (`trim`, `cut`, `caption`, `b_roll`, `filter`). | FFmpeg komut dizisi değil, soyut kurgu eylemidir. |
| **NicheTemplate** | Belirli bir sektöre ya da şirkete göre optimize edilmiş kurgu ve altyazı şablonu. Yetkiye göre şirketler arasında paylaşılabilir (0017). | Statik video dosyası değil, dinamik kurgu reçetesidir. |
| **VideoExport** | Kuyrukta render edilmiş, yayına hazır yüksek çözünürlüklü dikey MP4 dosyası. | İstemcideki anlık WebGL/Canvas önizlemesi değildir. |

## Business rules
- **BR-1:** İçerik üreticisi, yalnızca markanın onayladığı aktif bir Brief için video teslimatı yapabilir. (Geçiş: 0011'de iş birliği hattına göre yeniden yazılır.)
- **BR-2:** Sesli komutlarla yapılan tüm TimelineOp işlemleri istemcide yerel olarak geri alınabilir (undo/redo) ve düzenlenebilir olmalıdır.
- **BR-3:** Render kuyruğuna alınan her VideoExport işlemi için maksimum bir zaman aşımı (timeout: 10 dakika) uygulanır; başarısız işler kuyrukta zombi kalamaz.
- **BR-4:** Yüklenen ham videolar ve render edilen çıktılar süreli imzalı URL'ler (Presigned URL) üzerinden maksimum 1 saatlik erişimle sunulur.
- **BR-5:** Dışarıya giden hiçbir içerik (e-posta, DM, sosyal medya paylaşımı, yorum cevabı) yetkili bir üyenin açık onayı olmadan gönderilmez ya da yayınlanmaz (ADR 0002).
- **BR-6:** Instagram DM'de sistem yalnızca markaya özel mesajı hazırlar; gönderimi kullanıcı elle yapar. DM otomasyonu ancak ayrı bir ADR ile açılabilir (ADR 0002).

## Key domain invariants
- **Veri İzolasyonu:** Bir şirketin verisi (markalar, mesajlar, medya, içerik, şablonlar) yalnızca o şirkette yetkisi olan üyelere görünür; paylaşım yalnızca açık yetkiyle olur. Çapraz şirket ya da çapraz organizasyon sızıntısı kesinlikle yasaktır. (Geçiş: 0010'a kadar izolasyon kullanıcı başınadır — bir Brand yalnızca kendi brieflerini görür.)
- **Değişmez Medya Versiyonlaması (Immutability):** İşlenen veya render edilen hiçbir video mevcut dosyanın üzerine yazılmaz; her işlem yeni bir benzersiz anahtarla (`UUIDv7`) kaydedilir.

## Sensitive areas
- `Sensitive area: payments-and-escrow` — Marka ile Creator arasındaki bütçe aktarımları, anlaşma bedelleri, ödeme kayıtları ve IBAN/vergi bilgileri.
- `Sensitive area: raw-media-confidentiality` — Yayınlanmamış ham kamera kayıtları, ticari sırlar veya taslak reklam metinleri.
- `Sensitive area: user-authentication` — JWT token'ları, mobil refresh token'ları ve OAuth2 üçüncü taraf entegrasyonları.
- `Sensitive area: external-accounts` — Bağlı dış hesapların (Gmail, Meta/Instagram, Google İşletme Profili) erişim token'ları ve bu hesaplar adına yapılan gönderimler.
- `Sensitive area: contact-data` — Dış markaların iletişim bilgileri ve yazışmaları (kişisel veri; KVKK).
