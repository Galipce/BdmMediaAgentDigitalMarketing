# ADR 0012 — Marka keşfi: model sağlayıcısının web araması

- Status: Accepted
- Date: 2026-12-17

## Context
Spec 0020, creator analizinin önerdiği her iş birliği kategorisi için gerçek ve güncel markaları önerir.
Modelin kendi bilgisi eskir ve marka ya da Instagram adı uydurabilir; ürün sahibi kaynağı AI + web araması
olarak seçti (2026-12-17). Bu, panelin dış dünyaya yeni bir veri akışıdır: kategori ve creator analizinin
türetilmiş metinleri model sağlayıcısına (Anthropic) ve onun sunucu tarafındaki web arama aracına gider;
web'den gelen içerik modelin bağlamına girer (LLM01 riski). ADR 0004 dış veri aktarımını ve model
katmanını insan kararına bağlar; ADR 0009/0011 analiz verisinin neye gidebileceğini sınırlar.

## Decision
1. Marka keşfi yalnızca `services/ai-engine` üzerinden, Claude Opus 5.5 ile ve Anthropic'in sunucu
   tarafındaki web arama aracıyla yapılır; panel başka bir arama servisine ya da siteye kendisi gitmez.
   Bir istekte en fazla 5 web sorgusu.
2. Modele giden: kategori adı, creator analizindeki niş, konular ve kitle özeti metinleri ve hedef pazar
   (Türkiye). Gönderi açıklamaları, istatistikler, erişim bilgisi, şirketin markaları, marka notları,
   iletişim kişileri ve üye e-postaları gitmez (spec 0020 R-5). Aktarım kararı insanındır (Galip Badem,
   2026-12-17, spec 0020 ön kararı); hukuki görüş alınmadı.
3. Web içeriği güvenilmez veridir: sistem istemi onu veri olarak tanımlar, çıktı yapısal ve sınırlıdır
   (ad, Instagram adı, web sitesi, neden, kaynaklar). Bir markanın kaynakları yalnızca o istekte web
   aramasının gerçekten döndürdüğü adreslerden olabilir; olmayan kaynak ya da https olmayan bağlantı
   taşıyan marka atılır. Model cevabı ve web içeriği loglanmaz; yalnızca token ve sorgu sayıları.
4. Saklanan: kategori başına son sonuç (spec 0020 R-7). Marka keşfi markayı kendisi oluşturmaz; marka
   insan onayıyla, 0012'nin kurallarıyla eklenir.

## Consequences
- Öneriler güncel ve kaynaklıdır; ekip kaynağa bakarak doğrulayabilir. Uydurma riski azalır ama sıfır
  değildir (kaynak gerçek, yorum yanlış olabilir); son karar "Marka olarak ekle"deki insan kontrolüdür.
- Maliyet artar: token'a ek olarak web sorgusu ücreti; şirket başına 10 arama/gün ve istek başına 5 sorgu
  ile tavanlanır. VERIFY'da gerçek kullanım ölçülür.
- Yanıt süresi uzar (arama + yazım); 90 sn sınırı, aşınca hak düşmez.
- Alkol, tütün, kumar/bahis, kripto yatırım ve reçeteli ilaç dışlaması istemle sağlanır; panel bunu
  ayrıca doğrulayamaz (VERIFY gözlemi).
- Kaynak kuralı yalnızca kaynak adreslerini bağlar; markanın web sitesi adresi modelin yazdığıdır. Bir
  web sayfası sahte bir "resmi site" yazdırabilir (LLM01 kalıntı riski). Bunu iki katman daraltır:
  yalnızca https, ana makine adında nokta, kullanıcı bölümü (`https://a.example@b.example`) ve IP adresi
  yok; bağlantı yalnızca yeni sekmede açılır, panel adrese istek atmaz (SSRF yok). Sitenin kaynaklardan
  biriyle aynı alan adında olması şart koşulmadı: gerçek markaları da elerdi. Son kontrol "Marka olarak
  ekle"deki insandır (review 0020 F-4).
- Günlük sınır AI çağrısından önce denetlenir, başarıdan sonra sayılır. Son hak için farklı
  kategorilerde aynı anda başlayan aramaların hepsi modeli çağırır; yalnızca biri kaydedilir, diğerleri
  `DISCOVERY_LIMIT` alır. Fazladan maliyet aynı anda aranabilen kategori sayısıyla sınırlıdır; kabul
  edildi (review 0020 F-9).
- Arama en fazla 5 sorguyla sınırlıdır; yarıda kalan (`pause_turn`) bir arama 5 sorguyu bitirmişse
  devam ettirilmez ve "arama yapılamadı" ile biter (hak düşmez). Sınırı aşmamak bilerek seçildi;
  VERIFY'da sıklığı izlenir (re-review 0020 R2-3).

## Alternatives considered
- **Yalnızca modelin bilgisi:** ucuz ve hızlı; marka ve Instagram adları eski ya da uydurma olabilir —
  ürün sahibi reddetti.
- **Kendi arama servisimiz (ör. bir arama API'si) + modelle özet:** yeni bir sağlayıcı, anahtar ve
  sözleşme; aynı işi model sağlayıcısının aracı yapıyor.
- **Meta Business Discovery ile hesap doğrulama:** en güvenilir Instagram verisi; birleşik girişte
  kullanılabilirliği belirsiz, ek izin ister — sonraki bir iş (spec 0020 kapsam dışı).

## Revisit triggers
- Web aramasının maliyeti ya da süresi VERIFY'da sınırları aşarsa.
- Model sağlayıcısının web araması koşulları ya da veri saklama koşulu değişirse.
- Instagram hesabını doğrulama (Business Discovery) istendiğinde.
- Dışlanan kategorilerden öneri gerçek kullanımda görülürse.
