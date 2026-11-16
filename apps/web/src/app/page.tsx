import React from "react";

export default function HomePage() {
  const modules = [
    {
      title: "Creator x Brand İletişim",
      description: "Marka briefleri, onay süreçleri ve anlık iş birliği akışı.",
      badge: "İletişim & Onay",
      color: "#6366F1"
    },
    {
      title: "Günlük İçerik & Story Motoru",
      description: "Yapay zeka ile dikey hikaye fikirleri, kanca ve metin üretimi.",
      badge: "Trend & Story",
      color: "#EC4899"
    },
    {
      title: "Sesli Komutlu AI Video Editor",
      description: "Anlık timelapse önizlemesi ve sesli komutlarla timeline kurgusu.",
      badge: "CapCut Tarzı Edits",
      color: "#10B981"
    },
    {
      title: "Niş Odaklı Edit Şablonları",
      description: "E-ticaret, fitness ve SaaS sektörlerine özel kurgu reçeteleri.",
      badge: "Şablon Kütüphanesi",
      color: "#F59E0B"
    }
  ];

  return (
    <main
      style={{
        maxWidth: "1200px",
        margin: "0 auto",
        padding: "4rem 1.5rem"
      }}
    >
      <header style={{ marginBottom: "3.5rem", textAlign: "center" }}>
        <div
          style={{
            display: "inline-block",
            padding: "0.25rem 0.75rem",
            borderRadius: "9999px",
            backgroundColor: "rgba(99, 102, 241, 0.15)",
            color: "#818CF8",
            fontSize: "0.875rem",
            fontWeight: 600,
            marginBottom: "1rem",
            border: "1px solid rgba(99, 102, 241, 0.3)"
          }}
        >
          ● Sistem Hazır · Walking Skeleton v0.1.0
        </div>
        <h1
          style={{
            fontSize: "2.75rem",
            fontWeight: 800,
            letterSpacing: "-0.025em",
            margin: "0 0 1rem 0"
          }}
        >
          BDM Media Digital Marketing
        </h1>
        <p
          style={{
            fontSize: "1.125rem",
            color: "#9CA3AF",
            maxWidth: "650px",
            margin: "0 auto",
            lineHeight: 1.6
          }}
        >
          Yapay zeka destekli çok kanallı pazarlama, mobil içerik üretici stüdyosu
          ve ses kontrollü akıllı video kurgu ekosistemi.
        </p>
      </header>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
          gap: "1.5rem",
          marginBottom: "3.5rem"
        }}
      >
        {modules.map((m) => (
          <div
            key={m.title}
            style={{
              backgroundColor: "rgba(17, 24, 39, 0.7)",
              border: "1px solid rgba(255, 255, 255, 0.08)",
              borderRadius: "1rem",
              padding: "1.5rem",
              backdropFilter: "blur(12px)",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between"
            }}
          >
            <div>
              <span
                style={{
                  display: "inline-block",
                  padding: "0.2rem 0.6rem",
                  borderRadius: "0.375rem",
                  fontSize: "0.75rem",
                  fontWeight: 600,
                  backgroundColor: `${m.color}22`,
                  color: m.color,
                  marginBottom: "1rem"
                }}
              >
                {m.badge}
              </span>
              <h2
                style={{
                  fontSize: "1.25rem",
                  fontWeight: 700,
                  margin: "0 0 0.5rem 0",
                  color: "#F9FAFB"
                }}
              >
                {m.title}
              </h2>
              <p
                style={{
                  fontSize: "0.925rem",
                  color: "#9CA3AF",
                  lineHeight: 1.5,
                  margin: 0
                }}
              >
                {m.description}
              </p>
            </div>
          </div>
        ))}
      </div>

      <footer
        style={{
          textAlign: "center",
          borderTop: "1px solid rgba(255, 255, 255, 0.08)",
          paddingTop: "2rem",
          color: "#6B7280",
          fontSize: "0.875rem"
        }}
      >
        OWASP Top 10 ve Karpathy Mühendislik İlkeleri doğrultusunda ANEW ile inşa edilmektedir.
      </footer>
    </main>
  );
}
