# Spec 0005 — Yapı sağlığı: yeşil doğrulama, web paketleme, mobilin park edilmesi (mini)

- Status: In progress
- Mode: lite
- Plan: `specs/plans/0005-plan.md`
- Self-critique: done
- Source: Denetim 2026-11-17 (Claude Code oturumu; netleştirme kararları S1–S3, Galip Badem, 2026-11-17)
- Design: — (arayüz değişikliği yok)
- Supersedes: 0001/AC-4 (mobil tip denetimi `scripts/check` içinde yer almaz; mobil ertelendi)

## Intent
0001–0004 boyunca "yeşil" kabul edilen doğrulama gerçekte kırmızı (güvenlik taraması), web uygulaması
üretim için paketlenemiyor ve mobilin tip denetimi sahte bir tip tanımıyla geçiyor. Ürün sahibi,
sonraki tüm işlerin (0006 hata sertleştirme, 0007 gerçek backend) güvenilir bir zemine basması için
tek doğrulama sözleşmesinin dürüst biçimde yeşil olmasını ve web'in paketlenebilmesini istiyor.
Mobil, ürün kararıyla ertelenir: kodu depoda kalır, ama ortak kuruluma ve doğrulamaya dahil değildir.
Davranış hataları (0006), backend bağlantısı ve Expo yükseltmesi bu işin kapsamı dışındadır.

## Changed behavior
- [ ] CB-1 — `./scripts/check` (tam profil) bütün adımlarıyla yeşil tamamlanır; güvenlik taraması
  "high" eşiğinde çalışır ve 0 high / 0 critical bulgu raporlar. Eşik düşürülmez, istisna/izin
  listesi eklenmez, adım kaldırılmaz.
- [ ] CB-2 — Web uygulaması üretim için hatasız paketlenir; paketlenmiş uygulama başlatıldığında ana
  sayfa başarılı yanıt verir ve üç sekme başlığını (Brief Paneli, Story Stüdyosu, Video Editör)
  içerir. Bu doğrulama `./scripts/check` içinde yapılır; paketleme veya ana sayfa kırılırsa check
  kırmızı olur. Check, başlattığı süreci kapatır; ardından `./scripts/residue` "clean" raporlar.
- [ ] CB-3 — Mobil uygulama park edilmiştir: ortak bağımlılık kurulumuna ve `./scripts/check`
  adımlarına dahil değildir; sahte `react-native` tip tanım dosyası depoda yoktur; mobilin geri kalan
  kodu değiştirilmemiştir; `docs/architecture.md` mobilin ertelendiğini ve geri dönüş koşulunu
  (kendi spec'i) belirtir.
- [ ] CB-4 — `./scripts/check` hem yerel Windows geliştirme ortamında hem CI'da (Linux) aynı adımlarla
  yeşil tamamlanır; platforma özel yol kalmaz. Bu kriter backlog kaydı B-001'i kapatır (kayıt, işi
  kapatan commit'te silinir).

## Constraints
- Yaması bulunmayan bir high/critical güvenlik bulgusu kalırsa build durur ve R-13 işletilir; karar
  ürün sahibinindir. Builder kendi başına istisna, eşik düşürme veya adım kaldırma yapamaz.
- PB-2'nin "önce" ekran görüntüleri, herhangi bir dosya değiştirilmeden önce alınır.

## Preserved behavior
- [ ] PB-1 — Mevcut testlerin tamamı (paylaşılan paket 14, AI motoru 10) değiştirilmeden geçer;
  hiçbir test silinmez, atlanmaz, assert'i zayıflatılmaz.
- [ ] PB-2 — Web ana sayfası bugünkü üç sekmeyi (Brief Paneli, Story Stüdyosu, Video Editör) ve
  bunların bugünkü davranışını aynen sunar; önce/sonra ekran görüntüleriyle kanıtlanır.
- [ ] PB-3 — AI motorunun sağlık, story üretimi ve sesli komut uçları mevcut test girdileri için
  bugünkü yanıtları verir (davranış düzeltmeleri 0006'nın işidir).

## Out of scope
- Denetimde bulunan davranış hataları (story 500, kanca uzunluğu, komut önceliği, aralık kalıbı,
  hız sınırları, geri al/yinele, brief geçiş yetkileri) → spec 0006.
- Web'in backend'e bağlanması, kalıcı veri, kimlik doğrulama → spec 0007.
- Expo / React Native yükseltmesi ve mobil özellikler → ileride mobil spec'i.
- Türkçe prompt injection filtresi → gerçek LLM ile birlikte (0008).
- Arayüz görsel değişikliği, yeniden yapılandırma (tek dosyalık `page.tsx`'in bölünmesi dahil).
- Kabul edilen risk: park süresince mobilin derlenebilirliği garanti edilmez; geri dönüşte mobil
  spec'i ele alır.

## Definition of Done
- [ ] `scripts/check` green
- [ ] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [ ] Criterion ↔ evidence table complete for CB-* **and** PB-* (UI: before/after screenshots, agent-captured, judged at SHIP)
- [ ] Spec moved to `specs/done/` (immutable there)
