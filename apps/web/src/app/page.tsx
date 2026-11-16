"use client";

import React, { useEffect, useState } from "react";
import { HealthStatusSchema, type HealthStatus } from "@bdm/shared";

type FetchState = "loading" | "success" | "error";

export default function HomePage() {
  const [state, setState] = useState<FetchState>("loading");
  const [healthData, setHealthData] = useState<HealthStatus | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const fetchHealth = () => {
    setState("loading");
    setErrorMessage(null);
    // Simüle edilen veya yerel backend kontrolü (Walking skeleton UX state doğrulama)
    const timer = setTimeout(() => {
      try {
        const dummyResponse = {
          status: "ok" as const,
          service: "ai-engine",
          version: "0.1.0",
          timestamp: new Date().toISOString()
        };
        const parsed = HealthStatusSchema.parse(dummyResponse);
        setHealthData(parsed);
        setState("success");
      } catch (err: unknown) {
        setErrorMessage(err instanceof Error ? err.message : "Bilinmeyen hata");
        setState("error");
      }
    }, 600);

    return () => clearTimeout(timer);
  };

  useEffect(() => {
    const cleanup = fetchHealth();
    return cleanup;
  }, []);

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
        padding: "4rem 1.5rem",
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between"
      }}
    >
      <div>
        <header style={{ marginBottom: "3.5rem", textAlign: "center" }}>
          {/* Durum Göstergesi (UX: Success / Loading / Error) */}
          {state === "loading" && (
            <div
              data-testid="loading-state"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "0.5rem",
                padding: "0.35rem 1rem",
                borderRadius: "9999px",
                backgroundColor: "rgba(99, 102, 241, 0.1)",
                color: "#A5B4FC",
                fontSize: "0.875rem",
                fontWeight: 600,
                marginBottom: "1rem",
                border: "1px solid rgba(99, 102, 241, 0.25)"
              }}
            >
              <span
                style={{
                  display: "inline-block",
                  width: "8px",
                  height: "8px",
                  borderRadius: "50%",
                  backgroundColor: "#818CF8",
                  animation: "pulse 1.5s infinite"
                }}
              />
              Sistem Durumu Kontrol Ediliyor...
            </div>
          )}

          {state === "error" && (
            <div
              data-testid="error-state"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "0.75rem",
                padding: "0.4rem 1rem",
                borderRadius: "9999px",
                backgroundColor: "rgba(239, 68, 68, 0.15)",
                color: "#FCA5A5",
                fontSize: "0.875rem",
                fontWeight: 600,
                marginBottom: "1rem",
                border: "1px solid rgba(239, 68, 68, 0.3)"
              }}
            >
              <span>● Backend Bağlantı Hatası: {errorMessage}</span>
              <button
                onClick={() => fetchHealth()}
                style={{
                  background: "#EF4444",
                  color: "#FFFFFF",
                  border: "none",
                  borderRadius: "9999px",
                  padding: "0.2rem 0.6rem",
                  fontSize: "0.75rem",
                  cursor: "pointer"
                }}
              >
                Tekrar Dene
              </button>
            </div>
          )}

          {state === "success" && (
            <div
              data-testid="success-state"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "0.5rem",
                padding: "0.25rem 0.75rem",
                borderRadius: "9999px",
                backgroundColor: "rgba(16, 185, 129, 0.15)",
                color: "#6EE7B7",
                fontSize: "0.875rem",
                fontWeight: 600,
                marginBottom: "1rem",
                border: "1px solid rgba(16, 185, 129, 0.3)"
              }}
            >
              <span style={{ color: "#10B981" }}>●</span> Sistem Hazır · Walking Skeleton v{healthData?.version || "0.1.0"}
            </div>
          )}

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

        {/* İçerik / Kartlar: Yükleme durumunda Skeleton UI, başarı durumunda içerik */}
        {state === "loading" ? (
          <div
            data-testid="skeleton-container"
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
              gap: "1.5rem",
              marginBottom: "3.5rem"
            }}
          >
            {[1, 2, 3, 4].map((i) => (
              <div
                key={i}
                style={{
                  backgroundColor: "rgba(17, 24, 39, 0.4)",
                  border: "1px solid rgba(255, 255, 255, 0.05)",
                  borderRadius: "1rem",
                  padding: "1.5rem",
                  minHeight: "160px"
                }}
              >
                <div
                  style={{
                    width: "80px",
                    height: "16px",
                    backgroundColor: "rgba(255, 255, 255, 0.06)",
                    borderRadius: "4px",
                    marginBottom: "1rem"
                  }}
                />
                <div
                  style={{
                    width: "60%",
                    height: "22px",
                    backgroundColor: "rgba(255, 255, 255, 0.08)",
                    borderRadius: "4px",
                    marginBottom: "0.75rem"
                  }}
                />
                <div
                  style={{
                    width: "90%",
                    height: "14px",
                    backgroundColor: "rgba(255, 255, 255, 0.05)",
                    borderRadius: "4px"
                  }}
                />
              </div>
            ))}
          </div>
        ) : (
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
        )}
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
