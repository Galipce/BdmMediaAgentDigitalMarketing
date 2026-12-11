# Servisler arası sözleşme örnekleri

`services/api` ile `services/ai-engine` arasındaki iç çağrının örnek gövdeleri. İki servisin testleri
aynı dosyayı okur: API testi kendi ürettiği gövdenin bu dosyayla birebir aynı olduğunu, ai-engine testi
bu gövdeyi kabul ettiğini doğrular (spec 0013 review L-4). Bir alan eklenir ya da adı değişirse iki
taraftan biri kırmızıya döner.

- `outreach-draft-request.json` — `POST /internal/v1/outreach/draft` (ADR 0004 madde 5'teki alanlar)
- `outreach-reply-draft-request.json` — aynı uç, spec 0017 cevap taslağı (`reply`: temizlenmiş ve maskelenmiş gelen metin, gönderdiğimiz konu ve metin; ADR 0007)
