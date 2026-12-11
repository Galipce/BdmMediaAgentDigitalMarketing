# ADR 0007 — Gelen cevabın metnini okuma ve AI'a aktarma

- Status: Accepted
- Date: 2026-12-11

## Context
Spec 0017, markadan gelen cevaba AI ile cevap taslağı hazırlar. Bunun için cevabın metni gerekir;
ADR 0006 yalnızca başlık okumaya (`gmail.metadata`) izin veriyordu ve metin okumayı bilerek dışarıda
bırakmıştı. ADR 0004'ün revisit trigger'ı ("modele kişisel veri gönderilmesi gereken bir özellik …
gelen e-postaya cevap taslağı") tetiklendi: gelen cevap, markadaki bir kişinin yazdığı kişisel veridir
ve model sağlayıcısı (Anthropic) yurt dışındadır (KVKK aktarım). Ürün sahibi kararı verdi (spec 0017
C-1, Galip Badem, 2026-12-11); hukuki görüş alınmadı. Google: metin için `gmail.readonly` (kısıtlı
sınıf, `gmail.metadata` ile aynı) gerekir; bu izin başlık okumayı da kapsar.

## Decision
Gmail bağlantısı `gmail.metadata` yerine `gmail.readonly` ister (ADR 0006'nın izin kararının yerini
alır; 0016'nın yalnızca başlık okuyan cevap takibi aynen sürer). Cevabın metni yalnızca bir Editör ya
da Yönetici "Cevap taslağı hazırla" dediğinde, o yazışmadaki en son otomatik olmayan cevaptan okunur;
veritabanına, loga ya da hata mesajına yazılmaz ve istek bitince atılır. AI'a giden metin önce
temizlenir (alıntılanan eski yazışma ve imza bilinen kalıplarla çıkarılır — en iyi çaba) ve ardından
temizlikten bağımsız olarak e-posta adresleri, telefon numaraları ve cevap verenin görünen adı
maskelenir; en fazla 5000 karakter gider. Cevap verenin adresi, kişiler ve not gitmez.

## Consequences
- Kazanç: cevaplaşma panelde sürer; AI'a giden kişisel veri en azdır ve her aktarım bir insan
  isteğine bağlıdır.
- Bedel (KVKK): kişisel veri içeren serbest metin yurt dışına aktarılır; maskeleme kalıp tabanlıdır,
  metnin içindeki her kişisel bilgiyi (ör. bir adres tarifi) yakalayamaz. Bu bilinçli bir risktir;
  Anthropic API ticari koşullarında girdinin model eğitiminde kullanılmadığı ve saklama süresi PLAN
  onayında doğrulanır ve buraya yazılır.
- Bedel: `gmail.readonly` posta kutusunun tamamını okuma yetkisi verir; kod yalnızca panelin kendi
  gönderdiği yazışmaya dokunur ama yetki geniştir. SaaS açılışında Google doğrulaması ve güvenlik
  denetimi şarttır.
- Anthropic koşulları (BUILD ilk adımı, 2026-12-11, plan 0017 R-3): Ticari Koşullar müşteri
  içeriğinin (girdi) model eğitiminde kullanılmayacağını söyler
  (https://www.anthropic.com/legal/commercial-terms); API girdileri standart olarak 30 gün saklanır,
  uygun yapılandırılmış API anahtarıyla sıfır saklama (ZDR) seçeneği vardır
  (https://docs.claude.com/en/docs/claude-code/data-usage). Sözleşme metni değişebilir; SaaS
  açılışında güncel Ticari Koşullar ve DPA yeniden okunur.
- Mevcut bağlantılar yeniden bağlanana kadar taslak hazırlayamaz; cevap takibi sürer.

## Alternatives considered
- **Metni kullanıcıya kopyalatmak:** izin gerekmez ama aynı veri yine AI'a gider ve akış kırılır.
- **Metni panelde saklayıp göstermek:** kullanışlı ama kişisel veri yükünü ve sızıntı yüzeyini büyütür
  (spec 0017 C-2).
- **Maskesiz göndermek:** model adı ve adresi kullanabilirdi ama gerekli değil; taslak markaya yazılır.

## Revisit triggers
- Hukuki görüş farklı bir aktarım dayanağı ya da bildirim isterse.
- Anthropic'in veri saklama koşulları değişirse ya da sıfır saklama seçeneği gerekli görülürse.
- Gelen metni panelde göstermek ya da saklamak istenirse.
- SaaS açılışı: Google kısıtlı izin doğrulaması.
