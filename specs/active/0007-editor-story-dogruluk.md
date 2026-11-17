# Spec 0007 — Editör ve story doğruluk hataları (mini)

- Status: In progress
- Mode: lite
- Plan: `specs/plans/0007-plan.md`
- Self-critique: done
- Source: Denetim 2026-11-17 (Claude Code oturumu; 0005 ve 0006 Out of scope'tan devralındı) — netleştirme kararları 0007 S1–S6 ve self-critique G1–G3, Galip Badem, 2026-11-18
- Design: — (arayüz değişikliği yok)
- Supersedes: 0004/AC-2 (geri alma kaydının anlamı tanımlanır), 0004/AC-4 (komut seçimi, aralık ve hız kuralları tanımlanır)

## Intent
Creator'lar sesli komutla kurgu yaparken AI motoru bugün yanlış işlem üretiyor. "İlk 3 saniyeye
altyazı ekle" komutu kırpmaya dönüşüyor, yaygın aralık söyleyişleri anlaşılmıyor, hız sınırsız
(0x ya da 100x) kabul ediliyor ve "ilk 0 saniyeyi kes" sunucu hatası veriyor. Geri alma kaydı her
geri al/yinele adımında şişiyor. Story üretiminde 300 karakterlik geçerli bir konu sunucu hatasına
(500) ya da paylaşılan sözleşmeyi aşan kanca metnine yol açıyor. Ürün sahibi bu hataların, her biri
önce hatayı gösteren bir testle kanıtlanarak kapanmasını istiyor. Web'in AI motoruna bağlanması ve
web'deki kopya komut yorumlayıcısı bu işin kapsamı dışındadır (B-003, 0008).

## Changed behavior
- [ ] CB-1 — İşlemi eylem sözcüğü belirler: altyazı (`altyazı`, `caption`), b-roll (`b-roll`,
  `broll`), hız (`hız`, `hızlandır`, `speed`) ve kesme (`kes`, `kırp`, `at`, `cut`, `trim`). Eylem
  sözcükleri yalnızca tam sözcük olarak (Türkçe ekleriyle: "kesin", "altyazısı") tanınır; başka bir
  sözcüğün parçası olarak tanınmaz ("kesinlikle" kesme değildir). Zaman ifadeleri ("ilk N saniye",
  aralıklar, "N. saniye") işlemi seçmez, yalnızca işlemin zaman aralığını belirler. Örnek: "ilk 3
  saniyeye 'X' altyazısı ekle" → 0–3 saniye arasında 'X' altyazısı. Altyazı ve b-roll'da aralık ya da
  "ilk N saniye" verilirse işlem tam o aralığı kapsar; altyazıda tek bir "N. saniye" verilirse N ile
  N+4 saniye arasını kapsar (bugünkü gibi).
- [ ] CB-2 — Bir komutta birden fazla farklı eylem sözcüğü varsa (örn. "altyazı ekle ve 3 ile 7
  arasını kes") komut `failed` olur ve işlem üretilmez. Hiçbir eylem sözcüğü yoksa komut bugünkü gibi
  `failed` olur. Her `failed` yanıtı, hangi kuralın uygulandığını ayırt eden sabit bir sebep kodu ve
  Türkçe bir sebep metni taşır (dil desteği spec'i kodları İngilizceye eşleyebilsin diye).
- [ ] CB-3 — Aralık söyleyişleri: "A ile B arası", "A-B", "A'dan / A'den / A'tan / A'ten B'ye /
  B'ya / B'e / B'a (kadar)" ve "A. saniyeden B. saniyeye (kadar)" A–B saniye aralığı olarak
  anlaşılır ve seçilen işleme (kesme, altyazı, b-roll, hız) uygulanır. "ilk N saniye" 0–N saniye
  aralığıdır. Aralıklar ve "ilk N saniye" yalnızca tam saniye alır; ondalıklı bir aralık ("1,5 ile 3
  arası") yanlış okunmaz, komut `failed` olur.
- [ ] CB-4 — Geçersiz zaman aralığı (bitiş başlangıçtan küçük ya da ona eşit; "ilk 0 saniye" dahil)
  sunucu hatasına yol açmaz: komut `failed` olur, işlem üretilmez ve sebep aralığın geçersiz
  olduğunu söyler.
- [ ] CB-5 — Hız katsayısı 0,25 ile 4 arasında (iki uç dahil) kabul edilir. Ondalık ayırıcı nokta ya
  da virgül olabilir ("1,5" = 1.5); "x" ya da "kat" ile söylenebilir. Katsayı, aralığın sayıları
  değil, hıza bağlanan sayıdır ("20. saniyeden 25. saniyeye kadar hızı 2x yap" → 20–25 saniye
  aralığında 2x). Aralık dışı bir katsayı sınıra yuvarlanmaz: komut `failed` olur ve yanıt izin
  verilen aralığı söyleyen bir sebep taşır.
- [ ] CB-6 — Geri al / yinele kaydı tutarlıdır: geri alma kaydı yalnızca şu an geri alınabilecek
  işlemleri, uygulanma sırasıyla tutar; geri alınan işlem bu kayıttan çıkar ve yinelenebilir
  işlemlere geçer, yinelenen işlem geri döner. Herhangi bir uygula / geri al / yinele dizisinden
  sonra hiçbir işlem iki kez yer almaz; yeni bir işlem yinelenebilir işlemleri temizler.
- [ ] CB-7 — Uzunluğu 300 karaktere kadar olan her geçerli konu, her niş ve kanca türü için başarılı
  bir story döndürür. Story paylaşılan story sözleşmesine uyar: kanca metni en fazla 200, sahne
  metinleri en fazla 300 karakterdir. Konu bu sınırlara sığmıyorsa metin içinde "…" ile kısaltılır;
  kısaltılmış metin "…" dahil sınırı aşmaz. Sınıra sığan bir konu kısaltılmaz.

## Preserved behavior
- [ ] PB-1 — 0003 ve 0004'ün mevcut testlerinin tamamı (AI motoru `test_editor.py`, `test_story.py`;
  paylaşılan paket `editor.test.ts`, `story.test.ts`) değiştirilmeden geçer; hiçbir test silinmez,
  atlanmaz, assert'i zayıflatılmaz.
- [ ] PB-2 — Bugün doğru çalışan komutlar aynı sonucu verir: "İlk 3 saniyedeki sessizliği at" →
  0–3 saniye sessizlik kırpma; "2. saniyeye 'X' altyazısı ekle" → 2–6 saniye 'X' altyazısı; aralıksız
  b-roll → 3–7 saniye; "Hızı 1.5x yap" → 0–15 saniye 1.5x; sayısız hız komutu → 1.5x; eylem sözcüğü
  olmayan cümle → `failed`, güven skoru 0,5'in altında.
- [ ] PB-3 — 300 karakterden uzun konu bugünkü gibi 422 durum koduyla reddedilir (mesaj metni bugünkü
  gibi kalır; dili, dil desteği spec'inin işidir); prompt injection filtresi
  bugünkü gibi uygulanır; kısa bir konu için şablonlu story'ler bugünkü kanca ve sahneleri döndürür.

## Out of scope
- Web ve mobildeki kopya komut yorumlayıcısı ve web'in AI motoruna bağlanması → 0008 (B-003).
- Arayüz değişikliği; klavye kısayolları (Ctrl+Z / Ctrl+Y).
- İşlem aralığının video süresiyle karşılaştırılması (yorumlayıcı video süresini bilmiyor).
- Gerçek LLM ile story üretimi, Türkçe prompt injection filtresi → gerçek LLM ile birlikte.
- Yeni eylem türleri (filtre vb.) ve birden fazla işlemi tek komutta zincirleme.
- Dil desteği (Türkçe + İngilizce; uygulama kullanıcının dilinde) → ayrı bir spec, backend (0008) ile
  birlikte ya da hemen ardından. 0007 yalnızca sebep kodlarıyla buna hazırlık yapar — Galip Badem,
  2026-11-18.
- Split: proposed 0007 (komut yorumlayıcı, CB-1–CB-5) + ayrı bir spec (geri al/yinele ve uzun konu,
  CB-6–CB-7); kept as one — Galip Badem, aynı denetimden gelen küçük hata düzeltmeleri, hassas alan
  dışında; bölmek 0006 ve backlog'da 0008'e verilen referansları kaydırırdı.

## Definition of Done
- [ ] `scripts/check` green
- [ ] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [ ] Criterion ↔ evidence table complete for CB-* **and** PB-* (UI: before/after screenshots, agent-captured, judged at SHIP)
- [ ] Spec moved to `specs/done/` (immutable there)
