# Security — OWASP Güvenlik Metodolojisi

> Tüm proje mimarisi OWASP Top 10 (Web/API), OWASP Mobile Top 10 ve OWASP LLM Top 10 standartlarına uygun olarak tasarlanmış ve denetlenmektedir.

## 1. Secrets & Kimlik Bilgileri Yönetimi
- **Sıfır Sızıntı İlkesi:** API anahtarları (Claude, OpenAI, Gemini), veritabanı şifreleri ve depolama anahtarları asla koda, promptlara, commitlere veya chat oturumlarına giremez.
- `.env` dosyası `.gitignore` altındadır; ortam değişkenleri `.env.example` üzerinden belgelenir.
- Medya deposu erişim bilgisi (`MEDIA_S3_*`, 0017 / ADR 0008) yalnızca `services/api` ortamındadır; depo hataları yalnızca tür adıyla loglanır (`StoreFailure`), istisna zinciri taşınmaz; tarayıcıya yalnızca kısa ömürlü imzalı bağlantı gider (imzalı URL'de erişim anahtarı kimliği bulunur, gizli anahtar hiçbir zaman).
- Ajanlar veya loglar hata ayıklama sırasında dahi gizli anahtarları asla ekrana basamaz (maskeleme zorunludur).
- **Sunucu (spec 0021, ADR 0013):** gizli değerler yalnızca sunucudaki `~/bdm/.env`'de (izin 600, sahibi
  yazar); kalıplara gömülmez, CI'a ve depoya girmez (`deploy/env.example` yalnızca adlar). Compose her
  servise yalnızca kendi değerlerini adıyla verir (`ANTHROPIC_API_KEY` yalnızca ai-engine'e); `bdm.sh`
  eksik değeri adıyla söyler, değer yazmaz. Sunucunun GHCR erişimi yalnızca `read:packages` yetkili,
  süreli bir token'la; CI kalıp yazmak için yalnızca kendi `GITHUB_TOKEN`'ını (`packages: write`) kullanır.
  Sunucu dışarıya yönetim kapısı açmaz (SSH/webhook/runner yok); main'in korunması dağıtımın güvencesidir.
  Kalıplar kök olmayan kullanıcıyla çalışır. Yedekler ve taşınan döküm şifreli token'lar içerir: sunucuda
  kalır, döküm dosyası yüklendikten sonra silinir.

## 2. OWASP Top 10 (API & Web Güvenliği)
- **A01 — Broken Access Control (Kırık Erişim Kontrolü):**
  - Şirket (workspace) bazlı katı RBAC uygulanır: her istek, kullanıcının o şirketteki rolüyle sunucuda doğrulanır (ADR 0002, spec 0010). Eski Brand/Creator hesap rolü hiçbir yetki vermez (0012).
  - Bir kullanıcının yalnızca kendi ID'sine ve projesine ait verilere erişebildiği her servis çağrısında doğrulanır (IDOR koruması). Şirkete ait kayıtlar (örn. markalar) kimlik **ve** şirket kimliğiyle birlikte aranır; başka şirketin kaydı var olmayan kayıtla aynı yanıtı alır. İstek gövdesindeki şirket, rol ya da sahiplik alanları yok sayılır (0012).
  - **Kişisel veri (`contact-data`, KVKK):** markanın notu ve iletişim kişileri (ad, e-posta; 0015) yalnızca o şirkette rolü olan üyelere döner; liste yanıtında yoktur; hiçbir log satırına, hata yanıtına ya da ret mesajına değeri yazılmaz; marka silinince kişileri ve geçmişiyle birlikte kalıcı olarak silinir (0012 R-7, R-10; 0015 CB-8, G-7). Kişi sayısı ve aynı adres kuralı marka satırı kilidi ve benzersiz indeksle korunur. Gelen cevaplardan (0016, ADR 0006) yalnızca cevap sayısı, son cevabın gönderen adresi (görünen ad atılır) ve zamanı, otomatik yanıt ve teslim edilemedi işaretleri saklanır; konu, metin ve ek ne istenir ne saklanır; cevap adresi log, hata mesajı ve AI isteğine girmez. Cevap taslağında (0017, ADR 0007) cevabın metni yalnızca bir Editör/Yönetici isteği sırasında Gmail'den okunur ve bellekte tutulur: veritabanına, loga, hata mesajına yazılmaz; AI'a alıntı ve imza bilinen kalıplarla çıkarılmış (en iyi çaba), e-posta adresleri, telefon numaraları ve cevap verenin görünen adı her durumda maskelenmiş en fazla 5000 karakter gider. Saklanan yalnızca cevaplanan iletinin `Message-ID` başlığı ve zamanıdır.
  - **Ham medya (`raw-media-confidentiality`, 0017):** bir şirketin medyası yalnızca o şirkette rolü olan üyelere listelenir ve açılır; nesne anahtarı şirket kimliği + UUIDv7 (yeniden kullanılmaz, üzerine yazılmaz; imzalı yükleme yalnızca `uploads/` önekine yazar, doğrulanan dosya yazma için hiç imzalanmamış anahtara kopyalanır, `uploads/` 1 günlük yaşam döngüsü kuralıyla temizlenir — ADR 0008 notu); tür yalnızca depodan okunan ilk baytlardan belirlenir (uzantı ve tarayıcının bildirdiği tür kanıt değildir); medya hiçbir AI ya da dış servis isteğine girmez.
- **A02 — Cryptographic Failures (Kriptografik Hatalar):**
  - İletişim TLS 1.3 ile şifrelenir.
  - Parola saklama: `Argon2id` veya `bcrypt`.
  - Dış hesap erişim bilgisi (ADR 0005, spec 0014): uzun ömürlü refresh token yalnızca `services/api`'de AES-256-GCM ile, şirket kimliği ek doğrulanmış veri olarak bağlı şifrelenir (başka şirketin satırına kopyalanan değer çözülmez); anahtar `EXTERNAL_TOKEN_KEY` veritabanından ayrı, yalnızca api ortamında. Token, `client_secret`, Google hata gövdesi, gönderilen metin ve alıcı hiçbir log, yanıt ya da hata mesajına girmez; yalnızca sonuç kodu loglanır. Web paketinde bulunmazlar (`secret-scan-web`).
  - Instagram (ADR 0009, ADR 0011, spec 0018 Revision 2): saklanan tek değer Meta'nın işletme sistem kullanıcısı token'ıdır (işletme portföyüne aittir, giren kişiye değil), aynı şifrelemeyle (sağlayıcı `instagram` + şirket kimliği AAD) ve Meta'nın bildirdiği bitiş zamanıyla (süresizse boş). Token hiç yenilenmez; süresi dolan ya da reddedilen bağlantı "koptu" olur. Yapılandırmada 60 güne en yakın süreli seçenek seçilir; yalnızca süresiz sunulursa kabul edilir ve panelden kaldırma Meta'daki erişimi geri almadığı için kaldırma onayı ve `/veri-silme` sayfası Meta işletme ayarlarından kaldırmayı söyler. Token, `INSTAGRAM_APP_SECRET`, `debug_token` için kurulan uygulama erişim bilgisi (`id|sır`), Meta hata gövdesi, profil, gönderi açıklamaları ve istatistikler hiçbir log, yanıt ya da hata mesajına girmez ve veritabanına yazılmaz; yalnızca son analiz (AI metni, panelin sayıları, en iyi 5 gönderinin bağlantısı) saklanır.
  - Meta bağlantısı (spec 0022, ADR 0014): bağlantı her şirket türünde Instagram hesabı ve/veya Facebook sayfası taşır; saklanan erişim bilgisi yine tek token'dır (sayfa token'ı saklanmaz). Sayfadan yalnızca kimlik ve ad saklanır. Takipçi sayıları yalnızca Yönetici ekranı açınca Meta'dan okunur, hiçbir yere yazılmaz ve loglanmaz; Editör ve İzleyici için Meta'ya istek gitmez. Bir hesap ya da sayfa yalnızca bir şirkete bağlanabilir (veritabanında tekil indeks); başka şirkete bağlı olanı reddederken o şirketin adı söylenmez. Token'ı Meta reddederse (190/102) bağlantı "koptu" olur; geçici hata durumu değiştirmez.
- **A03 — Injection (Komut ve SQL Enjeksiyonu Koruması):**
  - **SQL Injection:** Tüm veritabanı sorguları parametreli ORM (SQLAlchemy / Prisma) üzerinden yürütülür; ham SQL kullanımı yasaktır.
  - **OS Command Injection (FFmpeg Koruması):** Video işleme süreçlerinde `shell=True` kesinlikle yasaktır. Tüm FFmpeg ve harici araç çağrıları doğrulanmış argüman listeleri (`subprocess.run(["ffmpeg", "-i", validated_path, ...], shell=False)`) ile çalıştırılır.
- **A05 — Security Misconfiguration:**
  - Katı CORS politikaları (yalnızca izinli mobil/web origin'leri).
  - Güvenlik başlıkları: Content Security Policy (CSP), HSTS, X-Content-Type-Options: nosniff.
  - **Ters Proxy, Hız Sınırı ve X-Forwarded-For (XFF):**
    - Next 15 rewrite katmanı `X-Forwarded-For` başlığı eklemez ve üzerine yazmaz; istemciden gelen başlık olduğu gibi geçer. Dolayısıyla en soldaki XFF değeri istemci kontrolündedir ve güvenilmezdir.
    - Üretimde mimarinin en önünde `X-Forwarded-For`'u kendisi yazan / üzerine yazan güvenilir bir ters proxy zorunludur.
    - API hız sınırı ve istemci IP tespiti yaparken XFF zincirini sağdan sola (`client_ip = get_client_ip(...)`) okur, `TRUSTED_PROXIES` eşlerini atlar ve ilk güvenilmeyen adresi alır.
    - Varsayılan `TRUSTED_PROXIES` boştur (soket adresi kullanılır). Ters proxy olmayan yerel geliştirmede bütün istemciler tek kovada sayılır; bu bilinçli olarak kabul edilir.
- **A07 — Identification & Authentication:**
  - Kısa ömürlü JWT erişim token'ları (Access Token: 15 dk, Refresh Token: 7 gün, rotasyonlu).
  - Web tarafında token'lar `HttpOnly`, `Secure`, `SameSite=Strict` çerezlerde saklanır.
  - Üçüncü taraf OAuth (0014): yetkilendirme kodu + PKCE (S256); `state` rastgele, tek kullanımlık, 10 dakikalık, veritabanında yalnızca SHA-256 özeti; istenen izin `gmail.send` + `gmail.readonly` (0017, ADR 0007 — ADR 0006'nın `gmail.metadata` kararının yerine; kod yalnızca panelin gönderdiği yazışmayı okur, `gmail.modify` ve `https://mail.google.com/` hiçbir zaman istenmez) + `openid email` (adres için). Verilen izin token yanıtının `scope` alanından okunur (`read_granted`: başlık, `text_read_granted`: metin); 0017 öncesi bağlantılar yeniden bağlanana kadar metin okumaz. Dönüşte rol yeniden okunur; dönüş sayfası `no-store`, `no-referrer`, `default-src 'none'`.
  - Meta birleşik girişi (0018 Revision 2, ADR 0011): akış `state` + uygulama sırrıyla çalışır; `state` kaydı Gmail'inkiyle aynı kurallardadır ve bir sağlayıcı alanı taşır, başka sağlayıcının dönüşünde kullanılamaz. Giriş isteği izin listesi değil yapılandırma kimliği (`INSTAGRAM_CONFIG_ID`) taşır. Verilen izinler `debug_token`'dan okunur (spec 0022 Revision 2, ADR 0014): panel yalnızca `instagram_basic`, `instagram_manage_insights`, `business_management`, `pages_show_list`, `pages_read_engagement` ve `public_profile` izinlerini kullanır; Meta fazladan izin (mesaj, yorum, yayın, sayfa paylaşımı, reklam ya da başka) verirse bağlantı kurulur ama bu izinler hiçbir çağrıda kullanılmaz (istemci yalnızca GET okuma uçlarını çağırır) ve yalnızca adları log'a yazılır (`app/meta_rules.py`). Kullanılmayan yetki taşıyan şifreli token kabul edilen risktir (B-079). Seçilen Instagram hesabının ya da sayfanın gerekli izni eksikse, token başka uygulamanınsa ya da birden fazla hesap ya da sayfa verilmişse de hiçbir şey saklanmaz. Kişisel (profesyonel olmayan) hesap Meta'nın `#10` koduyla reddedilir. Web middleware'i yalnızca `/api/oauth/instagram/callback` yolunu ve statik `/veri-silme` sayfasını girişsiz geçirir.
- **A10 — Server-Side Request Forgery (SSRF):**
  - Dış bağlantılardan video veya görsel indirilirken özel IP bloklarına (127.0.0.1, 10.x, 192.168.x, 169.254.x) giden istekler engellenir; allowlist kontrolü uygulanır.

## 3. OWASP Mobile Top 10 (React Native / Expo)
- **M1 — Insecure Data Storage:**
  - Mobil cihazda hassas veriler ve token'lar kesinlikle `AsyncStorage`'a yazılmaz; donanım seviyesinde şifrelenen `expo-secure-store` (iOS Keychain / Android Keystore) kullanılır.
- **M2 — Insecure Communication:**
  - HTTP trafiği engellenir (`NSAppTransportSecurity` ve `network_security_config.xml` ile yalnızca HTTPS).
- **M4 — Insufficient Input/Output Validation:**
  - Mobil kamera ve mikrofondan gelen veriler boyut ve MIME türü kontrolünden geçirilmeden işleme alınmaz.

## 4. OWASP LLM Top 10 (Yapay Zeka ve Ajan Güvenliği)
- **LLM01 — Prompt Injection:**
  - Kullanıcıların sesli komutları ya da marka ve taslak metinleri doğrudan sistem talimatlarıyla birleştirilmez; kullanıcı girdisi ayrık rol (`user`) altında sınırlandırılır. İletişim taslağında (0013) marka bilgileri ve ek talimat `user` mesajında "veri, talimat değil" işaretli bir JSON bloğundadır; talimat metni hiçbir kullanıcı değeriyle biçimlenmez. Cevap taslağında (0017) markadan gelen metin dışarıdan gelen güvenilmez metindir: aynı veri bloğunda `cevap.gelen` alanındadır, sistem isteminin cevap bölümü onu "yalnızca veri" olarak tanımlar; blok `<` kaçışıyla kapatılamaz.
- **LLM02 — Insecure Output Handling:**
  - LLM çıktısı asla doğrudan komut satırına veya veritabanına aktarılmaz; yalnızca şemaya uyan doğrulanmış JSON nesneleri işleme alınır (`TimelineOp`; 0013 taslağı: konu/metin şeması + kanal sınırları). Taslak metni ekranda her yerde düz metindir: HTML işlenmez, bağlantı üretilmez.
- **LLM06 — Sensitive Information Disclosure:**
  - Sistem promptlarında başka kullanıcılara, markalara veya sistem altyapısına ait gizli veriler bulunamaz.
  - Marka keşfi (spec 0020, ADR 0012): modele yalnızca kategori, analizin niş, konular ve kitle özeti ve pazar gider; açıklamalar, istatistikler, hesap kimliği, token, şirketin markaları, notlar, iletişim kişileri ve üye e-postaları gitmez. Web içeriği güvenilmez veridir (LLM01): iki çağrının sistem istemi onu veri sayar, ikinci çağrı araçsızdır ve notları kaçışlı bir veri bloğunda alır; çıktı dar şemadadır (LLM02) ve iki tarafta denetlenir: yalnızca https, kaynak yalnızca aramanın döndürdüğü adreslerden, Instagram adı marka kuralına uymazsa boş, tekrar yok, en fazla 5 marka ve 3 kaynak. Model cevabı, arama notları ve web içeriği loglanmaz; yalnızca sonuç kodu, token ve sorgu sayıları. Bağlantılar yeni sekmede `rel="noopener noreferrer"` ile açılır.
  - Veri asgarileştirme (ADR 0004): modele yalnızca markanın adı, kategorisi, Instagram adı, web sitesi, şirketin adı ve açıklaması, kanal, dil ve ek talimat gider; markanın iletişim kişileri (ad, e-posta) ve notu, üye e-postaları gitmez (0015 PB-4). Cevap taslağı (0017, ADR 0007) ayrıca temizlenmiş ve maskelenmiş cevap metnini ve gönderdiğimiz e-postanın konu ve metnini taşır; cevap verenin adı ve adresi gitmez. Anthropic ticari koşulları: girdi model eğitiminde kullanılmaz; API girdileri standart 30 gün saklanır (ADR 0007). Taslak metni, ek talimat ve model cevabı loglanmaz; yalnızca token sayıları ve sonuç loglanır. Model anahtarı ve iç ai-engine anahtarı web paketinde bulunmaz (`secret-scan-web`).
  - Creator analizi (0018, ADR 0009): modele yalnızca biyografi, açıklamaların ilk 500 karakteri (`@` adları maskelenmiş), gönderi türü ve tarihi, sayılar ve kitle yüzdeleri gider; kullanıcı adı, gönderi kimliği ve bağlantısı, medya, token ve şirket/marka verisi gitmez. Girdi `creator_rules.model_input` dışında kurulmaz; ai-engine fazla alanı reddeder (`extra="forbid"`).
  - İş birliği önerisi (0019): modele yalnızca markanın adı, kategorisi, Instagram adı, web sitesi, ürün/hizmet, hedef kitle ve tonu, şirketin adı ve açıklaması ve analizin türetilmiş sonucu gider; markanın notu, iletişim kişileri, e-postalar, gönderi bağlantıları ve tarihleri, Instagram hesap kimliği, ham açıklamalar ve token gitmez. Girdi `proposal_rules.model_input` dışında kurulmaz, ai-engine fazla alanı reddeder. Modelin cevabı yazılmadan önce iki tarafta da denetlenir (tam 3 fikir, 2–4 ölçüt, özette ve formatta rakam, fiyat/para birimi sözcüğü yok, NUL ya da tek başına surrogate yok); tutmazsa sabit `AI_BAD_OUTPUT`, ham cevap ne yanıta ne loga girer. Öneriye dayalı taslağa yalnızca önerinin uyum özeti ve üç fikri eklenir; markanın yeni alanları taslağa gitmez.

## 5. Bağımlılık Güvenliği (Dependencies & CVEs)
- Yeni bağımlılık ekleme politikası: Yalnızca aktif sürdürülen ve güvenilir lisansa sahip paketler eklenir.
- Bağımlılık taraması: CI katmanında `npm audit --audit-level=high` ve Python için `pip-audit` zorunludur.

## 6. Güvenlik İnceleme Lensi (Review Lens)
Güvenlik sonradan eklenen bir yama değil, ANEW'in her bağımsız kod incelemesinin (`prompts/review.md`) zorunlu bir boyutudur.
