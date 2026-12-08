# ADR 0003 — Geliştirme düzeni: build Antigravity'de, Claude plan, review ve VERIFY'da

- Status: Accepted
- Date: 2026-12-08

## Context
Ürün sahibinin (Galip Badem) hedefi: **aynı geliştirme hızında Claude token'ını en aza indirmek.**
Bu hedefe giden yollar 2026-12-08 oturumunda tartışıldı:

- OpenRouter benzeri kendi model ağ geçidimizi kurmak ve OpenBot gibi çok ajanlı bir masaüstü
  aracı kullanmak değerlendirildi; ürün sahibi ikisini de istemedi ("normal devam edelim").
- 0005–0008'de builder **Antigravity (agy, Gemini)** idi; plan, review ve VERIFY Claude Code'daydı.
  2026-11-23'te "bir süre Claude da build etsin" denildi; 0009 ve 0010'u Claude yazdı.
- Scorecard'lar (spec büyüklüğü ve zorluğu farklı, kesin sonuç değil, işaret):

  | Spec | Builder | Fix turu | Gerçek review bulgusu | Gerileme |
  |---|---|---|---|---|
  | 0008 Hesaplar ve oturum (hassas) | Antigravity | 5 | 38 | 2 |
  | 0009 Kalıcı briefler | Claude | 3 | 16 | 1 |
  | 0010 Şirketler ve yetkiler (hassas) | Claude | 3 | 23 | 0 |

- Claude token'ının en büyük kalemi build'dir: dosya okuma, kod yazma, test koşturma, hata ayıklama.
  İkinci büyük kalem review ve VERIFY'dır: 0010'un VERIFY'ı tek başına ~290 bin token harcadı
  (49 bilerek bozma, gerçek tarayıcıda 33 durum). Üçüncüsü uzun oturumlardır: her mesaj bütün
  sohbet geçmişini yeniden okutur.
- Hassas alanın güvencesi kodu kimin yazdığında değil, bağımsız review ve VERIFY'dadır
  (AGENTS.md kural 3 ve 4; `docs/domain.md` → Sensitive areas).
- Repoda Claude Code adapter'ı kaynak olarak duruyor (`adapters/claude-code/`) ama kök dizine
  kurulu değil; review ve VERIFY şimdiye kadar genel amaçlı alt ajana talimatla yaptırıldı,
  model ana oturumla aynıydı (Opus).

## Decision
**Bütün build ve fix turlarını, hassas alanlar dahil, Antigravity yapar. Claude yalnızca
ANALYZE, PLAN, triyaj önerisi, REVIEW ve VERIFY yapar; review ve VERIFY ucuz modelde koşan
salt-okur alt ajanlarda, her segment yeni oturumda çalışır.**

| Segment / iş | Kim | Model |
|---|---|---|
| ANALYZE, PLAN, triyaj önerisi, ADR | Claude Code ana oturum | Opus |
| BUILD, fix turları | Antigravity (agy) | Gemini |
| REVIEW | `reviewer` alt ajanı (`.claude/agents/reviewer.md`, salt-okur) | Sonnet |
| VERIFY | `qa` alt ajanı (`.claude/agents/qa.md`, salt-okur) | Sonnet |
| Kod arama ve okuma | `explorer` alt ajanı (`.claude/agents/explorer.md`, salt-okur) | Haiku |
| Plan onayı, triyaj kararı, SHIP | İnsan | — |

Kurallar:
1. **agy'ye görev olarak yalnızca onaylı plan dosyası verilir.** agy `AGENTS.md`'yi okur; planın
   dosya listesi dışına çıkmaz, commit'lerine `[plan NNNN/n]` ve `[plan NNNN/fix-k]` etiketini koyar,
   testleri zayıflatmaz. Plan başlığında `Builder: Antigravity` yazar.
2. **Her plan bir "Known traps" bölümü taşır** — o alanda builder'ın düşebileceği bilinen tuzaklar
   (0008 dersi). Plan yazarı (Claude) doldurur.
3. **Review her turda yalnızca o turun diff'i üzerinde** yapılır (mevcut kural); hassas alanda her
   fix turundan sonra review yapılır (mevcut kural).
4. **Her segment yeni bir oturumda başlar** (`/clear` ya da yeni pencere). Devir zaten dosyalardan
   (spec, plan, diff) gider; sohbet geçmişi taşınmaz.
5. **Lite'ta hassas olmayan işlerde tek geçişli review** (review + VERIFY aynı alt ajanda,
   `workflows/segments.md`) tercih edilir.
6. **Ölçüm:** ana oturum her review ve VERIFY turunun alt ajan token sayısını (görev bildirimindeki
   `subagent_tokens`) plandaki triyaj kaydına yazar; SHIP'te scorecard'a builder ve toplam Claude
   alt ajan token'ı eklenir.
7. **İstisna:** agy kullanılamazsa (kota, erişim, kurulum) build'i Claude yapar; plan başlığına
   gerekçesiyle yazılır.

## Consequences
- Kazanç: Claude token'ının en büyük kalemi (build) Gemini kotasına geçer. Review ve VERIFY
  Opus yerine Sonnet'te, kod araması Haiku'da koşar. Kısa oturumlar sohbet geçmişi maliyetini keser.
- Kazanç: kural 3 güçlenir — kodu bir model ailesi yazar, başka bir model ailesi inceler.
  `reviewer` ve `qa` ajanlarında Edit/Write aracı yoktur; salt-okurluk araç düzeyinde sağlanır.
- Bedel: agy'nin fazladan her fix turu Claude'a bir review daha yaptırır. 0008'de 5 tur oldu;
  hassas alanda tur başına review zorunlu olduğundan tasarrufun bir kısmı geri gidebilir.
- Bedel: Sonnet'in review'u Opus'unkinden daha az bulgu yakalayabilir. Bunu VERIFY'daki bilerek
  bozma ve SHIP'teki insan kapısı dengeler; kaçan bulgu revisit tetikleyicisidir.
- Bedel: ürün sahibi iki araç arasında devir yapar (plan onayından sonra agy'yi başlatmak, build
  bitince Claude'da `/review`). Devir dosyadan olduğu için ek bağlam aktarımı gerekmez.
- `.claude/agents/` proje dosyası olarak commit edilir; `adapters/claude-code/` şablon kaynağına
  dokunulmaz (ANEW-0010). `.claude/worktrees/` yerel kalır.

## Alternatives considered
- **Claude her şeyi yapmaya devam eder (0009–0010 düzeni):** tek araç, tek devir, iyi kalite
  (0010: 0 gerileme). Kaybetti: hedef doğrudan Claude token'ını azaltmak; en büyük kalem build.
- **Hassas olmayan işlerde agy, hassas işlerde Claude build eder:** hassas alanda daha az fix
  turu riski. Kaybetti: yol haritasının büyük kısmı hassas (0012 Gmail, 0015 Instagram yayını,
  dış hesaplar, iletişim verisi), tasarrufun çoğu kaybolur; hassas alanın güvencesi zaten review
  ve VERIFY'da.
- **OpenRouter benzeri kendi model ağ geçidi ve harness:** model seçiminde tam esneklik. Kaybetti:
  token başı ödeme abonelikten pahalı, harness yazmak ayrı bir proje; ürün sahibi istemedi.
- **OpenBot ile çok ajanlı masaüstü düzeni:** tek pencereden yönetim, limit dolunca yedek model.
  Kaybetti: ticari lisans gerekir, yeni ve olgunlaşmamış bir ürün, hazır "yönetici ajan" yok;
  ürün sahibi istemedi.
- **Review ve VERIFY de Haiku'da:** daha da ucuz. Kaybetti: hassas alan review'u için fazla zayıf;
  kaçan bir yetki hatası tasarruftan pahalıdır.

## Revisit triggers
- agy ile build edilen bir spec'te fix turu 4'ü geçerse ya da hassas alanda bir gerileme
  SHIP'e/canlıya kaçarsa (o alan için builder Claude'a, review Opus'a döner).
- Sonnet review'unun kaçırdığı Critical/High bir bulgu VERIFY'da ya da SHIP'te yakalanırsa.
- Ölçülen Claude alt ajan token'ı 0011–0012 boyunca 0010'dan anlamlı düşmezse.
- Antigravity'nin fiyatı, kotası ya da kullanım koşulları değişirse.
