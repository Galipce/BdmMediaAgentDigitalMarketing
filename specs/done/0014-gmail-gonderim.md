# Spec 0014 — Gmail bağlantısı ve onaylı e-postanın gönderimi

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0014-plan.md`
- Self-critique: done — G-1–G-10, önerilerin aynen kabulü (Galip Badem, 2026-12-10)
- Source: ADR 0002 yol haritası madde 3 (Gmail bağlantısı; ADR'deki numaralar kaydı — madde 2, 0012 ve
  0013 olarak ikiye bölündü, sıradaki madde Gmail'dir); spec 0013 Out of scope ("sistemden e-posta
  gönderimi … (0014)"); ADR 0004 Revisit triggers (cevap taslağı KVKK kararı ister). CLARIFY kararları
  C-1–C-7: Galip Badem, 2026-12-10 (önerilerin aynen kabulü — "yaz").
- Design: https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm `1796886318-7dc0`, 2026-12-10,
  0013 görsel diliyle; "Spec 0014" bölümü (self-critique G-1; onay: Galip Badem, 2026-12-10)

## Intent
thedidivibe ekibi onayladığı e-posta taslağını bugün kopyalayıp kendi Gmail'inden elle gönderiyor;
gönderimin panelde bir kaydı yok. Bu iş şirketin Gmail hesabını panele bağlar: onaylı e-posta taslağı
tek tıkla, şirketin kendi adresinden markanın kayıtlı e-postasına gider ve kimin ne zaman gönderdiği
taslakta görünür. Başarı: e-posta panelden ayrılmadan gider, aynı taslak iki kez gönderilmez, onaysız
hiçbir şey gönderilmez ve bağlantı bilgisi yalnızca o şirketin işine yarar. Bilerek yapılmayanlar:
gelen cevapların okunması ve hatta düşmesi (0015), cevap taslağı (KVKK kararından sonra), DM gönderimi,
toplu gönderim (C-1).

## Requirements
- R-1 — Gmail bağlantısı şirket başınadır ve yalnızca creator türü şirkette vardır: bir şirkete en
  fazla bir Gmail hesabı bağlanır (C-2, G-3).
  Bağlantıyı yalnızca o şirketin Yöneticisi (sahip dahil) kurar, değiştirir ve kaldırır. Bağlantı
  Google'ın kendi izin ekranından geçer; panel kullanıcıdan Gmail parolası istemez. İstenen izin
  yalnızca "bu hesap adına e-posta gönder"dir; panel posta kutusunu okumaz (C-5). Bağlı adresi
  gösterebilmek için yalnızca hesabın e-posta adresi de okunur (kimlik izni; plan 0014 R-2, Galip
  Badem, 2026-12-10).
- R-2 — Bağlıyken ekran bağlı adresi, bağlayan üyeyi ve zamanı gösterir. Başka bir hesap bağlanırsa
  eskisinin yerini alır. Bağlantı şirkete aittir: bağlayan üye şirketten
  ayrılsa ya da rolü değişse de bağlantı kalır ve "bağlayan" bilgisi kayıt olarak görünür (G-6).
  Bağlantı kaldırılınca panelde saklanan erişim bilgisi hemen silinir ve
  Google'daki izin de geri alınmaya çalışılır; geri alma başarısız olsa bile panel tarafı silinmiş
  olur ve ekran bunu söyler. Daha önce gönderilmiş taslakların kaydı kalır.
- R-3 — Google erişimi reddederse (izin Google tarafında geri alındı, parola değişti, test modunda
  bağlantı süresi doldu — yaklaşık 7 gün, C-5) bağlantı "Bağlantı koptu" durumuna geçer; gönderim
  sabit bir sebeple reddedilir ve ekran "Gmail bağlantısı koptu; Yönetici yeniden bağlamalı" der
  (C-7). Yeniden bağlanınca gönderim kaldığı yerden yapılabilir.
- R-4 — Yalnızca onaylı **e-posta** taslağı gönderilir; DM taslağında ve onaylanmamış taslakta gönder
  kontrolü yoktur ve istek reddedilir. Yalnızca Yönetici (sahip dahil) gönderir (C-3). Alıcı yalnızca
  markanın kayıtlı e-postasıdır; CC, BCC ve ek yoktur (C-4). Markanın e-postası boşsa gönder kontrolü
  yoktur ve "Markanın e-postası kayıtlı değil" açıklaması görünür. Gönderilen konu ve gövde, onaylanan
  metnin aynısıdır (0013 R-5). E-posta düz metin ve UTF-8'dir; Türkçe karakterli konu ve gövde
  bozulmadan görünür. Gönderen adı şirketin adıdır (ör. "thedidivibe"), adresi bağlı Gmail adresidir;
  kişi adı kullanılmaz (0013 imza kararı ile uyumlu) (G-5, G-7).
- R-5 — Göndermeden önce bir onay adımı gönderen adresi, alıcıyı ve konuyu gösterir; vazgeçilebilir.
  Gönderim sürerken ikinci gönderim yapılamaz.
- R-6 — Gönderim başarılı olunca taslak "Gönderildi" olur: gönderen üye, zaman ve alıcı adres
  kaydedilir ve listede, taslakta görünür. Gönderilmiş taslak bir daha gönderilemez (aynı anda iki
  istek gelse bile en fazla biri gider) ve silinemez; yeniden göndermek için "Taslak olarak çoğalt"
  (0013 R-4) yeni bir Taslak açar, o da onaydan geçer (C-6).
- R-7 — Sonucu belli başarısızlıkta (Gmail'in açık reddi, ağ hatası, bağlantı koptu, gönderim sınırı)
  taslak "Gönderildi" olmaz, onaylı kalır ve sabit bir sebep koduyla Türkçe bir mesaj döner ("Tekrar
  dene"); yanıtta erişim bilgisi ya da Google'ın iç ayrıntısı bulunmaz (C-7).
- R-7a — Zaman aşımında ve Gmail'den kesin cevap alınamadığında (Google'ın sunucu hatası, istek
  yarıda kopan bağlantı; plan 0014 A-2) sonuç belirsizdir (Gmail göndermiş olabilir): taslak "Gönderim
  sonucu bilinmiyor" durumuna geçer ve "Gmail'in Gönderilenler klasörünü kontrol edin" notu görünür. Bu
  durumda normal gönder kontrolü yoktur; Yönetici ya "Gönderildi olarak işaretle"yi seçer (taslak
  Gönderildi olur, işaretleyen üye ve zaman kaydedilir, kayıt "elle işaretlendi" der) ya da "Yine de
  gönder"i seçer; bu, markanın e-postayı iki kez alabileceğini söyleyen ayrı bir onay ister (G-4).
- R-8 — Gönderimden sonra marka Aday aşamasındaysa "Aşamayı İletişime geçildi yap" önerisi çıkar
  (0013 R-6 ile aynı davranış; aşama kendiliğinden değişmez, 0012 R-9 geçerlidir) (C-6).
- R-9 — Gizlilik ve güvenlik: Gmail erişim bilgisi hiçbir yanıtta, logda, hata mesajında ya da web
  paketinde bulunmaz ve saklanırken şifrelidir. Bir şirketin bağlantısı başka bir şirketin
  gönderiminde hiçbir zaman kullanılmaz. Gönderilen metin ve alıcı adres loglara yazılmaz; her
  gönderimin yalnızca sonucu (başarılı/başarısız ve sebep) loglanır. Gmail kendi gönderim sınırına
  ulaşırsa bu da sabit bir sebeple döner; panel ayrıca bir günlük sınır koymaz (C-7).
- R-10 — Editör ve İzleyici bağlantı durumunu (bağlı adres ya da "bağlı değil") ve taslakların
  gönderim bilgisini görür; bağlama, kaldırma ve gönderme kontrolleri ekranlarında yoktur ve bu
  istekleri reddedilir. Yerel işletme türü şirkette ve görülemeyen şirkette bu istekler "şirket yok"
  gibi yanıtlanır (0010). Her ret sabit bir sebep kodu ve Türkçe mesajla döner.

## User experience
- **Bağlantının yeri:** Markalar panelinin başlığında "Gmail bağlantısı"; Ayarlar ekranı değil (Ayarlar
  yalnızca organizasyon sahibine açık, 0010) (G-2).
- **Flow (Yönetici, bağlantı):** Markalar → "Gmail bağlantısı" → "Gmail'i bağla" → Google izin ekranı
  → panele dönüş → "Bağlı: <adres>". Kaldırma: "Bağlantıyı kaldır" → onay → "Bağlı değil".
- **Flow (Yönetici, gönderim):** marka → İletişim taslakları → onaylı e-posta taslağı → "Gmail ile
  gönder" → onay adımı (gönderen, alıcı, konu) → "Gönder" → gönderiliyor → "Gönderildi" → marka Aday
  ise aşama önerisi.
- **Flow (Editör / İzleyici):** bağlantı durumunu ve gönderim bilgisini görür; kontrol yok.
- **States:**
  - Gmail bağlantısı: bağlı değil (Yönetici: "Gmail'i bağla"; diğerleri: açıklama) · bağlanıyor ·
    Google'dan dönüldü ama izin verilmedi ("Bağlantı kurulmadı") · bağlı (adres, bağlayan, zaman) ·
    bağlantı koptu ("Yeniden bağla") · kaldırma onayı · kaldırıldı (Google izni geri alınamadıysa
    bunu söyleyen not)
  - onaylı e-posta taslağı: gönderilebilir ("Gmail ile gönder") · Gmail bağlı değil (açıklama;
    Yönetici için bağlantıya yönlendirme) · bağlantı koptu · markanın e-postası yok · onay adımı ·
    gönderiliyor (ikinci gönderim yok) · gönderilemedi ("Tekrar dene") · gönderim sonucu bilinmiyor
    (Gönderilenler notu; "Gönderildi olarak işaretle" · "Yine de gönder" + ayrı onay) · Gönderildi (gönderen, zaman,
    alıcı; gönder kontrolü yok) · aşama önerisi
  - taslak listesi: gönderilmiş taslakta "Gönderildi" rozeti; sonucu bilinmeyende "Sonuç bilinmiyor"
    rozeti
  - telefon genişliği: tek sütun
- **Design reference:** https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm `1796886318-7dc0`,
  2026-12-10; "Spec 0014" bölümündeki artboard'lar: `GmailEntry`, `GmailNotLinked`, `GmailConnecting`,
  `GmailDenied`, `GmailLinked`, `GmailBroken`, `GmailConfirmRemove`, `GmailRemovedRevokeFailed`,
  `GmailEditor`, `GmailViewerNotLinked`, `SendReady`, `SendConfirm`, `Sending`, `SendFailed`,
  `SendUnknown`, `SendResendConfirm`, `SendSent`, `SendMarkedManual`, `SendNotLinked`, `SendBroken`,
  `SendNoEmail`, `SendEditor`, `SendViewerSent`, `GmailPhone`, `SendPhone`. Gmail bağlantısı
  Markalar başlığından açılan ayrı bir görünümdür; gönderim, onaylı e-posta taslağının altındaki
  "Gmail ile gönderim" bölümündedir (0013 taslak görünümü). Ekran metinleri tasarımdaki gibidir. Bu
  sürümden sonraki tasarım değişikliği bir spec değişikliğidir (R-08).
- **Accessibility:** akışlar yalnızca klavyeyle tamamlanır; onay adımı diyalogdur (odak içinde kalır,
  Esc kapatır, odak geri döner); "gönderiliyor", "gönderildi" ve "gönderilemedi" ekran okuyucuya
  duyurulur; rozetler metin taşır; metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: external-accounts` — Gmail erişim bilgisi ve hesap adına gönderim.
  `Sensitive area: contact-data` — markanın e-postası (alıcı) ve gönderilen metin.
  `Sensitive area: user-authentication` — üçüncü taraf OAuth akışı. VERIFY yetki, izolasyon,
  "erişim bilgisi sızmaz" ve "iki kez gönderilmez" kriterlerinde kodu bilerek bozar; her fix turundan
  sonra review; tek geçişli review yok.
- Google uygulaması test modunda çalışır; şirketin Gmail hesabı test kullanıcısı olarak eklenir
  (C-5). Google'ın uygulama doğrulaması bu işin dışındadır (SaaS açılışına). Google Cloud projesi ve
  OAuth istemcisini insan oluşturur; adımlar planda.
- Testlerde gerçek Gmail çağrılmaz; Gmail sahte bir istemciyle taklit edilir. VERIFY'da insanın
  bağladığı gerçek hesapla, insanın seçtiği bir test adresine en az bir gerçek gönderim yapılır.
- Gönderim 30 saniyeyi geçerse zaman aşımı sayılır (R-7a). Saatler Türkiye saatiyle gösterilir.
- Mimari karar: PLAN adımında, build başlamadan önce ADR 0005 "Dış hesap bağlantıları" yazılır
  (OAuth akışı, erişim bilgisinin hangi serviste ve hangi anahtarla şifreli saklandığı); Meta ve
  Google İşletme bağlantıları da bu kararı kullanır (G-8).
- ADR 0002 yol haritasına tek satırlık not eklenir: "Numaralar kaydı; sıra geçerli". Bu, 0014'ün
  PR'ına girer (G-9).
- Boyut: spec'te iki yetenek var (bağlantı, gönderim). Bölme değerlendirildi ve tek spec kaldı:
  bağlantı tek başına kullanıcıya değer üretmez (G-10).
- Out of scope:
  - Gelen cevapların okunması, hatta düşmesi, cevap taslağı (0015 ve sonrası; posta kutusunu okuma
    izni Google'ın kısıtlı izin sınıfındadır, ayrı değerlendirme ister).
  - DM gönderimi ya da Instagram otomasyonu (BR-6).
  - Toplu gönderim, zamanlanmış gönderim, ek dosya, CC/BCC, alıcının elle değiştirilmesi.
  - HTML e-posta, imza şablonu, takip/okundu bilgisi.
  - Üye başına Gmail hesabı; Gmail dışı e-posta sağlayıcıları.
  - Google uygulama doğrulaması ve güvenlik denetimi.

## Acceptance criteria
- [x] AC-1 — Yönetici (sahip dahil) Google izin ekranından geçerek şirkete bir Gmail hesabı bağlar;
  istenen izin yalnızca gönderimdir; ekran bağlı adresi, bağlayan üyeyi ve zamanı gösterir. Başka
  hesap bağlanınca eskisinin yerini alır. İzin verilmeden dönülürse bağlantı kurulmaz ve "Bağlantı
  kurulmadı" görünür.
- [x] AC-2 — Bağlantı kaldırılınca saklanan erişim bilgisi hemen silinir ve sonraki gönderim "bağlı
  değil" sebebiyle reddedilir; Google'daki iznin geri alınması başarısız olsa da silme gerçekleşir ve
  ekran bunu not eder; önceki gönderim kayıtları kalır.
- [x] AC-3 — Google erişimi reddedince bağlantı "Bağlantı koptu" olur, gönderim sabit sebeple reddedilir
  ve "Gmail bağlantısı koptu; Yönetici yeniden bağlamalı" görünür; yeniden bağlanınca gönderim yapılır.
- [x] AC-4 — Yönetici onaylı bir e-posta taslağını onay adımından (gönderen, alıcı, konu) geçerek
  gönderir; giden e-postanın alıcısı markanın kayıtlı e-postası, konusu ve gövdesi onaylanan metnin
  aynısıdır, CC/BCC/ek yoktur; taslak "Gönderildi" olur ve gönderen, zaman, alıcı listede ve taslakta
  görünür. Gönderen adı şirket adı, adresi bağlı Gmail adresidir; e-posta düz metin ve UTF-8'dir,
  Türkçe karakterli konu ve gövde bozulmadan görünür. Onay adımında vazgeçilirse hiçbir şey
  gönderilmez.
- [x] AC-5 — Gönderim reddedilir ve kontrol ekranda yoktur: onaylanmamış taslak, DM taslağı, markanın
  e-postası boş (açıklama görünür), Gmail bağlı değil (açıklama; Yönetici'ye bağlantı yolu), Editör,
  İzleyici. Her ret sabit sebep kodu ve Türkçe mesajla döner.
- [x] AC-6 — Gönderilmiş taslak bir daha gönderilemez ve silinemez; aynı taslak için aynı anda gelen iki
  gönderim isteğinden en fazla biri e-posta gönderir; gönderim sürerken arayüz ikinci gönderim
  yapmaz. "Taslak olarak çoğalt" yeni bir Taslak açar.
- [x] AC-7 — Gönderim sonucu belli şekilde başarısız olunca (Gmail reddi, ağ hatası, Gmail gönderim
  sınırı) taslak onaylı kalır, "Gönderildi" olmaz, sabit sebep kodu ve Türkçe mesaj döner ("Tekrar
  dene"); yanıtta erişim bilgisi ya da Google'ın iç ayrıntısı yoktur.
- [x] AC-7a — Gönderim 30 saniyede bitmezse ya da Gmail'den kesin cevap alınamazsa (A-2) taslak
  "Gönderim sonucu bilinmiyor" olur, Gönderilenler notu
  görünür ve normal gönder kontrolü yoktur; "Gönderildi olarak işaretle" taslağı Gönderildi yapar ve
  kayıt "elle işaretlendi" der (e-posta gönderilmez); "Yine de gönder" ayrı onaydan sonra gönderir;
  bu iki kontrol yalnızca Yönetici'dedir.
- [x] AC-8 — Gönderimden sonra marka Aday ise "Aşamayı İletişime geçildi yap" önerisi çıkar; aşama
  kendiliğinden değişmez; öneri kabul edilince 0012'nin aşama değişikliği ve geçmiş kaydı yapılır,
  bu arada aşama değiştiyse 0012 R-9 geçerlidir.
- [x] AC-9 — Bağlantıyı yalnızca o şirketin Yöneticisi kurar ve kaldırır; bağlantı yalnızca creator
  türü şirkette vardır; bağlayan üye ayrılınca ya da rolü değişince bağlantı ve "bağlayan" kaydı kalır; Editör ve İzleyici yalnızca
  durumu görür, istekleri reddedilir. Bir şirketin bağlantısı başka bir şirketin hiçbir gönderiminde
  kullanılmaz; yerel işletme türü ve görülemeyen şirkette istekler "şirket yok" gibi yanıtlanır.
- [x] AC-10 — Gmail erişim bilgisi hiçbir yanıtta, logda, hata mesajında ya da web paketinde yoktur ve
  saklanırken şifrelidir (saklanan değer düz metin değildir); gönderilen metin ve alıcı adres loga
  yazılmaz, yalnızca sonuç ve sebep loglanır.
- [x] AC-11 — Ekranlar User experience'taki her durumu tasarım bağlantısındaki gibi gösterir; akışlar yalnızca klavyeyle tamamlanır,
  onay adımı diyalog kurallarına uyar, gönderim durumları duyurulur, telefon genişliğinde tek sütun;
  otomatik erişilebilirlik denetimi ihlal göstermez. VERIFY'da gerçek hesapla en az bir gerçek
  gönderim insan tarafından gözlemlenir (Türkçe karakterler, gönderen adı dahil).

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 1 (A-4: R-7a/AC-7a metni A-2'ye göre; plan amendment'ları A-1…A-5) |
| Fix rounds | 2 (review 1 → fix-1, review 2 → fix-2) |
| Review findings: real / noise / deferred | 15 / 6 / 5 (review 1–3 + verify 1; B-046, B-047, B-048, B-049, B-050; review 2 Info-1 investigate → VERIFY'da insan gözlemiyle sorun yok) |
| Regressions introduced | 0 |
| Bugs escaped to production | 0 (henüz canlıda değil) |
| Builder · Claude subagent tokens (review + verify) | Claude Code (ADR 0003 kural 7 istisnası) · ~251k review (3 tur) + ~204k verify (1 tur) |
