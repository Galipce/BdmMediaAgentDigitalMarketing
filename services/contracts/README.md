# Servisler arası sözleşme örnekleri

`services/api` ile `services/ai-engine` arasındaki iç çağrının örnek gövdeleri. İki servisin testleri
aynı dosyayı okur: API testi kendi ürettiği gövdenin bu dosyayla birebir aynı olduğunu, ai-engine testi
bu gövdeyi kabul ettiğini doğrular (spec 0013 review L-4). Bir alan eklenir ya da adı değişirse iki
taraftan biri kırmızıya döner.

- `outreach-draft-request.json` — `POST /internal/v1/outreach/draft` (ADR 0004 madde 5'teki alanlar)
- `creator-analysis-request.json` — `POST /internal/v1/creator/analysis` (spec 0018, ADR 0009 madde 4:
  biyografi, açıklamaların ilk 500 karakteri `@` adları maskelenmiş, gönderi türü/tarihi, sayılar, kitle
  yüzdeleri; gönderi kimliği, bağlantısı, kullanıcı adı ve token yok)
- `creator-proposal-request.json` — `POST /internal/v1/creator/proposal` (spec 0019 R-9: markanın adı,
  kategorisi, Instagram adı, web sitesi, ürün/hizmet, hedef kitle, marka tonu; şirketin adı ve açıklaması;
  analizin türetilmiş sonucu — sayılar, tür dağılımı, kitle yüzdeleri, analiz metinleri. Markanın notu,
  iletişim kişileri, e-posta, gönderi bağlantısı, Instagram hesap kimliği ve token yok)
- `outreach-draft-request-proposal.json` — öneriye dayalı taslak (spec 0019 R-11): 0013 gövdesi + önerinin
  uyum özeti ve üç fikri. "Öneriye dayandır" kapalıyken gövde `outreach-draft-request.json` ile aynıdır.
- `creator-discovery-request.json` — `POST /internal/v1/creator/discovery` (spec 0020 R-5, ADR 0012 madde 2:
  kategori adı, analizin niş, konular ve kitle özeti metinleri, pazar `TR`. Gönderi açıklamaları,
  istatistikler, Instagram adı ve hesap kimliği, token, şirketin markaları, marka notları, iletişim
  kişileri ve üye e-postaları yok)
- `outreach-reply-draft-request.json` — aynı uç, spec 0017 cevap taslağı (`reply`: temizlenmiş ve maskelenmiş gelen metin, gönderdiğimiz konu ve metin; ADR 0007)
- `content-caption-request.json` — `POST /internal/v1/content/caption` (spec 0023 R-4, ADR 0015 madde 6: şirket adı,
  marka sesi — ton, kaçınılacaklar, en fazla 3 örnek —, içerik türü, kısa not ve panelin küçülttüğü en fazla 4 JPEG
  (base64). Token, üye e-postası, medya bağlantısı, medya kimliği ve başka şirketin verisi yok)
