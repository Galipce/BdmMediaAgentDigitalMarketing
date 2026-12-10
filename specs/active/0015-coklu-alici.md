# Spec 0015 — Markanın iletişim kişileri ve çoklu alıcıyla gönderim (mini)

- Status: In progress
- Mode: lite
- Plan: `specs/plans/0015-plan.md`
- Self-critique: done — G-1–G-9, önerilerin aynen kabulü (Galip Badem, 2026-12-10)
- Source: B-048 (`specs/backlog.md`; spec 0014 VERIFY round 1, insan gözlemi) + B-046 (onay adımında
  görülen alıcının sunucuda doğrulanması; review 0014 round 1 L-2). ADR 0002 yol haritası "numaralar
  kaydı; sıra geçerli" notu gereği 0015 numarası bu işe verildi. CLARIFY kararları C-1–C-7: Galip
  Badem, 2026-12-10 (önerilerin aynen kabulü — "önerilerinle devam").
- Design: https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm `1796910726-c3c1`, 2026-12-10,
  0014 görsel diliyle; "Spec 0015" bölümü (self-critique G-1; onay: Galip Badem, 2026-12-10)
- Supersedes: 0012/AC-2, 0012/AC-3 (e-posta alanı → iletişim kişileri), 0012/AC-5 (e-posta düzenleme
  → kişi yönetimi), 0014/AC-4 (tek alıcı, CC yok), 0014/AC-5 (markanın e-postası boş → kişi yok)

## Intent
thedidivibe'nin Yöneticisi onaylı iş birliği e-postasını bugün yalnızca markanın tek kayıtlı adresine
gönderebiliyor; markanın PR ve pazarlama sorumlusu gibi birden çok muhatabı olduğunda diğerleri
dışarıda kalıyor. Bu değişiklikle markada birden çok iletişim kişisi tutulur, onay adımında her kişi
"Kime" ya da "Bilgi (CC)" olarak seçilir ve gönderim kaydı bütün alıcıları gösterir. Bilerek
yapılmayanlar: BCC, elle yazılan alıcı, ek dosya, toplu ya da zamanlanmış gönderim.

## Decisions (CLARIFY, 2026-12-10)
- C-1 — Adresler markada bir **iletişim kişileri** listesinde tutulur: her kişide e-posta (zorunlu)
  ve isteğe bağlı kısa bir ad/etiket ("Ayşe — PR"). Bugünkü tek e-posta listenin ilk ve **birincil**
  kişisi olur (0012 R-2'deki "ayrı iletişim kişisi adı yoktur" kararı bu işle değişir).
- C-2 — Gönderimde elle adres yazılmaz; her alıcı markanın kayıtlı kişilerinden seçilir. Yeni kişi
  gerekiyorsa önce markaya eklenir.
- C-3 — Kime/CC seçimi gönderimdeki onay adımında yapılır: her kişi için "Kime · CC · Gönderme";
  varsayılan birincil kişi Kime'dedir, diğerleri Gönderme. En az bir Kime zorunludur.
- C-4 — Sınırlar: markada en fazla 5 kişi; bir e-postada Kime + CC toplamı en fazla 5; aynı adres
  bir markada iki kez kayıtlı olamaz.
- C-5 — Kişileri, bugün markanın e-postasını düzenleyebilen yönetir: Editör ve Yönetici (0012 R-6).
  Gönderim yalnızca Yönetici'de kalır (0014 R-4).
- C-6 — Gönderim kaydı, gönderim anındaki Kime ve CC adreslerini kendi içinde saklar; kişinin sonradan
  silinmesi ya da değişmesi kaydı etkilemez.
- C-7 — B-046 bu işe dahildir: gönderim isteği seçilen alıcıları taşır; sunucu her birinin gönderim
  anında hâlâ markanın kişisi olduğunu doğrular, değilse sabit bir sebeple reddeder.

## Self-critique decisions (2026-12-10)
- G-1 — Tasarım 0014 artifact'ının "Spec 0015" bölümünde; sabit sürüm Design satırında.
- G-2 — "Marka ekle" formunda "E-posta" alanı kalır; doluysa birincil kişi olur. Düzenleme formunda
  e-posta alanı yoktur; kişiler "İletişim kişileri" bölümünden yönetilir.
- G-3 — Marka listesindeki arama değişmez (ad ve Instagram adı); kişi e-postaları aranmaz.
- G-4 — "Sonuç bilinmiyor" durumunda "Yine de gönder" alıcıları yeniden doğrular (CB-6);
  "Gönderildi olarak işaretle" o denemenin alıcılarını doğrulamadan, olduğu gibi kaydeder.
- G-5 — Kime ve CC başlıklarında yalnızca adres bulunur; kişinin adı/etiketi karşı tarafa gitmez.
- G-6 — Kişi düzenlemede son kaydeden kazanır (0012 R-9 gibi); 5 kişi sınırı ve aynı adres kuralı
  eşzamanlı isteklerde de korunur.
- G-7 — Marka silinince kişileri de kalıcı olarak silinir (0012 R-7).
- G-8 — Sıra: birincil en üstte, diğerleri eklenme sırasıyla; birincil yalnızca "Birincil yap" ile
  değişir.
- G-9 — Tek spec (bkz. Constraints).

## Changed behavior
- [ ] CB-1 — Editör ve Yönetici markaya iletişim kişisi ekler, kişinin e-postasını ve adını
  düzenler, kişiyi siler ve başka bir kişiyi birincil yapar; marka sayfası kişileri birincil üstte
  olacak şekilde ad ve e-postasıyla gösterir. İzleyici listeyi görür, kontrolleri yoktur ve
  istekleri reddedilir.
- [ ] CB-2 — Kişi kuralları: e-posta 0012'deki e-posta kuralıyla doğrulanır (geçerli adres, en fazla
  254); ad isteğe bağlı, en fazla 60 karakter; aynı markada aynı e-posta (büyük/küçük harf ve
  baştaki/sondaki boşluk farkı yok sayılarak) ikinci kez eklenemez; 6. kişi reddedilir — aynı anda
  gelen iki ekleme de 6. kişiyi oluşturamaz (G-6); birincil kişi silinince listedeki bir sonraki
  kişi birincil olur; sıra birincil üstte, diğerleri eklenme sırasıyla (G-8). "Marka ekle"
  formundaki e-posta doluysa birincil kişi olur; düzenleme formunda e-posta alanı yoktur (G-2).
  Marka silinince kişileri de silinir (G-7). Her ret sabit sebep kodu ve Türkçe mesajla döner.
- [ ] CB-3 — Mevcut veri: bugün e-postası kayıtlı her marka, değişiklikten sonra o adresi adsız ve
  birincil tek kişi olarak taşır; e-postası boş markanın kişi listesi boştur. Daha önce gönderilmiş
  taslakların kaydı aynı alıcıyı Kime olarak gösterir.
- [ ] CB-4 — Onay adımı markanın her kişisini "Kime · CC · Gönderme" seçimiyle gösterir; açılışta
  birincil kişi Kime'de, diğerleri Gönderme'dedir. Kime boşken ya da Kime + CC 5'i aşarken "Gönder"
  çalışmaz ve sebebi görünür. Giden e-postanın Kime ve CC başlıkları seçilenlerin aynısıdır; BCC ve
  ek yoktur; konu, gövde, gönderen adı ve düz metin UTF-8 kuralı 0014'teki gibidir.
- [ ] CB-5 — Markanın hiç kişisi yoksa gönder kontrolü yoktur ve "Markanın iletişim kişisi yok"
  açıklaması görünür (Editör/Yönetici için kişi eklemeye yönlendirme).
- [ ] CB-6 — Sunucu gönderim isteğindeki alıcıları doğrular: her biri gönderim anında markanın
  kişisi olmalı, en az bir Kime olmalı, toplam 5'i aşmamalı, aynı adres iki kez seçilmemeli; aksi
  hâlde e-posta gönderilmez, taslak onaylı kalır ve sabit bir sebep kodu döner (ör. onay adımı
  açıkken başka bir üye kişiyi sildiyse "Alıcılar değişti; yeniden seçin" ve onay adımı güncel
  listeyle yeniden açılır). Giden e-postanın Kime ve CC başlıklarında yalnızca adres vardır, kişi
  adı yoktur (G-5).
- [ ] CB-7 — Gönderilen taslak listede ve taslakta gönderen üyeyi, zamanı ve Kime ile CC adreslerini
  ayrı ayrı gösterir. "Gönderim sonucu bilinmiyor" durumunda "Gönderildi olarak işaretle" o denemenin
  alıcılarını doğrulamadan, olduğu gibi kaydeder; "Yine de gönder" o denemenin alıcılarına gider,
  ayrı onay adımı bu alıcıları gösterir ve alıcılar CB-6'daki gibi yeniden doğrulanır (G-4).
- [ ] CB-8 — Kişi adları ve e-postaları kişisel veridir: yalnızca o şirkette rolü olan üyelere
  görünür; hiçbir log satırına, hata yanıtına ve AI'ya giden isteğe yazılmaz.

## Preserved behavior
- [ ] PB-1 — Gönderimi yalnızca Yönetici yapar; onaysız taslak, DM taslağı, Gmail bağlı değil ve
  bağlantı koptu durumlarında gönder kontrolü yoktur ve istek reddedilir (0014 AC-5'in kişi dışı
  kısmı).
- [ ] PB-2 — Aynı taslak iki kez gönderilmez: aynı anda iki istekten en fazla biri e-posta gönderir;
  gönderilmiş taslak tekrar gönderilmez ve silinmez; zaman aşımı "Gönderim sonucu bilinmiyor" olur
  (0014 AC-6, AC-7, AC-7a).
- [ ] PB-3 — İzolasyon: bir şirketin kişileri ve Gmail bağlantısı başka şirketin hiçbir isteğinde
  kullanılmaz; başka şirketin ya da görülemeyen şirketin markası "marka yok" gibi yanıtlanır;
  yerel işletme türünde kişi istekleri de "şirket yok" gibi yanıtlanır (0010, 0012 AC-1, 0014 AC-9).
- [ ] PB-4 — Marka ekleme ve düzenlemenin geri kalanı (ad, Instagram, web sitesi, kategori, not,
  aşama, aynı ad/Instagram kuralı, silme, geçmiş), marka listesindeki arama (ad ve Instagram adı,
  G-3) ve AI taslak üretimi değişmez; AI'ya markanın
  e-postası ve kişileri gitmez (0012, 0013 R-3).
- [ ] PB-5 — Gmail erişim bilgisi hiçbir yanıtta, logda ve web paketinde yoktur; gönderilen metin ve
  alıcılar loga yazılmaz (0014 AC-10).

## User experience
- **Flow (Editör / Yönetici, kişiler):** marka sayfası → "İletişim kişileri" bölümü → "Kişi ekle"
  (e-posta, ad) → kaydet; her satırda "Düzenle", "Sil" (onaylı), "Birincil yap".
- **Flow (Yönetici, gönderim):** onaylı e-posta taslağı → "Gmail ile gönder" → onay adımı: gönderen,
  kişi listesi (Kime · CC · Gönderme), konu → "Gönder" → 0014'teki akış.
- **States:** kişi listesi boş (Editör/Yönetici: "İlk kişiyi ekle"; İzleyici: düğmesiz açıklama) ·
  dolu (birincil rozetli) · ekleme/düzenleme formu ve hataları · silme onayı · 5 kişide "Kişi ekle"
  yok ve sebebi görünür · onay adımında alıcı seçimi · Kime yok / 5'i aşan seçim hatası · "Alıcılar
  değişti" · markanın kişisi yok (gönder yok) · Gönderildi (Kime ve CC ayrı) · telefonda tek sütun.
- **Design reference:** https://claude.ai/artifact/3L2bfTEVSuZezp7uQQGKS5 — sürüm `1796910726-c3c1`,
  2026-12-10; "Spec 0015" bölümündeki artboard'lar: `CtList`, `CtEmpty`, `CtViewer`,
  `CtViewerEmpty`, `CtLimit`, `CtAdd`, `CtEdit`, `CtErrors`, `CtDuplicate`, `CtConfirmDelete`,
  `RcConfirm`, `RcMixed`, `RcNoTo`, `RcChanged`, `RcNoContacts`, `RcSent`, `RcUnknown`, `RcResend`,
  `CtPhone`, `RcPhone`; bileşenler `BrandContactsView`, `RecipientsView`. 0012/0014 artboard'ları
  değişmedi (geçmiş tasarım olarak kalır).
- **Accessibility:** kişi listesi ve alıcı seçimi yalnızca klavyeyle kullanılır; her kişinin seçimi
  bir radyo grubudur (Kime · CC · Gönderme) ve etiketinde kişinin adı/e-postası vardır; seçim
  hataları duyurulur; birincil rozeti metin taşır; kontrast WCAG AA.

## Out of scope
- BCC; marka kişisi olmayan, elle yazılan alıcı; ek dosya; toplu ya da zamanlanmış gönderim.
- Kişi başına telefon, unvan ya da başka alan; kişilerin şirketler arasında paylaşılması.
- AI taslağının kişiye göre kişiselleştirilmesi (taslak markaya yazılır, kişi adı almaz).
- Gelen cevaplar (sonraki spec).

## Constraints
- `Sensitive area: contact-data` — markanın iletişim kişileri (ad, e-posta) ve alıcılar.
  `Sensitive area: external-accounts` — bağlı Gmail adına gönderim. VERIFY yetki, izolasyon,
  alıcı doğrulama ve "iki kez gönderilmez" kriterlerinde kodu bilerek bozar; her fix turundan sonra
  review; tek geçişli review yok.
- Boyut: iki yetenek (kişi yönetimi, alıcı seçimi). Bölme değerlendirildi; kişi listesi tek başına
  bugünkü tek e-postadan fazla değer üretmez, alıcı seçimi de listesiz olamaz — tek spec önerilir
  (G-9).

## Definition of Done
- [ ] `scripts/check` green
- [ ] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [ ] Criterion ↔ evidence table complete for CB-* **and** PB-* (UI: before/after screenshots, agent-captured, judged at SHIP)
- [ ] Spec moved to `specs/done/` (immutable there)
