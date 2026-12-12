# Domain

> Ürün yönü ADR 0002 (2026-11-28) ile değişti: açık Brand/Creator pazar yeri yerine
> **organizasyon → şirketler → üyeler** modeli. 0010 ile bu model kodda yaşıyor; 0012 ile brief kodu
> kalktı. Eski Brand/Creator hesap rolü yalnızca `users.role` sütununda ve oturum yanıtında kalır, yetki
> anlamı yoktur (B-022).

## Ubiquitous language

| Term | Meaning | Notes / not to be confused with |
|---|---|---|
| **Organization** (Organizasyon) | Platformu kullanan en üst birim; şirketleri ve üyeleri barındırır. Bugün tek organizasyon var (ürün sahibinin); SaaS'ta her müşteri bir organizasyondur. | Şirket ile karıştırılmamalıdır. |
| **Workspace** (Şirket) | Organizasyon içinde yönetilen tek bir işletme ya da hesap (örn. thedidivibe, Badem Kahvaltı ve Gözleme Evi). Verisi diğer şirketlerden izoledir. | Organizasyon değildir; bir organizasyonun birden çok şirketi olur. |
| **Owner** (Sahip) | Organizasyonu kurulum komutuyla açan tek üye; üye ekler/kaldırır, şirket açar/düzenler, her şirkette her zaman Yönetici'dir ve bu rolü değiştirilemez. | Platform `admin` rolü değildir (0010'da kalktı). |
| **Member** (Üye) | Organizasyona sahip tarafından geçici şifreyle eklenmiş kullanıcı; ilk girişte kendi şifresini belirler. Her şirkette ayrı bir role sahip olabilir ya da hiç erişimi olmayabilir. | Dış Brand değildir; giriş yapan ekip üyesidir. Açık kayıt yoktur. |
| **WorkspaceRole** (Şirket rolü) | Üyenin bir şirketteki yetki seviyesi: **Yönetici** (`manager`: her şeyi görür ve yapar, şirkete üye ekler, rol değiştirir, çıkarır), **Editör** (`editor`: görür, oluşturur, düzenler; onay ve üye yönetimi yok), **İzleyici** (`viewer`: yalnızca görür). Şirket başına en fazla bir rol. | Eski genel Brand/Creator kayıt rolünün yerini alır. |
| **Brand** (Dış marka) | thedidivibe'nin iş birliği yapmak istediği dışarıdaki marka; sistemin kullanıcısı değil, iletişim kurulan taraftır. | Yalnızca creator türü şirkette, şirkete ait kayıttır (0012): ad, Instagram adı, web sitesi, kategori, not, aşama ve iletişim kişileri (0015). Kişiler ve not kişisel veridir (`contact-data`). |
| **Creator** | İçerik üreten hesap. Yeni modelde thedidivibe gibi creator tipi bir şirkettir (şirket türü `creator`; diğeri `local_business`). | Eski `users.role` değeri `creator` yetki anlamı taşımaz (B-022). |
| **BrandStage** (Marka aşaması) | Marka hattındaki yer: Aday · İletişime geçildi · Görüşülüyor · Anlaşıldı · Tamamlandı · Olumsuz. Her aşamadan her aşamaya geçilir; her geçiş geçmişe yazılır (0012). | Anlaşma bedeli ya da ödeme durumu değildir. |
| **Outreach** (İletişim taslağı) | Bir dış markaya gidecek, AI ile markaya özel hazırlanmış e-posta (konu + metin) ya da Instagram DM metni; durumu Taslak ya da Onaylandı (0013). | DM'i sistem göndermez, kopyalanıp elle gönderilir; onaylı e-posta 0014'ten beri şirketin Gmail'inden gönderilebilir. |
| **GmailConnection** (Gmail bağlantısı) | Creator türü şirketin markalara e-posta gönderdiği tek Gmail hesabı (0014): bağlı · bağlantı koptu · bağlı değil. Şirkete aittir; bağlayan üye yalnızca kayıttır, ayrılsa da bağlantı kalır. Yalnızca Yönetici bağlar ve kaldırır. | Üyenin kişisel hesabı değildir. İzin: gönderim + okuma (0017, `gmail.readonly`); panel yalnızca kendi gönderdiği yazışmayı okur — cevap takibi için başlıkları (0016), cevap taslağı için istek anında en son cevabın metnini (0017). |
| **ReplyDraft** (Cevap taslağı) | Gönderilmiş bir e-postaya markadan gelen en son (otomatik olmayan) cevaba, bir Editör/Yönetici isteğiyle AI ile hazırlanan e-posta taslağı (0017). Normal taslaktır: düzenlenir, onaylanır, günlük haktan düşer; onaylanınca aynı Gmail yazışmasına "Re: …" konusuyla gider. Hangi cevaba yanıt olduğunu (zaman, Message-ID) taşır. | Cevabın metni panelde gösterilmez ve saklanmaz; kendiliğinden üretilmez. |
| **MediaItem** (Medya dosyası) | Bir şirketin medya kütüphanesindeki görsel (JPG, PNG, WebP; ≤20 MB) ya da video (MP4, MOV; ≤500 MB); ad (≤120), en fazla 5 etiket (≤30), tür, boyut, yükleyen ve zaman (0017). Şirket başına 20 GB. Her yükleme yeni kayıttır; dosya üzerine yazılmaz. Editör/Yönetici yükler, İzleyici görür ve indirir, yalnızca Yönetici siler; yükleyen yalnızca kendi bitmemiş yüklemesini geri verebilir. | Klasör, sürüm geçmişi, çöp kutusu ve şirketler arası paylaşım yoktur; dosya yalnızca kısa ömürlü bağlantıyla açılır. |
| **Contact** (İletişim kişisi) | Bir markanın e-posta gönderilebilen muhatabı: e-posta (zorunlu) ve isteğe bağlı ad/etiket ("Ayşe — PR"). Markada en fazla 5 kişi; aynı adres bir markada bir kez; biri **birincil**dir ve listenin başında durur. Editör ve Yönetici yönetir (0015). | Sistemin kullanıcısı değildir; adı e-postaya yazılmaz, yalnızca adresi gider. |
| **SendState** (Gönderim durumu) | Onaylı e-posta taslağının gönderim kaydı: gönderiliyor · Gönderildi (gönderen, zaman, Kime ve CC adresleri; ya da "elle işaretlendi") · Sonuç bilinmiyor (zaman aşımı ya da sonucu belirsiz Google cevabı; Gönderilenler klasörü kontrol edilir) (0014). | Onay değildir; onaylanmamış taslağın gönderim durumu olmaz. |
| **Approval** (Onay) | Dışarıya gidecek her içeriğin (e-posta, DM, paylaşım, yorum cevabı) yetkili bir üye tarafından açıkça kabul edilmesi. | Otomatik kontrol değildir; insan kararıdır. |
| **Campaign** | Belirli bir bütçe, teslim tarihi ve hedef kitleye sahip pazarlama projesi. | Tekil video veya post ile karıştırılmamalıdır. |
| **Brief** | Markanın üreticiden beklediği video formatı, mesajı, kancası (hook) ve yönergeler bütünü. | 0009 brief özelliği 0012'de kalktı; kavram anlaşma ayrıntısı olarak ileride kendi spec'iyle dönebilir. |
| **DailyStory** | Günlük içerik motoru tarafından üretilen kanca, görsel yönlendirme ve metin içeren dikey hikaye tasarımı. | Nihai video çıktısı değil, kurgulanacak içerik planıdır. |
| **VoiceCommand** | Kullanıcının mikrofona söylediği doğal dildeki kurgu talimatı (örn. "ilk 3 saniyedeki sessizliği at"). | Doğrudan kod değildir; LLM tarafından TimelineOp'a çevrilir. |
| **TimelineOp** | Video zaman çizelgesine uygulanan atomik kurgu işlemi (`trim`, `cut`, `caption`, `b_roll`, `filter`). | FFmpeg komut dizisi değil, soyut kurgu eylemidir. |
| **NicheTemplate** | Belirli bir sektöre ya da şirkete göre optimize edilmiş kurgu ve altyazı şablonu. Yetkiye göre şirketler arasında paylaşılabilir (0017). | Statik video dosyası değil, dinamik kurgu reçetesidir. |
| **VideoExport** | Kuyrukta render edilmiş, yayına hazır yüksek çözünürlüklü dikey MP4 dosyası. | İstemcideki anlık WebGL/Canvas önizlemesi değildir. |

## Business rules
- **BR-1:** Bir marka aynı şirkette tektir: aynı ad ya da aynı Instagram adı (büyük/küçük harf Türkçe kurallarıyla, boşluk ve baştaki `@` farkı yok sayılarak) ikinci kez eklenemez. Marka aşamasını Editör ve Yönetici değiştirir; her değişiklik kim, ne zaman, eski → yeni olarak değiştirilemez geçmişe yazılır; markayı yalnızca Yönetici kalıcı olarak siler (geçmişiyle birlikte, çöp kutusu yok) (0012).
- **BR-2:** Sesli komutlarla yapılan tüm TimelineOp işlemleri istemcide yerel olarak geri alınabilir (undo/redo) ve düzenlenebilir olmalıdır.
- **BR-3:** Render kuyruğuna alınan her VideoExport işlemi için maksimum bir zaman aşımı (timeout: 10 dakika) uygulanır; başarısız işler kuyrukta zombi kalamaz.
- **BR-4:** Yüklenen ham videolar ve render edilen çıktılar süreli imzalı URL'ler (Presigned URL) üzerinden maksimum 1 saatlik erişimle sunulur.
- **BR-5:** Dışarıya giden hiçbir içerik (e-posta, DM, sosyal medya paylaşımı, yorum cevabı) yetkili bir üyenin açık onayı olmadan gönderilmez ya da yayınlanmaz (ADR 0002).
- **BR-6:** Instagram DM'de sistem yalnızca markaya özel mesajı hazırlar; gönderimi kullanıcı elle yapar. DM otomasyonu ancak ayrı bir ADR ile açılabilir (ADR 0002).
- **BR-7:** İletişim taslağını Editör ve Yönetici AI ile üretir ve düzenler; yalnızca Yönetici onaylar ve onaylanan metin artık değişmez; yalnızca onaylı metin kopyalanabilir. Şirket başına günde en fazla 30 taslak üretilir (Türkiye saati); üretilemeyen taslak hak düşürmez (0013, ADR 0004).
- **BR-8:** Onaylı e-posta taslağını yalnızca Yönetici, şirketin bağlı Gmail hesabından gönderir; alıcılar onay adımında markanın iletişim kişilerinden Kime ya da CC olarak seçilir (en az bir Kime, toplam en fazla 5; elle adres, BCC ve ek yok; düz metin, gönderen adı şirket adı). Sunucu her alıcının gönderim anında hâlâ markanın kişisi olduğunu doğrular, değilse hiçbir şey göndermez ("Alıcılar değişti"); gönderim kaydı o anki Kime ve CC adreslerini saklar (0015). Bir taslak en fazla bir kez gönderilir; gönderilmiş taslak tekrar gönderilmez ve silinmez, yeniden yazmak için çoğaltılır ve yeni taslak onaydan geçer. Sonucu bilinmeyen gönderim ya elle "Gönderildi" işaretlenir ya da ayrı bir onayla yine de gönderilir (0014).

## Key domain invariants
- **Veri İzolasyonu:** Bir şirketin verisi (markalar, mesajlar, medya, içerik, şablonlar) yalnızca o şirkette yetkisi olan üyelere görünür; paylaşım yalnızca açık yetkiyle olur. Çapraz şirket ya da çapraz organizasyon sızıntısı kesinlikle yasaktır. Rolü olmayan şirket, var olmayan şirketle birebir aynı yanıtı alır; rol ve şirket bilgisi istemciden ya da token'dan değil, her istekte sunucu kaydından gelir (0010).
- **Değişmez Medya Versiyonlaması (Immutability):** İşlenen veya render edilen hiçbir video mevcut dosyanın üzerine yazılmaz; her işlem yeni bir benzersiz anahtarla (`UUIDv7`) kaydedilir.

## Sensitive areas
- `Sensitive area: payments-and-escrow` — Marka ile Creator arasındaki bütçe aktarımları, anlaşma bedelleri, ödeme kayıtları ve IBAN/vergi bilgileri.
- `Sensitive area: raw-media-confidentiality` — Yayınlanmamış ham kamera kayıtları, ticari sırlar veya taslak reklam metinleri. 0017'den beri her şirketin medya kütüphanesi (görsel ve videolar; ADR 0008).
- `Sensitive area: user-authentication` — JWT token'ları, mobil refresh token'ları ve OAuth2 üçüncü taraf entegrasyonları.
- `Sensitive area: external-accounts` — Bağlı dış hesapların (Gmail, Meta/Instagram, Google İşletme Profili) erişim token'ları ve bu hesaplar adına yapılan gönderimler.
- `Sensitive area: contact-data` — Dış markaların iletişim bilgileri ve yazışmaları (kişisel veri; KVKK). 0012'den beri markanın notu; 0015'ten beri markanın iletişim kişileri (ad, e-posta) ve gönderimlerin Kime/CC adresleri; 0016'dan beri gönderilen e-postalara gelen cevapların gönderen adresi ve zamanı; 0017'den beri cevap taslağı için istek anında okunan, saklanmayan ve AI'a maskelenerek giden cevap metni (ADR 0007).
