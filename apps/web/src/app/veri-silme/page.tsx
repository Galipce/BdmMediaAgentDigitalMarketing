/* Spec 0018 G-2 / ADR 0009, ADR 0011: the "data deletion instructions" page Meta's app settings link to. Static
   text only; it reads no data and is open without signing in (middleware). Spec 0022 R-8 (G-7): the Meta
   connection may hold a Facebook page as well; the removal is on Ayarlar › Bağlı hesaplar. */

import React from "react";

export const metadata = { title: "Meta verilerinin silinmesi — BDM Panel" };

export default function DataDeletionPage() {
  return (
    <main style={{ minHeight: "100vh", background: "#0B0F19", color: "#F3F4F6", fontFamily: "Inter, -apple-system, 'Segoe UI', Roboto, sans-serif", padding: "48px 16px", boxSizing: "border-box" }}>
      <article style={{ maxWidth: 680, margin: "0 auto", display: "flex", flexDirection: "column", gap: 16, fontSize: 16, lineHeight: 1.6 }}>
        <h1 style={{ margin: 0, fontSize: 28 }}>Instagram ve Facebook sayfası verilerinin silinmesi</h1>
        <p style={{ margin: 0, color: "#D1D5DB" }}>
          BDM Panel, bir şirketin Meta ile bağladığı Instagram hesabından yalnızca profil bilgisini, son gönderileri ve hesap
          istatistiklerini creator analizi için okur. Okunan gönderi açıklamaları ve istatistikler saklanmaz; panelde
          yalnızca son analiz (AI&apos;ın yazdığı metin, panelin hesapladığı özet sayılar ve en iyi 5 gönderinin bağlantısı) ile
          şifrelenmiş erişim bilgisi tutulur.
        </p>
        <p style={{ margin: 0, color: "#D1D5DB" }}>
          Bağlantıya bir Facebook sayfası da eklenmişse panel sayfanın yalnızca kimliğini ve adını saklar; takipçi sayısı
          ekran açıldığında okunur ve saklanmaz. Sayfada paylaşım, yorum, mesaj ya da reklam izni istenmez.
        </p>
        <h2 style={{ margin: "8px 0 0", fontSize: 20 }}>Verileriniz nasıl silinir?</h2>
        <ol style={{ margin: 0, paddingLeft: 22, color: "#D1D5DB" }}>
          <li>Panelde ilgili şirketin <strong>Ayarlar → Bağlı hesaplar</strong> bölümünü açın.</li>
          <li>Şirketin Yöneticisi <strong>Kaldır</strong> düğmesine basıp onaylar.</li>
          <li>
            Meta erişim bilgisi, Instagram hesabı ve Facebook sayfası bilgisi ve (creator şirketinde) creator analizi o anda
            kalıcı olarak silinir; çöp kutusu yoktur.
          </li>
        </ol>
        <p style={{ margin: 0, color: "#D1D5DB" }}>
          Panelden kaldırmak yalnızca paneldeki kopyayı siler. Uygulamanın Instagram hesabınıza ve Facebook sayfanıza erişimi
          Meta&apos;da işletme portföyünüze verilmiştir; onu Meta işletme ayarlarınızdan kaldırın (Meta Business Suite →
          Ayarlar → İşletme entegrasyonları). Erişimi önce Meta&apos;dan kaldırırsanız panel bağlantıyı bir sonraki
          kullanımda &quot;bağlantı koptu&quot; olarak gösterir; kalan bilgiyi silmek için Yönetici bağlantıyı panelden kaldırır.
        </p>
        <p style={{ margin: 0, color: "#9CA3AF", fontSize: 14 }}>
          Bir silme talebi için şirketinizin panel Yöneticisiyle iletişime geçin.
        </p>
      </article>
    </main>
  );
}
