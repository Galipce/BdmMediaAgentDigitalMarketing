# ADR 0009 — Instagram bağlantısı ve creator analizine giden veri

- Status: Accepted — madde 1–3 ADR 0011 ile değişti (2026-12-16)
- Date: 2026-12-15

## Context
Spec 0018, creator türündeki şirketin kendi profesyonel Instagram hesabını panele bağlar ve AI ile
hesabı analiz eder. ADR 0005 dış hesaplar için kalıbı koydu (OAuth `services/api`'de, uzun ömürlü
erişim bilgisi AES-256-GCM + AAD ile şifreli, kısa ömürlü token saklanmaz). Meta'nın "Instagram API
with Instagram Login" akışı bu kalıba tam uymuyor (ADR 0005 Revisit trigger): yenileme token'ı yok;
uzun ömürlü (60 gün) erişim token'ı alınır ve kullanılmadan önce, en az 24 saatlik olduğunda yenilenir.
PKCE belgelenmiyor; akış `state` + uygulama sırrıyla çalışır. Facebook Login sayfa ister ve markaların
hesabını okuma (Business Discovery) yalnızca onunla gelir; 0018 bunu kapsam dışı bıraktı (C-1, C-2).
Gönderi açıklamaları ve toplu istatistikler model sağlayıcısına (Anthropic, yurt dışı) gidecek; ADR
0004 dış veri aktarımını insan kararına bağlar. Meta Platform Koşulları veriyi gerektiği kadar tutmayı,
silme talebine uymayı ve yalnızca hizmet sağlayıcıyla paylaşmayı ister.

## Decision
1. Bağlantı "Instagram API with Instagram Login" ile, yalnızca `instagram_business_basic` ve
   `instagram_business_manage_insights` izinleriyle yapılır; şirket başına bir kayıt, şirkete ait.
2. Saklanan tek erişim bilgisi uzun ömürlü erişim token'ıdır; ADR 0005'in şifrelemesiyle (sağlayıcı
   `instagram` + şirket kimliği AAD), bitiş zamanıyla birlikte. Her kullanımda token 24 saatten eskiyse
   önce yenilenir ve yenisi yazılır; arka planda yenileme yoktur. Yenilenemeyen token bağlantıyı
   "koptu" yapar.
3. OAuth dönüşü Gmail'in tek kullanımlık, 10 dakikalık `oauth_states` kaydını paylaşır; kayıt bir
   sağlayıcı alanı taşır ve başka sağlayıcının dönüşünde kullanılamaz. PKCE doğrulayıcısı Instagram'da
   boştur.
4. Analizde Instagram'dan yalnızca spec 0018 R-7'deki alanlar istenir. Model sağlayıcısına yalnızca R-8
   gider: biyografi, açıklamaların ilk 500 karakteri (`@` adları maskelenmiş), gönderi türü ve tarihi,
   sayılar ve kitle yüzdeleri. Gönderi kimliği, bağlantısı, medya ve token gitmez. Sayıları ve en iyi 5
   gönderiyi panel hesaplar; model yalnızca metin yazar.
5. Saklanan yalnızca son analizdir (metin, panelin sayıları, en iyi 5 gönderinin bağlantısı); ham
   profil, açıklama ve istatistik okunur, kullanılır, atılır. Bağlantı kaldırılınca token ve analiz
   silinir.
6. Aktarım kararı insanındır (Galip Badem, 2026-12-15, spec 0018 C-4); hukuki görüş alınmadı. Kişisel
   veri olarak creator'ın kendi gönderileri ve toplu (kişiye inmeyen) kitle yüzdeleri gider; başka bir
   kişinin adı ya da kullanıcı adı gitmez.

## Consequences
- Bağlantı 60 gün kullanılmazsa kopar; Yönetici yeniden bağlar (spec G-3 uyarısı bunu görünür kılar).
- Token bir erişim token'ı olduğu için sızıntısı yenileme token'ından daha kısa ömürlüdür ama doğrudan
  kullanılabilir; korunması ADR 0005 ile aynıdır.
- Veri silme geri çağırması (Meta'nın silme callback'i) panel yayına çıkana kadar yoktur; yerine
  "veri silme talimatları" sayfası vardır (spec G-2). Meta'dan erişimi kaldırılan bağlantı ilk
  kullanımda "koptu" olur ama analiz Yönetici kaldırana kadar durur.
- `services/api` artık `graph.instagram.com` ve `api.instagram.com`'a da çıkar.
- Meta uygulaması geliştirme modunda, Standard Access ile kalır: yalnızca uygulamada rolü olan
  hesaplar bağlanabilir. Başka creator'lar için Meta incelemesi ve işletme doğrulaması gerekir.

## Notes
- **2026-12-16, spec 0019 (G-5):** creator analizinin türetilmiş sonucu (takipçi ve etkileşim
  sayıları, tür dağılımı, kitle yüzdeleri, analiz metinleri ve en iyi gönderilerin "neden" cümleleri)
  markaya özel iş birliği önerisi için model sağlayıcısına tekrar gider. Gönderi bağlantıları ve
  tarihleri, Instagram hesap kimliği, kullanıcı adı, ham açıklamalar ve token gitmez
  (`services/api/app/proposal_rules.model_input`, ai-engine `extra="forbid"`). Bu, madde 4'teki ham
  veriden daha az ama yeni bir aktarım amacıdır; hukuki görüş alınmadı, karar ürün sahibinindir.

## Alternatives considered
- **Facebook Login:** sayfa ister, kurulum ağır; marka hesabını okumayı açar ama 0018'in kapsamı değil.
  Facebook sayfası işi (yol haritası, ADR 0010) geldiğinde yeniden değerlendirilir.
- **Kısa ömürlü token, her analizde yeniden giriş:** Yönetici her analizde Instagram'a gitmek zorunda
  kalır; Editör analiz başlatamaz.
- **Ham gönderileri saklayıp analizi bunlardan tekrar üretmek:** Meta Koşulları "gerektiği kadar"
  ister ve panelde ham kişisel veri birikir; yenileme zaten 3/gün ve canlı veriyle yapılır.
- **Görselleri de modele göndermek:** görsel analiz daha zengin olurdu ama yayınlanmış medya bile
  yüklenip dışarı gider; maliyet ve kapsam büyür. Ayrı karar.

## Revisit triggers
- Facebook sayfası ya da marka hesabını okuma (Business Discovery) istendiğinde.
- Başka creator'lar bağlanacağında (Advanced Access, Meta incelemesi, işletme doğrulaması).
- Panel internete açıldığında (Meta veri silme callback'i, KMS — ADR 0005).
- Görsel/video analizi istendiğinde ya da model sağlayıcısının veri saklama koşulu değiştiğinde.
