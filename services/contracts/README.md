# Servisler arası sözleşme örnekleri

`services/api` ile `services/ai-engine` arasındaki iç çağrının örnek gövdeleri. İki servisin testleri
aynı dosyayı okur: API testi kendi ürettiği gövdenin bu dosyayla birebir aynı olduğunu, ai-engine testi
bu gövdeyi kabul ettiğini doğrular (spec 0013 review L-4). Bir alan eklenir ya da adı değişirse iki
taraftan biri kırmızıya döner.

- `outreach-draft-request.json` — `POST /internal/v1/outreach/draft` (ADR 0004 madde 5'teki alanlar)
- `creator-analysis-request.json` — `POST /internal/v1/creator/analysis` (spec 0018, ADR 0009 madde 4:
  biyografi, açıklamaların ilk 500 karakteri `@` adları maskelenmiş, gönderi türü/tarihi, sayılar, kitle
  yüzdeleri; gönderi kimliği, bağlantısı, kullanıcı adı ve token yok)
