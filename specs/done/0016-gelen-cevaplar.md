# Spec 0016 — Gönderilen e-postalara gelen cevapların panelde görünmesi

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0016-plan.md`
- Self-critique: done — G-1–G-9, önerilerin aynen kabulü (Galip Badem, 2026-12-11)
- Source: ADR 0002 yol haritası madde 3'ün kalan kısmı ("gelen cevapların hatta düşmesi"); spec 0014
  ve 0015 Out of scope ("Gelen cevaplar (sonraki spec)"); ADR 0005 Revisit triggers ("kısıtlı izin
  sınıfı (posta okuma)"). CLARIFY kararları C-1–C-7: Galip Badem, 2026-12-11 (önerilerin aynen
  kabulü — "önerilerinle devam et"); C-2 kayıttan yanıtlandı: Google uygulaması test modunda,
  bağlanan hesaplar test kullanıcısı, bağlantı ~7 günde düşebilir (0014 C-5).
- Supersedes: 0014/AC-1 (istenen izin: gönderim + yalnızca başlık okuma; plan 0016 R-2, Galip Badem,
  2026-12-11)
- Design: https://claude.ai/artifact/WATA7rfPwNpUjstDsxwPSV — sürüm `1796979804-246c`, 2026-12-11,
  0015 görsel diliyle; "Spec 0016 — gelen cevaplar" bölümü (self-critique G-1). 0014/0015 tasarım
  artifact'i (3L2bfTEVSuZezp7uQQGKS5) bu oturumdan açılamadı; bölüm 0015 kişi tasarımının yanına
  eklendi (Galip Badem, 2026-12-11).

## Intent
thedidivibe ekibi markalara panelden e-posta gönderiyor (0014, 0015), ama marka cevap verdiğinde
panel bunu bilmiyor: ekip Gmail'i ayrıca açıp hangi markanın döndüğünü kendisi takip ediyor ve
marka aşamasını elle güncelliyor. Bu iş, panelden gönderilen her e-postanın cevap alıp almadığını
panelde gösterir: marka listesinde ve taslakta "cevap geldi", kimden ve ne zaman. Başarı: marka
cevap verdiğinde ekip, Gmail'e bakmadan bunu panelde markanın yanında görür ve aşamayı tek tıkla
günceller. Bilerek yapılmayanlar: cevabın metnini okumak ya da panelde göstermek (C-1), AI ile
cevap taslağı (KVKK kararı ister, ADR 0004), panelden cevap yazmak, arka planda kendiliğinden
kontrol (C-3).

## Requirements
- R-1 — İzlenen gönderim: bu işten sonra panelden Gmail ile gönderilen her e-posta (0014/0015
  gönderimi ve "Yine de gönder") izlenir; panel gönderimin Gmail'deki yazışmasını kaydeder. Bu
  işten önce gönderilmiş taslaklar ve sonucu bilinmeyip "Gönderildi olarak işaretle" ile kapatılan
  taslaklar (Gmail yazışması bilinmez) izlenmez; taslakta "Cevap izlenmiyor" yazar (C-5, G-2).
  Gönderimden 60 gün sonra izleme biter: kontrol o taslağı taramaz, son durum kalır ve "İzleme süresi
  doldu" yazar. Şirkete başka bir Gmail hesabı bağlanınca eski hesaptan gönderilenler izlenmez, son
  durum kalır ve "Gönderen hesap artık bağlı değil" yazar (G-6, G-7).
- R-2 — Cevap: izlenen gönderimin Gmail yazışmasına, bağlı Gmail adresi dışındaki bir adresten
  gelen her ileti cevaptır. Gönderen marka kişisi olmasa da cevap sayılır ve adresi gösterilir;
  adres kişi listesine kendiliğinden eklenmez (C-6). Bağlı hesabın aynı yazışmaya kendi yazdığı
  iletiler cevap sayılmaz. Otomatik yanıt (ör. "ofis dışındayım"; iletinin kendisi otomatik olduğunu
  bildirir) cevap sayılır ve "Otomatik yanıt" diye işaretlenir (G-3). Teslim edilemedi bildirimi
  (posta sunucusunun geri dönüşü) cevap sayılmaz; taslakta "Teslim edilemedi" uyarısı çıkar (G-4).
- R-3 — Okunan bilgi: panel cevaplardan yalnızca başlık bilgisini okur — gönderen adres ve tarih;
  cevabın metni (gövdesi) ve ekleri okunmaz ve saklanmaz (C-1). Saklanan: her izlenen gönderim için
  cevap sayısı, son cevabın gönderen adresi ve zamanı, son kontrol zamanı.
- R-4 — Kontrol: cevaplar, Editör ya da Yönetici markalar panelini açtığında ve "Cevapları kontrol
  et" kontrolüyle kontrol edilir; arka planda kendiliğinden kontrol yoktur (C-3). Kontrol, şirketin
  izlenen gönderimlerini tek seferde tarar. Aynı şirkette kontrol en fazla dakikada bir Gmail'e
  gider; daha sık istekte son sonuç ve son kontrol zamanı döner (G-6). İzleyici kontrol başlatmaz; son bilinen durumu ve son
  kontrol zamanını görür (C-7).
- R-5 — Görünüm: cevabı olan markanın satırında marka listesinde "Cevap geldi" rozeti görünür.
  Gönderilmiş taslakta cevap bölümü cevap sayısını, son cevabın (en geç tarihli) gönderen adresini
  ve zamanını, otomatik yanıt ise bunu ve
  yazışmayı Gmail'de açan bir bağlantıyı gösterir; cevap yoksa "Henüz cevap yok" ve son kontrol
  zamanı görünür.
- R-6 — Aşama önerisi: cevap gelen marka "Aday" ya da "İletişime geçildi" aşamasındaysa
  "Aşamayı Görüşülüyor yap" önerisi çıkar; yalnızca otomatik yanıt öneriyi çıkarmaz (G-3); aşama
  kendiliğinden değişmez. Öneri kabul edilince
  0012'nin aşama değişikliği ve geçmiş kaydı yapılır; bu arada aşama değiştiyse 0012 R-9 geçerlidir
  (C-4).
- R-7 — İzin: Gmail bağlantısı gönderim iznine ek olarak yalnızca başlık okuma iznini ister. Bu
  işten önce kurulmuş bağlantı okuma izni olmadan çalışmaya devam eder: gönderim yapılır, cevap
  tarafında "Cevapları görmek için Gmail'i yeniden bağlayın" görünür (Yönetici için "Yeniden bağla").
  Yeniden bağlanınca bu işten sonraki gönderimler izlenir. Kullanıcı Google'ın izin ekranında okuma
  iznini kaldırıp yalnızca gönderime izin verirse bağlantı kurulur, gönderim çalışır ve cevap tarafı
  aynı "yeniden bağlayın" durumunu gösterir (G-5).
- R-8 — Hatalar: bağlantı yoksa ya da koptuysa (0014 R-3) kontrol yapılmaz, son bilinen durum ve
  son kontrol zamanı kalır, ekran sebebi söyler. Gmail'den cevap alınamazsa ya da kontrol 30 saniyeyi
  geçerse kontrol "Cevaplar kontrol edilemedi" ve "Tekrar dene" ile biter; o ana kadar kaydedilmiş
  durum bozulmaz. Bağlantı kaldırılınca kayıtlı cevap bilgisi kalır; yeniden bağlanana kadar yeni
  kontrol yapılmaz (G-8). Her ret ve hata sabit bir sebep kodu ve Türkçe mesajla döner; yanıtta erişim
  bilgisi ya da Google'ın iç ayrıntısı yoktur.
- R-9 — Gizlilik: cevabın gönderen adresi kişisel veridir (`contact-data`): yalnızca o şirkette
  rolü olan üyelere görünür, loglara ve hata mesajlarına yazılmaz, AI motoruna gönderilmez. Bir
  şirketin bağlantısı başka bir şirketin kontrolünde hiçbir zaman kullanılmaz. Marka silinince
  cevap bilgisi de silinir (0012 BR-1).
- R-10 — Yetki: kontrolü Editör ve Yönetici başlatır; İzleyici'nin kontrol isteği reddedilir. Yerel
  işletme türü şirkette ve görülemeyen şirkette istekler "şirket yok" gibi yanıtlanır (0010).

## User experience
- **Flow (Editör / Yönetici):** Markalar → panel açılır → cevaplar kontrol edilir → cevabı olan
  markada "Cevap geldi" rozeti → marka → İletişim taslakları → gönderilmiş taslak → cevap bölümü
  (sayı, son cevap: adres · zaman, "Gmail'de aç") → marka Aday ya da İletişime geçildi ise aşama
  önerisi. İstendiğinde "Cevapları kontrol et".
- **Flow (İzleyici):** rozetleri ve cevap bölümünü son kontrolün bilgisiyle görür; kontrol yok.
- **States:**
  - marka listesi: cevap geldi rozeti · kontrol ediliyor · son kontrol zamanı · kontrol edilemedi
    ("Tekrar dene") · okuma izni yok ("Cevapları görmek için Gmail'i yeniden bağlayın") · Gmail
    bağlı değil / bağlantı koptu (0014 durumları)
  - gönderilmiş taslağın cevap bölümü: henüz cevap yok · cevap var (sayı, son cevap, Gmail'de aç)
    · otomatik yanıt · teslim edilemedi · cevap izlenmiyor (bu işten önceki ya da elle işaretlenen
    gönderim) · izleme süresi doldu · gönderen hesap artık bağlı değil · aşama önerisi
  - telefon genişliği: tek sütun
- **Design reference:** https://claude.ai/artifact/WATA7rfPwNpUjstDsxwPSV — sürüm `1796979804-246c`,
  2026-12-11; "Spec 0016 — gelen cevaplar" bölümündeki artboard'lar: `ReplyList`, `ReplyListStates`,
  `ReplySection`, `ReplySectionStates`, `ReplyViewer`, `ReplyPhone`. Ekran metinleri tasarımdaki
  gibidir. Bu sürümden sonraki tasarım değişikliği bir spec değişikliğidir (R-08).
- **Accessibility:** akışlar yalnızca klavyeyle tamamlanır; "kontrol ediliyor", sonuç ve hata ekran
  okuyucuya duyurulur; rozetler metin taşır; "Gmail'de aç" bağlantısının yeni sekmede açıldığı
  metinle söylenir; metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: external-accounts` — bağlı Gmail'in posta kutusunu okuma izni.
  `Sensitive area: contact-data` — cevap verenin adresi ve yazışma bilgisi. VERIFY yetki, izolasyon,
  "metin okunmaz/saklanmaz" ve "adres loglanmaz" kriterlerinde kodu bilerek bozar; her fix turundan
  sonra review; tek geçişli review yok.
- Posta okuma izni Google'ın kısıtlı izin sınıfındadır. Uygulama test modunda kalır (0014 C-5);
  Google'ın uygulama doğrulaması ve güvenlik denetimi bu işin dışındadır (SaaS açılışına).
- Mimari karar: PLAN adımında, build başlamadan önce ADR 0005'in revisit trigger'ı ("kısıtlı izin
  sınıfı") için yeni bir ADR yazılır: hangi izin, posta kutusundan ne okunur, ne saklanır, ne kadar.
- Testlerde gerçek Gmail çağrılmaz; sahte istemciyle taklit edilir. VERIFY'da gerçek hesapla,
  insanın seçtiği bir adresten gelen en az bir gerçek cevap insan tarafından gözlemlenir.
- Kontrol 30 saniyeyi geçerse zaman aşımı sayılır. Saatler Türkiye saatiyle gösterilir.
- Out of scope:
  - Cevabın metnini okumak, panelde göstermek ya da saklamak; ekler (C-1).
  - AI ile cevap taslağı (ADR 0004 KVKK kararı); panelden cevap yazmak.
  - Arka planda düzenli kontrol, anlık bildirim (Gmail push), e-posta/telefon bildirimi (C-3).
  - Bu işten önce gönderilmiş e-postaların cevapları (C-5).
  - Aşamanın kendiliğinden değişmesi (C-4); cevap verenin kişi listesine kendiliğinden eklenmesi (C-6).
  - Gmail'de elle gönderilmiş ya da panel dışından başlatılmış yazışmalar.
  - Google uygulama doğrulaması ve güvenlik denetimi.

## Acceptance criteria
- [x] AC-1 — Bu işten sonra panelden gönderilen bir e-postanın yazışmasına markadan bir cevap
  gelince, Editör ya da Yönetici panel açılışında ya da "Cevapları kontrol et" ile kontrol ettiğinde
  marka satırında "Cevap geldi" rozeti, taslağın cevap bölümünde cevap sayısı, son (en geç tarihli)
  cevabın gönderen adresi ve zamanı ve "Gmail'de aç" bağlantısı görünür.
- [x] AC-2 — Cevap sayılır: bağlı adres dışındaki her adresten aynı yazışmaya gelen ileti (marka kişisi
  olmayan adres dahil; kişi listesine eklenmez). Cevap sayılmaz: bağlı hesabın aynı yazışmaya kendi
  yazdığı ileti, başka yazışmadaki ileti, teslim edilemedi bildirimi (taslakta "Teslim edilemedi"
  uyarısı çıkar). Otomatik yanıt cevap sayılır, "Otomatik yanıt" diye işaretlenir. Cevap yoksa "Henüz cevap yok" ve son kontrol zamanı görünür.
- [x] AC-3 — Panel cevabın metnini ve eklerini okumaz ve saklamaz; saklanan yalnızca cevap sayısı, son
  cevabın gönderen adresi ve zamanı ve son kontrol zamanıdır; Gmail'e yapılan istekler yalnızca
  başlık bilgisini ister.
- [x] AC-4 — Bu işten önce gönderilmiş ve "Gönderildi olarak işaretle" ile kapatılmış taslakta "Cevap
  izlenmiyor", gönderimden 60 gün sonra "İzleme süresi doldu", başka hesap bağlandıktan sonra eski
  hesabın gönderiminde "Gönderen hesap artık bağlı değil" görünür; kontrol bu taslaklar için Gmail'e
  istek yapmaz ve son durum kalır.
- [x] AC-5 — Cevap gelen marka Aday ya da İletişime geçildi aşamasındaysa "Aşamayı Görüşülüyor yap"
  önerisi çıkar; yalnızca otomatik yanıt öneriyi çıkarmaz; aşama kendiliğinden değişmez; öneri kabul edilince 0012'nin aşama değişikliği ve
  geçmiş kaydı yapılır, bu arada aşama değiştiyse 0012 R-9 geçerlidir. Diğer aşamalarda öneri çıkmaz.
- [x] AC-6 — Bağlantı gönderim iznine ek olarak yalnızca başlık okuma iznini ister. Okuma izni olmayan
  (bu işten önce kurulmuş) bağlantıda gönderim çalışır, cevap tarafında "Cevapları görmek için
  Gmail'i yeniden bağlayın" görünür ve kontrol Gmail'e istek yapmaz; yeniden bağlanınca sonraki
  gönderimler izlenir. Google izin ekranında okuma izni kaldırılıp bağlanılırsa bağlantı kurulur,
  gönderim çalışır ve aynı durum görünür.
- [x] AC-7 — Gmail bağlı değil ya da bağlantı koptu ise kontrol yapılmaz, son bilinen durum ve son
  kontrol zamanı kalır ve ekran sebebi söyler. Gmail hata verirse ya da kontrol 30 saniyeyi geçerse
  "Cevaplar kontrol edilemedi" ve "Tekrar dene" görünür, kayıtlı durum bozulmaz; yanıtta erişim
  bilgisi ya da Google'ın iç ayrıntısı yoktur; her ret sabit sebep kodu ve Türkçe mesajla döner.
  Aynı şirkette bir dakika içinde ikinci kontrol Gmail'e gitmez, son sonucu döner. Bağlantı
  kaldırılınca kayıtlı cevap bilgisi kalır.
- [x] AC-8 — Kontrolü Editör ve Yönetici başlatır; İzleyici rozetleri, cevap bölümünü ve son kontrol
  zamanını görür, kontrol kontrolü ekranında yoktur ve isteği reddedilir. Yerel işletme türü ve
  görülemeyen şirkette istekler "şirket yok" gibi yanıtlanır.
- [x] AC-9 — Bir şirketin bağlantısı başka bir şirketin kontrolünde hiçbir zaman kullanılmaz ve bir
  şirketin cevap bilgisi başka şirketin hiçbir yanıtında görünmez. Cevap verenin adresi loglarda,
  hata mesajlarında ve AI motoruna giden isteklerde yoktur. Marka silinince cevap bilgisi de silinir.
- [x] AC-10 — Ekranlar User experience'taki her durumu tasarım bağlantısındaki gibi gösterir; akışlar
  yalnızca klavyeyle tamamlanır, kontrol durumları duyurulur, telefon genişliğinde tek sütun;
  otomatik erişilebilirlik denetimi ihlal göstermez. VERIFY'da gerçek hesapla en az bir gerçek
  cevabın panelde göründüğü insan tarafından gözlemlenir.

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 1 (Supersedes 0014/AC-1, plan R-2; plan amendment'ları A-1, A-2) |
| Fix rounds | 3 (review 1 → fix-1, VERIFY 1 → fix-2, review 3 → fix-3; fix-2 ve fix-3 yalnızca test) |
| Review findings: real / noise / deferred | 14 / 8 / 2 (review 1–4 + VERIFY 1; B-053, B-043 notu; review 1 I-3a deneyle noise'a düzeltildi) |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 (henüz canlıda değil) |
| Builder · Claude subagent tokens (review + verify) | Claude Code (ADR 0003 kural 7 istisnası) · ~228k review (4 tur) + ~129k verify (1 tur) |
