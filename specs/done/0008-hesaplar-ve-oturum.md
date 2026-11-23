# Spec 0008 — Hesaplar ve oturum

- Status: Shipped
- Mode: lite
- Plan: `specs/plans/0008-plan.md`
- Self-critique: done
- Source: ANALYZE 2026-11-18 — netleştirme kararları 0008 S1–S7, bölme (0008–0011) ve self-critique G-1–G-8, Galip Badem, 2026-11-18; PLAN R-10 revizyonu (AC-15 ↔ AC-12 çelişkisi: web smoke AC-17'ye taşındı), Galip Badem, 2026-11-18, re-approved
- Design: https://claude.ai/artifact/YWZuotTwcHeTqjLuqoT5fD — sürüm 12 (version id `1794988315-baa0`), 2026-11-18, ui-ux-pro-max ile

## Intent
Bugün platformda hesap yok: panel herkese açık ve kimin marka, kimin creator olduğunu bilmiyor.
Ürün sahibi, markaların ve creator'ların kendi hesaplarıyla kayıt olup giriş yaptığı, oturumun
güvenli biçimde sürdüğü ve kapandığı bir temel istiyor; sonraki işlerde (0009 kalıcı briefler, 0010
AI motoru bağlantısı, 0011 dil) her veri bu hesaplara bağlanacak. Başarı: bir kullanıcı e-posta ve
parolayla kayıt olur, rolünü seçer, giriş yapar, oturumu 7 güne kadar kesintisiz sürer, çıkış yapınca
gerçekten dışarıda kalır; parolalar ve oturum anahtarları hiçbir yoldan sızmaz. Bilerek
yapılmayanlar: OAuth / sosyal giriş, e-posta doğrulama, parola sıfırlama, ekip veya çok üyeli marka
hesabı, mobil, panel içeriğinin kalıcı hale gelmesi (0009).

## Requirements
- R-1 — Ziyaretçi e-posta adresi, parola ve rolüyle (`brand` ya da `creator`) kayıt olur. Kayıt
  başarılıysa oturum açılmış olarak panele girer.
- R-2 — Kullanıcı e-posta ve parolayla giriş yapar. E-posta büyük/küçük harf ve baştaki/sondaki
  boşluk fark etmeksizin aynı hesabı belirtir.
- R-3 — Başarısız girişte kullanıcıya hesabın var olup olmadığını ele veren hiçbir fark gösterilmez
  (mesaj ve yanıt aynı).
- R-4 — Aynı e-posta adresine kısa sürede çok sayıda hatalı giriş yapılırsa o adres geçici olarak
  kilitlenir; kilit, hesabı olmayan adresler için de aynı şekilde davranır.
- R-5 — Oturum, kullanıcı panelde çalışırken kendiliğinden yenilenir; en fazla 7 gün sürer. Yenileme
  bilgisi bir kez kullanılır; aynı yenileme bilgisi ikinci kez gelirse o kullanıcının tüm oturumları
  kapatılır.
- R-6 — Kullanıcı çıkış yapabilir; çıkıştan sonra o oturumla hiçbir işlem yapılamaz.
- R-7 — Her hesabın tek bir rolü vardır ve kullanıcı rolünü değiştiremez. `admin` rolü kayıtla
  alınamaz; yalnızca sunucu tarafında sistem yöneticisinin çalıştırdığı bir işlemle verilir.
  Kullanıcının kim olduğu ve rolü her zaman sunucunun kaydından gelir, istemcinin söylediğinden değil.
- R-8 — Panel, giriş yapmamış kullanıcıya hiçbir içerik göstermez; kullanıcıyı giriş ekranına
  yönlendirir. Panelde oturum açan kullanıcının e-postası, rolü ve "Çıkış yap" görünür.
- R-9 — Bir hesap tek bir markayı ya da tek bir creator'ı temsil eder; hesaba başka üye eklenmez.
- R-10 — Aynı ağ adresinden kısa sürede çok sayıda kayıt denemesi yapılırsa yeni denemeler geçici
  olarak reddedilir.
- R-11 — Bir kullanıcı aynı anda birden fazla tarayıcıda oturum açık tutabilir; birinde çıkış yapmak
  yalnızca o oturumu kapatır.

## User experience
- **Flow:**
  1. Girişsiz ziyaretçi paneli açar → giriş ekranı.
  2. Giriş ekranından "Hesap oluştur" → kayıt ekranı (e-posta, parola, rol seçimi: Marka / Creator).
  3. Kayıt ya da giriş başarılı → panel (bugünkü sekmeler: Briefler, Story, Editör), üstte e-posta,
     rol ve "Çıkış yap".
  4. "Çıkış yap" → giriş ekranı.
  5. Oturum süresi tamamen dolarsa (yenilenemez) sonraki işlemde giriş ekranı, "Oturumunuz sona erdi"
     bilgisiyle.
- **States (giriş ve kayıt ekranları):** boş form · gönderiliyor (düğme devre dışı, yükleniyor
  göstergesi) · alan hatası (hangi alanın neden geçersiz olduğu, alanın yanında) · giriş hatası
  (genel mesaj) · kilitli (ne zaman tekrar denenebileceği) · kayıt hız sınırı (ne zaman tekrar
  denenebileceği) · sunucuya ulaşılamıyor (girilen bilgiler korunur, "Tekrar dene") · başarılı
  (panele geçiş). **Panel:** oturum açık (e-posta, rol, Çıkış yap) · oturum sona erdi (giriş
  ekranına dönüş ve bilgi).
- **Design reference:** https://claude.ai/artifact/YWZuotTwcHeTqjLuqoT5fD — sürüm 12 (version id `1794988315-baa0`), 2026-11-18, ui-ux-pro-max ile. Durum başına bir çalışma alanı: giriş (boş/odak,
  gönderiliyor, hatalı bilgiler, kilitli, sunucuya ulaşılamıyor, oturum sona erdi), kayıt (boş, alan
  hataları, hız sınırı), panel (oturum açık), telefon genişliği. Bu sürümden sonraki tasarım değişikliği
  bir spec değişikliğidir (R-08).
- **Accessibility:** tüm akış yalnızca klavyeyle tamamlanır (sekme sırası alan sırasıyla aynı, Enter
  formu gönderir); her alanın görünür etiketi var; hata mesajları alanla ilişkilendirilir ve ekran
  okuyucuya duyurulur; parola alanında "göster/gizle" düğmesi etiketlidir; metin kontrastı WCAG AA.

## Constraints & out of scope
- `Sensitive area: user-authentication` (`docs/domain.md`) — one-pass review uygulanmaz; VERIFY her
  kriter için kodu bilerek bozar.
- Güvenlik kuralları `docs/security.md`'den, aynen: parolalar Argon2id ile saklanır; erişim süresi 15
  dakika, yenileme süresi 7 gün ve her kullanımda yenilenir (rotasyon); web'de oturum bilgileri
  `HttpOnly`, `Secure`, `SameSite=Strict` çerezlerde tutulur ve tarayıcı betiklerinin okuyabileceği
  hiçbir yerde (yanıt gövdesi, `localStorage`, `sessionStorage`) bulunmaz.
- Parola kuralı: 10–128 karakter; bileşim zorunluluğu (büyük harf, rakam, sembol) yok.
- Kilit kuralı: aynı e-posta adresine 15 dakika içinde 5 hatalı giriş → adres 15 dakika kilitli.
- Kayıt hız sınırı: aynı ağ adresinden 1 saat içinde en fazla 10 kayıt denemesi.
- Süreye bağlı kurallar (kilit, erişim ve yenileme süreleri, kayıt hız sınırı) zaman kaydırılarak
  doğrulanır; testler gerçek süre beklemez.
- Bilinen riskler (kabul edildi — Galip Badem, 2026-11-18; B-011):
  - Kayıt ekranı bir e-postanın kayıtlı olduğunu söyler (AC-3); e-posta doğrulama olmadan bu
    kapatılamaz. Toplu taramayı kayıt hız sınırı yavaşlatır.
  - E-postayı bilen biri hatalı girişlerle o adresi 15 dakika kilitleyebilir; kilit açık oturumları
    kapatmaz.
- Web paketi ve web çalışma zamanı hiçbir sunucu sırrını (oturum imzalama anahtarı, veritabanı
  parolası) içermez; web veritabanına doğrudan bağlanmaz (`docs/architecture.md`).
- Kullanıcı kayıtları Postgres'te tutulur (0008-öncesi karar, `project-direction`); hesap servisinin
  dili ve çatısı PLAN'da bir ADR ile seçilir.
- Out of scope:
  - OAuth / sosyal giriş, e-posta doğrulama, parola sıfırlama, parola değiştirme, hesap silme →
    sonraki spec(ler).
  - Ekip / çok üyeli marka hesabı, davet.
  - Mobil uygulamada giriş (mobil ertelendi).
  - Panel içeriğinin (briefler, story, editör) hesaplara bağlanması ve kalıcı olması → 0009 (briefler),
    0010 (story ve editör AI motoruna bağlanır, B-003).
  - AI motoru uç noktalarının oturumla korunması → 0010.
  - Dil desteği (TR/EN); 0008'deki mesajlar Türkçe ve her hata sabit bir sebep koduyla döner → 0011.
- Split: proposed 0008 (hesaplar ve oturum) · 0009 (briefler kalıcı ve izole, B-004) · 0010 (web AI
  motoruna bağlanır; B-003, B-007, B-008, B-009, B-010) · 0011 (dil desteği TR/EN) — accepted, Galip
  Badem, 2026-11-18. 0008 ayrıca kayıt+giriş / oturum yaşam döngüsü olarak bölünebilirdi; kept as
  one — Galip Badem, 2026-11-18, oturum kuralları olmadan giriş ne test edilebilir ne güvenlidir, iki
  yarı ayrı ship edilemez.

## Acceptance criteria
- [x] AC-1 — Geçerli e-posta, 10 karakterlik ve 128 karakterlik parola ve `brand` ya da `creator`
  rolüyle kayıt başarılı olur; kullanıcı oturum açılmış olarak panele girer ve panelde e-postası ile
  rolü görünür.
- [x] AC-2 — Geçersiz e-posta, 9 karakterlik ya da 129 karakterlik parola, eksik rol ya da `brand` /
  `creator` dışında bir rol (`admin` dahil) ile kayıt reddedilir: hesap oluşmaz, oturum açılmaz,
  yanıt hangi alanın neden geçersiz olduğunu sabit bir sebep koduyla ve Türkçe metinle söyler.
- [x] AC-3 — Kayıtlı bir e-posta, büyük/küçük harf ya da baştaki/sondaki boşluk farkıyla bile ikinci
  kez kayıt olamaz; ikinci bir hesap oluşmaz.
- [x] AC-4 — Doğru e-posta ve parolayla giriş başarılı olur (e-postanın büyük/küçük harf ve boşluk
  farkıyla yazılması dahil); yanlış parola ve kayıtlı olmayan e-posta, aynı durum kodu, aynı sebep
  kodu ve aynı mesajla reddedilir.
- [x] AC-5 — Aynı e-posta adresine 15 dakika içinde 5. hatalı giriş adresi kilitler; kilit süresince
  doğru parola da reddedilir ve yanıt kilidi ve kalan süreyi söyler; 15 dakika sonra doğru parola
  kabul edilir; 4 hatalı girişten sonra başarılı bir giriş sayacı sıfırlar. Kayıtlı olmayan bir adres
  aynı kilit davranışını gösterir. Kilit, o hesabın zaten açık olan oturumlarını kapatmaz.
- [x] AC-6 — Erişim süresi (15 dakika) dolduğunda, yenileme süresi geçerliyse kullanıcı işlemine
  kesintisiz devam eder: süresi dolmuş erişimle yapılan istek, yenilemeden sonra bir kez kendiliğinden
  tekrarlanır ve kullanıcı hata görmez; kullanıcı yeni bir yenileme bilgisi alır, önceki yenileme
  bilgisi artık geçersizdir.
  Yenileme süresi (7 gün) dolmuşsa istek reddedilir ve panel giriş ekranına "Oturumunuz sona erdi"
  bilgisiyle döner.
- [x] AC-7 — Kullanılmış bir yenileme bilgisi ikinci kez gelirse istek reddedilir ve o kullanıcının
  diğer tarayıcılardaki oturumları dahil tüm oturumları kapanır.
- [x] AC-8 — Çıkıştan sonra çıkış öncesindeki oturum bilgileriyle (erişim ya da yenileme) yapılan her
  istek reddedilir; panel giriş ekranını gösterir. Aynı kullanıcının başka bir tarayıcıdaki oturumu
  açık kalır ve çalışmaya devam eder.
- [x] AC-9 — Oturum bilgileri yalnızca `HttpOnly`, `Secure`, `SameSite=Strict` çerezlerde taşınır;
  kayıt, giriş ve yenileme yanıtlarının gövdesinde ve tarayıcı depolamasında hiçbir oturum bilgisi
  bulunmaz.
- [x] AC-10 — Parolalar Argon2id ile saklanır; hiçbir kullanıcı kaydında, yanıtta ya da sunucu
  günlüğünde düz metin parola bulunmaz (kayıt, başarılı giriş ve başarısız giriş sonrasında
  denetlenir).
- [x] AC-11 — Kayıt ya da başka bir istekle `admin` rolü alınamaz ve rol değiştirilemez; istemcinin
  gönderdiği kimlik ya da rol bilgisi yok sayılır, kimlik ve rol yalnızca sunucu kaydından gelir.
  `admin` yalnızca sunucu tarafındaki yönetici işlemiyle verilebilir ve o hesap panelde `admin`
  olarak görünür.
- [x] AC-12 — Girişsiz bir ziyaretçi panelin hiçbir sekmesini ve verisini göremez, giriş ekranına
  yönlendirilir; oturum açıkken panel bugünkü sekmeleri (Briefler, Story, Editör) bugünkü gibi
  gösterir ve üstte e-posta, rol ve "Çıkış yap" görünür.
- [x] AC-13 — Giriş ve kayıt ekranları User experience'taki her durumu (boş, gönderiliyor, alan
  hatası, giriş hatası, kilitli, kayıt hız sınırı, sunucuya ulaşılamıyor, başarılı) tasarım
  bağlantısındaki gibi
  gösterir; gönderiliyor durumunda düğme ikinci gönderime izin vermez (ekran görüntüsü, SHIP'te).
- [x] AC-14 — Kayıt, giriş ve çıkış akışı yalnızca klavyeyle tamamlanır; her alanın etiketi var, hata
  mesajları alanla ilişkili ve ekran okuyucuya duyurulur, metin kontrastı WCAG AA (otomatik
  erişilebilirlik denetimi + ekran görüntüsü).
- [x] AC-15 — Web derleme çıktısında ve web çalışma zamanı ortamında oturum imzalama anahtarı ve
  veritabanı parolası bulunmaz; mevcut testlerin tamamı (`packages/shared`, `services/ai-engine`)
  değiştirilmeden geçer. Web smoke testi yalnızca AC-17'nin gerektirdiği kadar değişir.
- [x] AC-16 — Aynı ağ adresinden 1 saat içinde 10. kayıt denemesi işlenir, 11. deneme reddedilir:
  hesap oluşmaz ve yanıt sabit bir sebep koduyla ne zaman tekrar denenebileceğini söyler; 1 saat
  sonra kayıt yeniden mümkündür. Başka bir ağ adresi bu sınırdan etkilenmez.
- [x] AC-17 — Web smoke testi, girişsiz `/` isteğinin giriş ekranına (`/giris`) yönlendiğini ve giriş
  ekranının metinlerini ("Giriş yap", "E-posta", "Parola") içerdiğini doğrular; panel sekmelerinin
  (Briefler, Story, Editör) oturum açıkken render edildiği bir web bileşen testiyle kanıtlanır.

## Definition of Done
- [x] Every acceptance criterion mapped to proof (test or reproducible observation)
- [x] `scripts/check` green
- [x] Independent review done; real findings fixed, noise rejected with written rationale, deferred ones in `specs/backlog.md`
- [x] Docs / ADRs updated if behavior or architecture changed
- [x] Spec moved to `specs/done/` (it becomes immutable there)

## Scorecard (fill at ship — honest numbers make the process improvable)
| Metric | Value |
|---|---|
| Spec revisions | 1 (PLAN R-10: AC-15 ↔ AC-12 çelişkisi, web smoke AC-17'ye taşındı; yeniden onaylandı) |
| Fix rounds | 5 (fix-1…fix-5; review round 1–6, verify round 1) |
| Review findings: real / noise / deferred | 38 / 4 / 5 (B-012, B-013, B-014, B-015; I-2 verify = B-013) |
| Regressions introduced | 2 (review round 2 M-1 ve M-2, fix-1 kaynaklı; ship öncesi yakalandı) |
| Bugs escaped to production | 0 (henüz canlıda değil) |
