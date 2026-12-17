# ADR 0008 — Medya deposu

- Status: Accepted
- Date: 2026-12-11

## Context
Spec 0017, her şirketin görsel ve videolarını (video en fazla 500 MB, şirket başına 20 GB) saklar.
Bunlar yayınlanmamış içeriktir (`raw-media-confidentiality`). Veritabanı ve uygulama sunucusunun diski
bu boyutlar için uygun değil (yedek, ölçek, maliyet). Büyük dosyanın web (Next) ve API üzerinden
akması istek gövdesi sınırlarına ve bellek baskısına takılır.

## Decision
Dosyalar S3 uyumlu bir nesne deposunda tutulur: üretimde Cloudflare R2, geliştirmede yerel MinIO;
testlerde sahte depo. Yükleme tarayıcıdan depoya doğrudan, API'nin ürettiği kısa ömürlü (10 dakika)
imzalı PUT bağlantısıyla yapılır; API önce kaydı "yükleniyor" olarak açar ve beyan edilen boyutu şirket
alanından ayırır (şirket satırı kilidiyle), yükleme bitince dosyanın ilk baytlarını depodan okuyarak
türü içerikten doğrular, boyutu depodan teyit eder ve kaydı "hazır" yapar; uyuşmazsa nesneyi ve kaydı
siler. İndirme ve önizleme yalnızca kayıt hazırken üretilen 5 dakikalık imzalı GET bağlantısıyla olur.
Nesne anahtarı şirket kimliği + UUIDv7'dir; hiçbir anahtar yeniden kullanılmaz (üzerine yazma yok).
Depo erişim bilgisi yalnızca `services/api` ortamındadır. İmzalama için tam sürümle sabitlenmiş
`boto3` kullanılır.

## Consequences
- Kazanç: büyük dosya uygulama sunucusundan geçmez; şirketler arası erişim, anahtar ve imza
  kapsamıyla sınırlanır; R2'de çıkış ücreti yoktur.
- Bedel: depoda tarayıcı kökenine izin veren CORS kuralı gerekir (insan kurar); imzalı bağlantı süresi
  içinde paylaşılırsa açılır (5/10 dakika ile sınırlı).
- Bedel: yeni bağımlılık (`boto3`) ve yeni dış servis; geliştirmede MinIO konteyneri.
- Yarım kalan yüklemeler (kayıt "yükleniyor") istek sırasında 24 saatten eskiyse temizlenir; ayrı bir
  zamanlanmış iş yoktur.
- Not (spec 0017 review round 1 F-2, 2026-12-12): imzalı PUT 10 dakika geçerli olduğundan, "hazır"
  olduktan ya da kayıt silindikten sonra da kullanılabilir. Bu yüzden imzalı yükleme yalnızca
  `uploads/<şirket>/<UUIDv7>` anahtarına yazar; doğrulanan dosya depo içinde `<şirket>/<kayıt UUIDv7>`
  anahtarına kopyalanır (yazma için hiç imzalanmamış) ve yükleme anahtarı silinir. Sonradan yapılan
  PUT kütüphanedeki dosyayı değiştiremez; `uploads/` altında kalan nesneleri bucket yaşam döngüsü
  kuralı 1 gün sonra siler (insan kurar, `.env.example`). Bedel: tamamlamada depo içi kopya (500 MB'a
  kadar, 120 sn zaman aşımı) ve bir günlük kayıtsız nesne alanı.

## Alternatives considered
- **API üzerinden akıtma:** tür ve boyut sınırı akış sırasında kesin uygulanır ama Next proxy ve
  FastAPI üzerinden 500 MB taşımak sınır ve bellek sorunu çıkarır.
- **Sunucu diski:** yedek ve ölçek yok, çok sunuculu dağıtımda çalışmaz.
- **`httpx` ile kendi SigV4 imzası:** bağımlılık eklemez ama imza kodu hataya açık güvenlik kodudur.

## Revisit triggers
- SaaS açılışı: şirket başına alan ve ücretlendirme, virüs taraması.
- Video işleme (kare, sıkıştırma) gelirse: depo olayları ya da kuyruk.
- R2 dışında bir sağlayıcıya geçiş.
