# Domain

## Ubiquitous language

| Term | Meaning | Notes / not to be confused with |
|---|---|---|
| **Creator** | Platformda içerik üreten, video çeken ve kurgulayan bağımsız kullanıcı (influencer / UGC üreticisi). | Brand veya Agency ile karıştırılmamalıdır. |
| **Brand** | Pazarlama kampanyası oluşturan, brief veren ve içerik satın alan şirket veya yetkili. | Creator ile karıştırılmamalıdır. |
| **Campaign** | Belirli bir bütçe, teslim tarihi ve hedef kitleye sahip pazarlama projesi. | Tekil video veya post ile karıştırılmamalıdır. |
| **Brief** | Markanın üreticiden beklediği video formatı, mesajı, kancası (hook) ve yönergeler bütünü. | Genel sözleşme metni değildir; içerik bazlı talimattır. |
| **DailyStory** | Günlük içerik motoru tarafından üretilen kanca, görsel yönlendirme ve metin içeren dikey hikaye tasarımı. | Nihai video çıktısı değil, kurgulanacak içerik planıdır. |
| **VoiceCommand** | Üreticinin mikrofona söylediği doğal dildeki kurgu talimatı (örn. "ilk 3 saniyedeki sessizliği at"). | Doğrudan kod değildir; LLM tarafından TimelineOp'a çevrilir. |
| **TimelineOp** | Video zaman çizelgesine uygulanan atomik kurgu işlemi (`trim`, `cut`, `caption`, `b_roll`, `filter`). | FFmpeg komut dizisi değil, soyut kurgu eylemidir. |
| **NicheTemplate** | Belirli bir sektöre (e-ticaret, fitness, SaaS, gayrimenkul) göre optimize edilmiş kurgu ve altyazı şablonu. | Statik video dosyası değil, dinamik kurgu reçetesidir. |
| **VideoExport** | Kuyrukta render edilmiş, yayına hazır yüksek çözünürlüklü dikey MP4 dosyası. | İstemcideki anlık WebGL/Canvas önizlemesi değildir. |

## Business rules
- **BR-1:** İçerik üreticisi, yalnızca markanın onayladığı aktif bir Brief için video teslimatı yapabilir.
- **BR-2:** Sesli komutlarla yapılan tüm TimelineOp işlemleri istemcide yerel olarak geri alınabilir (undo/redo) ve düzenlenebilir olmalıdır.
- **BR-3:** Render kuyruğuna alınan her VideoExport işlemi için maksimum bir zaman aşımı (timeout: 10 dakika) uygulanır; başarısız işler kuyrukta zombi kalamaz.
- **BR-4:** Yüklenen ham videolar ve render edilen çıktılar süreli imzalı URL'ler (Presigned URL) üzerinden maksimum 1 saatlik erişimle sunulur.

## Key domain invariants
- **Veri İzolasyonu:** Bir Brand yalnızca kendi kampanyalarını ve kendisine başvuran Creator'ları görebilir; çapraz marka veri sızıntısı kesinlikle yasaktır.
- **Değişmez Medya Versiyonlaması (Immutability):** İşlenen veya render edilen hiçbir video mevcut dosyanın üzerine yazılmaz; her işlem yeni bir benzersiz anahtarla (`UUIDv7`) kaydedilir.

## Sensitive areas
- `Sensitive area: payments-and-escrow` — Marka ile Creator arasındaki bütçe aktarımları, ödeme kayıtları ve IBAN/vergi bilgileri.
- `Sensitive area: raw-media-confidentiality` — Yayınlanmamış ham kamera kayıtları, ticari sırlar veya taslak reklam metinleri.
- `Sensitive area: user-authentication` — JWT token'ları, mobil refresh token'ları ve OAuth2 üçüncü taraf entegrasyonları.
