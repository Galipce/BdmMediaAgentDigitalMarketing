# Conventions

## Language
- **Chat language (interviews, sessions):** Turkish (`tr`)
- **Document language (docs/, specs, plans, ADRs, review and verify reports):** Turkish (`tr`)
- **Always English (protocol, not prose):** ANEW core files, template headings and field labels, `Status:` values (Draft / Approved / In progress / Shipped), `Approved by / on:`, `Source:`.
- **Code identifiers, branch names, commit messages:** English (sektör standardı, kod ve commit mesajları İngilizce yazılır).
- **Agent messages (handoff summaries, refusals, `Next:` lines):** Türkçe; komut adları (`/new-feature`, `$bootstrap`), dosya yolları ve protokol alanları aynen korunur.

## Language & framework versions
- **Python:** 3.11+
- **Node.js:** 20+ LTS
- **TypeScript:** 5.4+
- **Next.js:** 15+ (App Router)
- **Expo (React Native):** SDK 51+
- **FastAPI:** 0.110+
- **Pydantic:** v2.7+

## Naming
- **Python:** Fonksiyon ve değişkenler `snake_case`, sınıflar ve Pydantic modelleri `PascalCase`, sabitler `UPPER_SNAKE_CASE`. Dosya adları `snake_case.py`.
- **TypeScript / React:** Değişken ve fonksiyonlar `camelCase`, React bileşenleri ve tipler `PascalCase`. Dosya adları `kebab-case.ts` veya `kebab-case.tsx`.
- **Veritabanı:** Tablo adları çoğul `snake_case` (`campaigns`, `creators`), sütun adları `snake_case`.
- **Git Dalları:** `feat/<spec-no>-<kisa-ad>`, `fix/<id>-<kisa-ad>`, `chore/bootstrap`.

## Error handling
- Tüm API hata yanıtları standart yapılandırılmış JSON formatında döner:
  ```json
  {
    "error": {
      "code": "VIDEO_PROCESSING_FAILED",
      "message": "Belirtilen video formatı desteklenmiyor.",
      "details": []
    }
  }
  ```
- İstemciye asla veritabanı hata mesajı, iç sunucu dosya yolu veya stack trace sızdırılmaz.
- Video render ve arka plan işçilerinde sessiz hata bastırma (`except: pass` veya boş `catch`) kesinlikle yasaktır; tüm hatalar loglanır ve iş durumu `failed` olarak güncellenir.

## Data rules
- **Zaman Bilgisi:** Tüm zamanlar veritabanında ve API transferlerinde UTC ISO 8601 (`YYYY-MM-DDTHH:MM:SSZ`) olarak tutulur.
- **Kimlikler (IDs):** Sıralı ve zamana duyarlı `UUIDv7` formatı kullanılır.
- **Para ve Bütçe:** Para değerleri kesinlikle `float` ile tutulamaz; tam sayı cinsinden kuruş/cent (`cents`) veya `Decimal` tipi kullanılır.

## Known traps
<!-- Starts empty. Her triyajda eklenen tuzaklar buraya kaydedilir. -->
- **Kilitli sorgu bayat nesne döndürebilir (SQLAlchemy):** `with_for_update()` sorgusu oturumda zaten yüklü (süresi dolmamış) bir nesneyi yeniden okumaz; eşzamanlılık denetimi ("bağlantı hâlâ aynı mı?") eski kopyayı karşılaştırır. Böyle bir denetimde sorguya `.populate_existing()` eklenir; denetimden önce satır gerekmiyorsa nesne yerine sütun okunur (spec 0022, CI run 50252300291, fe5edb1).
- **Python Araç Çağrısı:** Python araçları her yerde `services/ai-engine/run <tool>` ile çağrılır; `.venv/Scripts` ya da `.venv/bin` doğrudan çağrılmaz.
- **Ekran görüntüsü kanıtı:** her sekmeye tıklanır, geçiş animasyonları kapatılır (ya da aktif sekme vurgusu oturana kadar beklenir) ve içerik render olana kadar beklenir; aynı setteki (önce ya da sonra) üç sekmenin hash'leri birbirinden farklı olmalıdır; önce/sonra çiftinin aynı çıkması beklenen sonuçtur.
- **Dosya modu (Windows):** `core.fileMode=false` olduğu için çalıştırılabilir betikler `git update-index --chmod=+x <yol>` ile işaretlenir; `git ls-files -s` 100755 göstermelidir.
- **Plan düzenleme:** `## Build evidence` metni düz metinde de geçer; ekleme yalnızca o başlık satırının altına yapılır.
- **Hassas alan ve alan yetkisi:** 'herkes için' geçerli alan kurallarının ret testleri admin aktörünü ve boş/boşluk değerleri de kapsar; istisnası olan alanların kabul testleri yeşillikle kanıtlanır.
- **Türkçe büyük/küçük harf:** Python `str.lower()`/`casefold()` Türkçe I/İ'yi katlamaz (`"I".lower()=="i"`) ve `"İ".lower()` iki kod noktasına açılır; benzersizlik anahtarında önce `I`, `İ`, `ı` → `i` katlanır (dört i biçimi tek harf; saf Türkçe eşleme `I→ı` "Instagram"/"instagram" çiftini ayırırdı), sonra `lower()`; anahtar adla aynı uzunlukta kalır ve uzunluk sınırı anahtarın sığdığı sütunla birlikte sınanır (0010 review M-1, plan A-8).
- **Türkçe harf, web tarafı:** `toLocaleLowerCase("tr")` "I"yı "ı" yapar; "ikea" araması "IKEA"yı kaçırır. Arama ve anahtar karşılaştırmasında iki taraf da önce `İ I ı` → `i` katlanır (sunucunun `name_key` kuralı), sonra küçültülür; ASCII olan Instagram adı yalnızca `toLowerCase()` ile küçültülür (0012 review round 1 M-1, plan A-4).
- **PostgreSQL ve NUL:** PostgreSQL metin sütunları NUL (`\u0000`) kabul etmez; sürücü hata fırlatır ve istek 500 olur. Metin alanı doğrulaması NUL'u sabit bir sebep koduyla reddeder ve testler bu vakayı içerir (0012 review round 1 M-2, plan A-4).
- **Güvenilmeyen metin ve ayrılan hak:** dış servis ya da AI kaynaklı metin DB'ye yazılmadan önce sınır ve karakter (NUL, tek başına surrogate) denetiminden geçer; sorunlu cevap sabit bir sebep koduyla reddedilir. Bir hak (günlük kota vb.) ayrılıp commit edildikten sonraki blok `except Exception` ile sarılır: her istisnada hak geri verilir ve beklenmeyen hata yeniden fırlatılmaz, sabit kodlu cevaba çevrilir (traceback SQL parametresi olarak metni taşıyabilir) (0013 review round 1 M-1).
- **URL saklama:** URL `new URL` ile doğrulanıyorsa nesneye `parsed.href` saklanır, ham metin değil.
- **Başarılı geçişin tam doğrulaması:** hassas alanda her başarılı geçiş tek bir yardımcıdan geçer: girdinin kopyası çağrıdan önce alınır; sonuç (updatedAt hariç) beklenen değişikliklerle birlikte çağrıdan sonra kopyaya eşit (yerinde değişiklik yok); updatedAt çağrı öncesi/sonrası aralığında ve ISO biçiminde. Her ret: kod + boş olmayan, koda özgü Türkçe mesaj + girdi değişmez. İzin verilen her değer sınıfı (örn. http ve https, admin ve sahibi) en az bir kabul testiyle denenir; zincirleme başarılı geçiş testlerinde her girdinin updatedAt'i geçmişe sabitlenir, aksi hâlde aralık kontrolü aynı milisaniyede etkisiz kalır.
- **Dış kaynaklı metin ve regex:** dışarıdan gelen metne (e-posta, HTML, dosya içeriği) desen uygulanmadan önce uzunluk sert biçimde sınırlanır; desenlerde sonu metinde olmayabilecek sınırsız `+`, `*` ya da `.*?` kullanılmaz (`{1,64}` gibi sınırlı nicelik ya da tek geçişli `find`); Python `re` GIL'i bırakmaz, tek istek tüm süreci dondurur. Uzun, yapay girdiyle (ör. 200 000 karakter, boşluksuz ya da kapanmayan etiket) süre testi yazılır (0017 review round 1 F-1, plan A-8).
- **Sayı kuralı ve söyleyiş kalıpları:** bir sayı kuralı (ör. ondalık yasağı) her söyleyiş kalıbında ayrı ayrı test edilir; `\b\d+` ondalık sayının kesirli kısmıyla da eşleşir.
- **Türkçe sözcük regex'i ve ekler:** Türkçe sözcük regex'inde `(?:ek1|ek2)?\b` listede olmayan bir ek geldiğinde sessizce eşleşmez; ek kısmı `\w*` ile açık bırakılır ya da kapalı liste testle kanıtlanır.
- **Next 15 dış rewrite ve X-Forwarded-For:** Next 15'te dış rewrite `X-Forwarded-For` eklemez ve üzerine yazmaz, istemcinin başlığı olduğu gibi geçer; en soldaki XFF değeri istemcinin kontrolündedir.
- **Erişim çerezi Max-Age ve yenileme:** Erişim çerezinin `Max-Age` değeri JWT `exp` ile aynıysa, çerezin varlığına bakan middleware yenilenebilir bir oturumu dışarı atar.
- **location.href atamaları:** Aynı görevde `location.href`'e iki atama yapılırsa sonuncusu kazanır.
- **jsdom ve axe-core renk kontrastı:** jsdom'da axe-core `color-contrast` kuralını değerlendiremez; kontrast kanıtı gerçek tarayıcı ister.
- **Next rewrite hedefi kapalıysa:** Next rewrite hedefi kapalıysa tarayıcı ağ hatası değil 500 alır.
- **Üçüncü taraf OAuth dönüşü çerez taşımaz:** `SameSite=Strict` oturum çerezi Google'dan dönen siteler arası istekte gitmez. Web middleware'inden yalnızca tam callback yolu (`/api/oauth/google/callback`) geçirilir, kimlik tek kullanımlık `state` satırından okunur ve rol o anda yeniden kontrol edilir; panele dönüş kendi kökenimizden meta refresh ile yapılır (spec 0014 A-3/A-4).
- **Next rewrite proxy'si 30 sn'de keser:** Next 15 dış rewrite proxy'sinin varsayılan zaman aşımı 30 sn'dir (`next/dist/server/lib/router-utils/proxy-request.js`, `proxyTimeout || 30000`); daha uzun süren bir API çağrısı için `next.config.js` `experimental.proxyTimeout` ayarlanır, yoksa tarayıcı API'nin yine de tamamladığı işin yanıtını kaybeder (spec 0018 A-5).
- **Meta dönüşü yalnızca HTTPS:** birleşik girişte (ADR 0011) dönüş adresi `http://localhost` olamaz; yerelde panel sabit adresli bir HTTPS tünelinden açılır ve giriş de o adreste yapılır (oturum çerezi `Secure` + `SameSite=Strict`; dönüş sayfası panele göreli adresle yönlendirir). Tünel adresi değişirse Meta yapılandırmasındaki dönüş adresi ve `INSTAGRAM_REDIRECT_URI` birlikte değişir. Next dev sunucusu başka kökenden `/_next/*` isteğinde yalnızca uyarır (15.5) (spec 0018 Revision 2).
- **httpx istek URL'sini loglar:** httpx her isteğin tam URL'sini INFO seviyesinde loglar; token ya da uygulama sırrı query'de taşınıyorsa `httpx` ve `httpcore` logger'ları WARNING'e sabitlenir ve bu, `caplog` INFO/DEBUG altında gerçek istemciyle test edilir (spec 0018 A-6).

## Enforced by tooling
- Python: `ruff` (linting ve formatting), `mypy` (statik tip kontrolü).
- TypeScript: `eslint`, `prettier`, `tsc --noEmit` (katı tip denetimi `strict: true`).
