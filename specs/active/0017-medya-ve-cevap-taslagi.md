# Spec 0017 — Medya kütüphanesi ve gelen cevaba AI taslağı

- Status: In progress
- Mode: lite
- Plan: `specs/plans/0017-plan.md`
- Self-critique: done — G-1–G-9, önerilerin aynen kabulü (Galip Badem, 2026-12-11)
- Source: ADR 0002 yol haritası madde 4 (medya kütüphanesi; "numaralar kaydı; sıra geçerli") ve madde
  3'ün son parçası (cevap taslağı; ADR 0004 Revisit triggers "gelen e-postaya cevap taslağı … KVKK
  kararı"); spec 0016 Out of scope ("AI ile cevap taslağı"). CLARIFY kararları C-1–C-7: Galip Badem,
  2026-12-11 (önerilerin aynen kabulü — "önerilerini onaylıyorum"); C-1 KVKK kararı insanın, hukuki
  görüş alınmadı.
- Supersedes: 0016/AC-6 (istenen izin: gönderim + `gmail.readonly`; ADR 0006'nın yerini ADR 0007 alır)
- Design: https://claude.ai/artifact/WATA7rfPwNpUjstDsxwPSV — sürüm `1797001689-39be`, 2026-12-11, 0015/0016
  görsel diliyle; "Spec 0017 — medya kütüphanesi ve cevap taslağı" bölümü (self-critique G-1)

## Intent
Ekip şirketin görsel ve videolarını telefonda ve Drive'da dağınık tutuyor; markadan gelen cevaba da
panelden çıkıp Gmail'de kendisi yazıyor. Bu iş iki şey getirir: her şirketin kendi medya kütüphanesi
(yalnızca o şirketin üyelerine açık) ve markadan gelen cevaba, aynı yazışmada gidecek bir AI cevap
taslağı (insan onayından geçerek). Başarı: medya ve cevaplaşma panelden yürür; gelen metin panelde
saklanmaz ve AI'a yalnızca en az bilgiyle gider. Bilerek yapılmayanlar: medyayı e-postaya ek yapmak,
video düzenleme ve kare çıkarma, şirketler arası paylaşım, klasörler, otomatik (insansız) cevap.

## Requirements

### Medya kütüphanesi
- R-1 — Her şirketin (creator ve yerel işletme, C-7) bir medya kütüphanesi vardır; içeriği yalnızca o
  şirkette rolü olan üyelere görünür. Görülemeyen şirket "şirket yok" gibi yanıtlanır (0010).
- R-2 — Editör ve Yönetici dosya yükler; İzleyici görür ve indirir; yalnızca Yönetici siler (onayla,
  kalıcı; dosya ve kaydı birlikte) (C-6). Yükleyen yalnızca kendi bitmemiş yüklemesini geri verebilir
  (review round 1 F-3, onay: Galip Badem, 2026-12-12).
- R-3 — Kabul edilen dosyalar: görsel JPG, PNG, WebP (en fazla 20 MB) ve video MP4, MOV (en fazla
  500 MB). Tür, uzantıdan değil dosyanın içeriğinden doğrulanır; uyuşmayan ya da desteklenmeyen dosya
  sabit sebep koduyla reddedilir. Şirket başına toplam 20 GB; sınırı aşacak yükleme reddedilir ve
  kalan alan görünür (C-5).
- R-4 — Her yükleme yeni bir kayıttır; hiçbir dosya üzerine yazılmaz (domain: değişmez medya). Kayıt:
  dosya adı (düzenlenebilir, en fazla 120 karakter), tür, boyut, yükleyen üye, zaman, en fazla 5 etiket
  (her biri en fazla 30 karakter). Görselde önizleme; videoda süre ve tarayıcıda oynatma (C-7).
- R-5 — Kütüphane en yeni önce listelenir; ada ve etikete göre arama, türe göre süzme vardır. Klasör
  yoktur (C-6).
- R-6 — Dosyaya yalnızca kısa ömürlü, o kullanıcı için üretilmiş bağlantıyla erişilir; kalıcı herkese
  açık bağlantı yoktur: indirme bağlantısı yalnızca kayıt varken üretilir ve 5 dakika geçerlidir.
  Depolama erişim bilgisi web paketinde ve yanıtlarda bulunmaz (C-4, G-7). Medya hiçbir AI'a ya da
  dış servise gönderilmez; yalnızca şirketin deposunda durur (G-9).
- R-6a — Yükleme tamamlanana kadar kayıt listede görünmez; yarım kalan yükleme 24 saat sonra temizlenir.
  Alan sınırı eşzamanlı yüklemelerde de aşılmaz. Silmede kayıt hemen gider, depodaki dosya hemen
  silinir; silinemezse yeniden denenir ve bu arada hiçbir bağlantı üretilmez (G-7, G-8).

### Gelen cevaba AI taslağı
- R-7 — Gönderilmiş ve cevabı olan bir e-postada (0016) Editör ya da Yönetici "Cevap taslağı hazırla"
  der; taslak her seferinde bir insan isteğiyle üretilir, kendiliğinden üretilmez (C-1).
- R-8 — Panel, taslak için yazışmadaki en son (markadan gelen, otomatik olmayan) cevabın metnini
  Gmail'den o anda okur; metin panelde saklanmaz, loglanmaz ve taslak üretildikten sonra atılır (C-2).
- R-9 — AI'a giden: temizlenmiş cevap metni (alıntılanan eski yazışma ve imza bloğu bilinen kalıplarla
  çıkarılmış — en iyi çaba, G-3; e-posta adresleri, telefon numaraları ve cevap verenin görünen adı
  temizlikten bağımsız olarak her durumda maskelenmiş; HTML cevapta düz metin bölümü, yoksa etiketleri
  temizlenmiş metin, ekler hiç okunmaz, G-4), bizim gönderdiğimiz e-postanın onaylı metni, markanın ve
  şirketin 0013'teki alanları, dil ve isteğe bağlı ek talimat. Gitmeyen: cevap verenin adı ve adresi,
  kişiler, not, başka yazışmalar (C-1). Taslak her zaman o anki en son cevaba yanıttır (G-6); dil
  0013'teki gibi seçilir, varsayılan Türkçe (G-5).
- R-10 — Üretilen taslak, markanın normal e-posta taslağıdır (0013): düzenlenir, onaylanır, günlük 30
  taslak hakkından düşer. Taslak hangi cevaba yanıt olduğunu taşır (C-3).
- R-11 — Onaylı cevap taslağı 0014/0015 gönderim akışıyla gider; e-posta aynı Gmail yazışmasının içine
  cevap olarak düşer (konu "Re: …", yazışmaya bağlı). Alıcı seçiminde, cevabı yazan adres markanın kişisi
  ise varsayılan Kime'dir; değilse önce kişi olarak eklenmesi önerilir (0015 kuralı: alıcı yalnızca
  kişidir) (C-3).
- R-12 — Gmail bağlantısı cevap metnini okumak için `gmail.readonly` iznini ister (ADR 0007, 0016'nın
  `gmail.metadata` kararının yerine). Okuma izni olmayan bağlantıda "Cevap taslağı hazırla" yerine
  "Gmail'i yeniden bağlayın" görünür; 0016'nın cevap takibi hem yalnızca başlık izniyle bağlı hem yeni
  izinle bağlı bağlantıda çalışmaya devam eder (C-2, G-2).
- R-13 — Hatalar sabit sebep koduyla: cevap bulunamadı / silinmiş, yalnızca otomatik yanıt var, metin
  boş ya da çok uzun (temizlenmiş metin en fazla 5000 karakter; fazlası kırpılır ve ekran bunu söyler),
  AI zaman aşımı / reddi (0013 kodları), günlük hak doldu, Gmail bağlantısı yok/koptu.

## User experience
- **Flow (medya):** şirket menüsü → "Medya" → liste (önizlemeler) → "Yükle" (sürükle-bırak ya da dosya
  seç; ilerleme) → dosya ayrıntısı (ad ve etiket düzenleme, indir; Yönetici için sil + onay).
- **Flow (cevap taslağı):** marka → İletişim taslakları → gönderilmiş taslak → cevap bölümü (0016) →
  "Cevap taslağı hazırla" (dil, ek talimat) → hazırlanıyor → yeni taslak açılır (cevap verdiği iletinin
  zamanı ve "Re:" konusu) → düzenle → onayla → Gmail ile gönder (aynı yazışmaya).
- **States:**
  - medya listesi: boş (Editör/Yönetici: "İlk dosyayı yükle"; İzleyici: açıklama) · yükleniyor · dolu
    · arama/süzme eşleşmedi · alan kullanımı (ör. 3,2 / 20 GB) · hata
  - yükleme: seçildi · ilerleme · tamamlandı · reddedildi (tür, boyut, alan dolu) · ağ hatası (tekrar dene)
  - dosya ayrıntısı: görsel önizleme · video oynatıcı · ad/etiket düzenleme hataları · silme onayı ·
    silindi · bulunamadı
  - cevap taslağı: hazırla kontrolü · hazırlanıyor · taslak hazır · okuma izni yok ("yeniden bağlayın")
    · yalnızca otomatik yanıt · cevap silinmiş · metin kırpıldı notu · günlük hak doldu · AI hatası
  - telefon genişliği: tek sütun; medya ızgarası iki sütun
- **Design reference:** https://claude.ai/artifact/WATA7rfPwNpUjstDsxwPSV — sürüm `1797001689-39be`, 2026-12-11; artboard'lar: `MediaList`,
  `MediaStates`, `MediaUpload`, `MediaDetail`, `MediaVideo`, `MediaDelete`, `ReplyDraftStart`,
  `ReplyDraftReady`, `MediaPhone`. Ekran metinleri tasarımdaki gibidir. Bu sürümden sonraki tasarım
  değişikliği bir spec değişikliğidir (R-08).
- **Accessibility:** yükleme yalnızca klavyeyle (dosya seçme düğmesi; sürükle-bırak ek kolaylık);
  ilerleme ve sonuç duyurulur; önizlemelerde alternatif metin dosya adıdır; video oynatıcı tarayıcının
  kendi kontrolleri; silme onayı diyalog kuralları; metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: raw-media-confidentiality` — yayınlanmamış görsel ve videolar.
  `Sensitive area: contact-data` — gelen cevabın metni (kişisel veri; KVKK).
  `Sensitive area: external-accounts` — `gmail.readonly` ve aynı yazışmaya gönderim.
  VERIFY yetki, izolasyon, "metin saklanmaz/loglanmaz", "AI'a ad/adres gitmez", tür doğrulama ve alan
  sınırı kriterlerinde kodu bilerek bozar; her fix turundan sonra review; tek geçişli review yok.
- KVKK (C-1): gelen cevap metninin yurt dışındaki model sağlayıcısına (Anthropic) aktarımı insanın
  kararıdır; hukuki görüş alınmadı. Karar, aktarılan alanlar ve gerekçe PLAN'da ADR 0007'ye yazılır
  (ADR 0004 Revisit trigger). Model sağlayıcısının veri saklama koşulu ADR'de not edilir.
- Mimari kararlar, PLAN'da build'den önce: ADR 0007 (`gmail.readonly`, metin okunur-atılır, AI'a giden
  alanlar; ADR 0006'nın yerini alır), ADR 0008 (medya deposu: S3 uyumlu nesne deposu — üretimde
  Cloudflare R2, geliştirme ve testte yerel MinIO; kısa ömürlü imzalı bağlantılar; sağlayıcı ve bütçe
  insanın onayıyla).
- Test modu sürer (0014 C-5): `gmail.readonly` de kısıtlı sınıfta; Google doğrulaması kapsam dışı.
- Testlerde gerçek Gmail, gerçek AI ve gerçek bulut deposu çağrılmaz; sahteleriyle taklit edilir.
  VERIFY'da insan: gerçek bir dosya yüklemesi ve gerçek bir cevaba gerçek taslak + aynı yazışmaya gönderim.
- Split: proposed 0017 (medya kütüphanesi) + 0018 (cevap taslağı) — iki bağımsız yetenek, ~17 kriter;
  kept as one — Galip Badem, 2026-12-11, kullanıcı kararı ("ikisini tek specte yap").
- Out of scope:
  - Medyayı e-postaya ya da taslağa ek yapmak; Instagram/Google'a yayın (sonraki maddeler).
  - Video düzenleme, kare/önizleme üretimi, görsel kırpma ya da sıkıştırma.
  - Şirketler arası medya paylaşımı, klasörler, sürüm geçmişi, çöp kutusu.
  - Gelen cevap metnini panelde gösterme ya da saklama; otomatik cevap; birden çok cevabı birlikte
    yanıtlama; cevabın ekleri.
  - Google uygulama doğrulaması ve güvenlik denetimi.

## Acceptance criteria
- [ ] AC-1 — Editör ve Yönetici kabul edilen bir görseli ve videoyu yükler; kayıt dosya adı, tür, boyut,
  yükleyen ve zamanla listede en üstte görünür; görselin önizlemesi, videonun süresi ve oynatıcısı vardır.
- [ ] AC-2 — Tür içerikten doğrulanır: uzantısı değiştirilmiş dosya, desteklenmeyen tür, 20 MB'ı aşan
  görsel, 500 MB'ı aşan video ve şirketin 20 GB'ını aşacak yükleme sabit sebep koduyla reddedilir ve
  hiçbir şey saklanmaz; alan kullanımı görünür.
- [ ] AC-3 — Ad (≤120) ve etiketler (≤5, her biri ≤30) düzenlenir; sınır dışı değerler reddedilir; arama
  ada ve etikete, süzme türe göre çalışır; eşleşme yoksa ilgili durum görünür; dosya hiçbir zaman üzerine
  yazılmaz (aynı adla yükleme yeni kayıttır).
- [ ] AC-4 — İzleyici listeyi görür ve indirir, yükleme/düzenleme/silme kontrolleri yoktur ve istekleri
  reddedilir; silmeyi yalnızca Yönetici onayla yapar, dosya ve kayıt birlikte gider.
- [ ] AC-5 — Bir şirketin medyası başka şirketin hiçbir isteğinde görünmez ve indirilemez; dosyaya
  yalnızca kısa ömürlü bağlantıyla erişilir (süresi geçince açılmaz); depolama erişim bilgisi yanıtlarda,
  loglarda ve web paketinde yoktur; görülemeyen şirket "şirket yok" gibi yanıtlanır. Silinmiş dosyanın
  bağlantısı üretilmez; medya hiçbir AI ya da dış servis isteğinde bulunmaz (G-7, G-9).
- [ ] AC-5a — Yükleme tamamlanmadan kayıt listede görünmez; aynı anda gelen iki yükleme şirketin 20 GB
  sınırını aşamaz; yarım kalan yükleme 24 saat sonra temizlenir (G-8).
- [ ] AC-6 — Ekranlar medya durumlarını tasarımdaki gibi gösterir; yükleme klavyeyle yapılır, ilerleme ve
  sonuç duyurulur; telefonda ızgara iki sütun.
- [ ] AC-7 — Cevabı olan gönderilmiş e-postada Editör/Yönetici "Cevap taslağı hazırla" ile, en son
  otomatik olmayan cevaba yanıt olan bir e-posta taslağı üretir; taslak düzenlenir, onaylanır ve günlük
  haktan düşer; kendiliğinden taslak üretilmez.
- [ ] AC-8 — AI'a giden istek temizlenmiş cevap metnini (alıntı ve imza çıkarılmış, adres ve telefon
  maskelenmiş), gönderdiğimiz onaylı metni ve 0013 alanlarını taşır; cevap verenin adı ve adresi,
  kişiler ve not taşımaz — temizlik bir kalıbı kaçırsa bile ad ve adres maskesi uygulanır (G-3); HTML
  cevap metne çevrilir, ekler okunmaz (G-4); taslak en son cevaba yanıttır (G-6).
- [ ] AC-9 — Cevap metni veritabanına yazılmaz, loglanmaz, hata mesajına girmez; Gmail'den yalnızca
  taslak isteği sırasında okunur.
- [ ] AC-10 — Onaylı cevap taslağı gönderilince e-posta aynı Gmail yazışmasına cevap olarak düşer (konu
  "Re: …", yazışma başlıkları ilk iletiye bağlı); alıcı kuralı 0015 gibidir (yalnızca kişiler).
- [ ] AC-11 — Okuma izni olmayan bağlantıda "Cevap taslağı hazırla" yerine "Gmail'i yeniden bağlayın"
  görünür ve Gmail'e metin isteği gitmez; 0016'nın cevap takibi hem yalnızca başlık izniyle bağlı hem
  `gmail.readonly` ile bağlı bağlantıda çalışmaya devam eder (G-2).
- [ ] AC-12 — Hata durumları sabit sebep ve Türkçe mesajla: yalnızca otomatik yanıt, cevap silinmiş,
  metin 5000 karakteri aşıyor (kırpılır, not görünür), AI zaman aşımı/reddi, günlük hak doldu, Gmail
  bağlı değil/koptu; hiçbirinde taslak açılmaz (kırpma hariç) ve hak düşmez.
- [ ] AC-13 — İzleyici cevap taslağı hazırlayamaz (kontrol yok, istek reddedilir); başka şirketin
  yazışması ya da bağlantısı hiçbir zaman kullanılmaz.
- [ ] AC-14 — Ekranlar cevap taslağı durumlarını tasarımdaki gibi gösterir; akış klavyeyle tamamlanır;
  "hazırlanıyor" ve sonuç duyurulur; otomatik erişilebilirlik denetimi ihlal göstermez. VERIFY'da insan
  gerçek bir yükleme ve gerçek bir cevaba gerçek taslak + aynı yazışmaya gönderim gözlemler.

## Definition of Done
- [ ] Every acceptance criterion mapped to proof (test or reproducible observation)
- [ ] `scripts/check` green
- [ ] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [ ] Docs / ADRs updated if behavior or architecture changed
- [ ] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | |
| Fix rounds | |
| Review findings: real / noise / deferred | |
| Regressions introduced | |
| Bugs escaped to production | |
