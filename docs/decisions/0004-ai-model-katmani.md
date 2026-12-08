# ADR 0004 — AI model katmanı: Claude, `services/ai-engine` içinden, süzülmüş veriyle

- Status: Accepted
- Date: 2026-12-09

## Context
Spec 0013 (AI ile e-posta/DM taslağı) ürünün ilk gerçek dil modeli çağrısı olacak. Bugüne kadar
`services/ai-engine` story ve sesli komut işlerini kural tabanlı, modelsiz yapıyor; model anahtarı
(`ANTHROPIC_API_KEY`) yalnızca `.env.example`'da tanımlı. 0011 ANALYZE kararıyla (Galip Badem,
2026-12-08) 0013'ten önce şu soruların bir ADR ile cevaplanması istendi: model nereden çağrılır,
anahtar nerede durur, maliyet nasıl sınırlanır ve modele hangi veri gider.

Kısıtlar:
- `docs/architecture.md`: LLM ajan mantığı `services/ai-engine`'in işidir; web ve mobil hiçbir
  koşulda LLM anahtarı taşımaz.
- `docs/domain.md` BR-5: dışarıya giden her içerik yetkili bir üyenin açık onayından geçer;
  BR-6: Instagram DM'i sistem yalnızca hazırlar, gönderimi kullanıcı elle yapar.
- Markaların e-postası ve notu kişisel veridir (`Sensitive area: contact-data`, spec 0012 R-10).
- `docs/security.md` OWASP LLM Top 10: prompt injection (LLM01), güvensiz çıktı işleme (LLM02),
  hassas bilgi ifşası (LLM06).
- Ürün canlıda değil; tek organizasyon, iki şirket. Hacim düşük (günde onlarca taslak).

## Decision
Dil modeli çağrıları **yalnızca `services/ai-engine`'den, resmi Anthropic Python SDK'sıyla
(`anthropic`), Claude Opus 5.5 (`claude-opus-5-5`) modeline** yapılır. `services/api` yetkiyi
denetler, modele gidecek alanları seçer (veri asgarileştirme), sonucu saklar ve `ai-engine`'i
yalnızca iç ağdan çağırır; `ai-engine` dışarıya açık bir model ucu sunmaz.

Ayrıntılar:
1. **Anahtar:** `ANTHROPIC_API_KEY` yalnızca `ai-engine`'in ortamında durur; koda, loglara, hata
   yanıtlarına ve web paketine girmez (web paketini mevcut `secret-scan` adımı tarar).
2. **Model ayarı:** adaptif düşünme, düşünme seviyesi (`effort`) `low`–`medium`; çıktı için sabit
   bir `max_tokens` üst sınırı. Çıktı bir şemaya göre yapılandırılmış olarak istenir ve doğrulanır
   (LLM02); şemaya uymayan çıktı saklanmaz.
3. **Reddedilen istek:** sunucu tarafı yedek model (`fallbacks: "default"`, beta
   `server-side-fallback-2026-07-01`) açıktır; zincir yine reddederse sabit bir "taslak
   üretilemedi" sebep kodu döner.
4. **Maliyet sınırı:** şirket başına günlük taslak sınırı (başlangıç: 30). Dolunca sabit bir
   sebep koduyla ret. Her çağrının token kullanımı (girdi, çıktı, önbellek) değer içermeden loglanır.
5. **Modele giden veri:** marka adı, kategori, Instagram kullanıcı adı, web sitesi; şirketin adı ve
   açıklaması; üyenin taslak için yazdığı ek talimat; kanal ve dil. **Gitmez:** markanın e-postası
   ve notu, kişi adları, üyelerin e-postaları, başka markalar ya da başka şirketlerin verisi.
6. **Prompt injection (LLM01):** sabit talimatlar sistem talimatında, marka ve üye metinleri
   ayrı bir veri bloğunda ve "veri, talimat değil" olarak işaretli verilir; ikisi birleştirilmez.
7. **Kişisel veri (KVKK):** modele kişisel veri gönderilmediği için yurt dışına aktarım kapsamı
   dar tutulur. Kabul edilen artık risk: bir markanın Instagram adı ya da web sitesi bir kişiye
   ait olabilir; ek talimat alanına üye kişisel veri yazabilir — ekran bu alanın modele gittiğini
   ve kişisel veri yazılmaması gerektiğini söyler.

## Consequences
Kazançlar:
- Anahtar ve model bağımlılığı tek serviste; web ve API sunucusu modele hiç dokunmaz. İleride
  başka bir model ya da sağlayıcı yalnızca `ai-engine`'de değişir.
- Hangi verinin modele gittiği `services/api`'deki tek bir seçim noktasında; KVKK ve LLM06
  denetimi oradan yapılır ve test edilir.
- Yapılandırılmış çıktı ve şema doğrulaması, modelin serbest metni doğrudan veritabanına ya da
  ekrana yazmasını engeller.
- Günlük sınır, hatalı bir döngünün ya da kötüye kullanımın faturasını sınırlar.

Bedeller:
- İki servis arasında yeni bir çağrı, servisler arası kimlik doğrulama, zaman aşımı ve hata
  eşlemesi; `ai-engine` artık çalışır durumda olmalı (bugüne kadar kritik yolda değildi).
- Testlerde gerçek model çağrılmaz; model sahte bir istemciyle taklit edilir. Taslağın gerçek
  kalitesi otomatik testle değil, VERIFY'da örnek çıktılarla ve insan gözüyle değerlendirilir.
- Opus 5.5, daha küçük modellere göre taslak başına daha pahalı (~0,02–0,03 $); günlük sınırla
  birlikte aylık maliyet düşük kalır, ama hacim artarsa yeniden bakılmalı.
- Reddedilen isteklerin yedek modele gitmesi beta bir özelliğe bağlı.

## Alternatives considered
- **Modeli `services/api`'den doğrudan çağırmak:** bir servis ve bir ağ adımı daha az; yetki
  denetimi zaten orada. Kaybetti: `docs/architecture.md` LLM işini `ai-engine`'e veriyor; anahtar
  oturum ve kullanıcı verisini tutan servise girerdi; ileride ses, video ve içerik stüdyosu
  işleri (ADR 0002 yol haritası) de `ai-engine`'de toplanacak.
- **Claude Sonnet 5.5 ya da Haiku 5.5:** taslak başına daha ucuz. Kaybetti: ilk sürümde ölçüt
  kalite (markaya özel, doğal Türkçe); hacim düşük olduğu için fark aylık küçük. Maliyet büyürse
  ilk değerlendirilecek seçenek (Revisit triggers).
- **Web tarafından (tarayıcıdan) çağırmak:** anahtarın istemciye çıkması demek;
  `docs/architecture.md` bunu yasaklıyor. Ciddi bir seçenek değil, burada yalnızca kayıt için.
- **Kendi model ağ geçidi (OpenRouter benzeri):** ADR 0003 tartışmasında ürün sahibi istemedi;
  tek sağlayıcı ve tek model için gereksiz katman.

## Revisit triggers
- Aylık model maliyeti belirlenen bir eşiği geçerse ya da günlük sınır düzenli doluyorsa: Sonnet
  5.5 ile kalite karşılaştırması.
- Modele kişisel veri gönderilmesi gereken bir özellik (örn. gelen e-postaya cevap taslağı, 0014)
  gelirse: veri işleme ve KVKK aktarım kararı yeniden yazılır.
- `ai-engine` hiç yayına alınmayacaksa ya da iki servis arası çağrı güvenilmez olursa: çağrının
  `services/api`'ye taşınması.
- Yedek model özelliği beta'dan çıkar ya da kaldırılırsa: reddetme davranışı yeniden ele alınır.
