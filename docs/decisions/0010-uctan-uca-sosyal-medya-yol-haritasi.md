# ADR 0010 — Uçtan uca sosyal medya yönetimi: yol haritası

- Status: Accepted
- Date: 2026-12-15

## Context
ADR 0002 ürünü "organizasyon → şirketler → üyeler" modeline çevirdi ve bir sıra koydu. Marka iletişimi
(0012–0017) bu sırayla bitti. Ürün sahibinin hedefi (2026-12-15) büyüdü: önce creator'ın Instagram'ını
analiz edip markalarla nasıl iş birliği yapılacağını hazırlamak; sonra bir işletmenin Instagram,
Facebook ve Google İşletme hesaplarını AI ile uçtan uca yönetmek (içerik, fotoğraf, video, fotoğraftan
video, story planı, gerektiğinde reklam önerisi) ve takipçi büyütmek.

## Decision
ADR 0002'deki sıranın yerini şu sıra alır (her madde kendi spec'iyle; numaralar kayabilir):
1. 0018 — Creator x Marka I: Instagram bağlantısı ve creator analizi (ADR 0009).
2. 0019 — Creator x Marka II: marka alanları, markaya özel iş birliği önerisi, öneriye dayalı taslaklar.
3. Facebook sayfası ve işletme hesaplarının (Badem Kahvaltı) Meta bağlantısı.
4. AI içerik stüdyosu: aylık plan, story planı, açıklama/hashtag, marka sesi (0017 medya kütüphanesiyle).
5. Görsel üretimi ve fotoğraf iyileştirme (yeni model sağlayıcısı, maliyet kararı).
6. Fotoğraftan video / kısa reels üretimi (bütçe sınırı ve karar şart).
7. Onay kuyruğu + Instagram/Facebook planlı yayın.
8. Google İşletme Profili: gönderi, yorumlara onaylı cevap.
9. Ölçüm ve büyüme döngüsü + reklam önerileri.
10. Sonra: video şablonları/editör, dil desteği, ödeme takibi, SaaS açılışı.

Üç çizgi bu yol haritasının parçasıdır:
- Dışarı giden her şey yetkili bir üyenin onayından geçer (BR-5). Onaysız yayın ancak ayrı bir ADR ile.
- Reklam önce yalnızca öneridir; panel para harcamaz. Reklam yönetimi (Meta Marketing API) ayrı bir
  hassas alan ve ADR ister.
- Büyüme ölçüm döngüsüyle aranır; takip/takipten çıkma otomasyonu, takipçi satın alma ya da Meta
  kurallarına aykırı her yöntem yasaktır. Takipçi sayısı için garanti verilmez.

## Consequences
- Meta kurulumu (geliştirici uygulaması) 0018'de bir kez yapılır; Facebook ve işletme hesapları aynı
  uygulamayı genişletir.
- AI içerik stüdyosu ADR 0002'deki yerinden geriye kayar; Creator x Marka önce gelir.
- Görsel ve video üretimi yeni maliyet kalemi açar; her biri bütçe sınırıyla kendi kararını ister.
- Ölçüm döngüsü yayından hemen sonra gelir; yayın olmadan ölçülecek bir şey olmaz.

## Alternatives considered
- **ADR 0002 sırasını korumak (önce içerik stüdyosu):** ürün sahibinin şu anki önceliği creator × marka
  iş birliği; içerik stüdyosu iki iş sonra yine gelir.
- **Önce yayın, sonra analiz:** yayın onay kuyruğu ve Meta incelemesi gibi ağır işleri öne alır;
  analiz aynı bağlantıyla daha az riskle değer üretir.
- **Tam otomatik yayın ve reklam:** BR-5 ve para riski; hatalı bir gönderi ya da harcama işletmenin
  itibarına ve bütçesine doğrudan dokunur.

## Revisit triggers
- Badem Kahvaltı'nın yayın ihtiyacı creator işini beklemeyecek kadar acil olursa.
- Bir model ya da Meta kuralı değişikliği bir maddeyi imkânsız ya da çok pahalı yaparsa.
- SaaS açılışı öne çekilirse.
