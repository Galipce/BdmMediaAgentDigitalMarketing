"use client";

import React, { useEffect, useState } from "react";
import {
  HealthStatusSchema,
  type HealthStatus,
  type Brief,
  type BriefStatus,
  transitionBrief,
  validateCreateBriefInput
} from "@bdm/shared";

type FetchState = "loading" | "success" | "error";

const INITIAL_BRIEFS: Brief[] = [
  {
    id: "brief-001",
    campaignId: "camp-01",
    brandId: "brand-bdm",
    title: "Yaz Koleksiyonu TikTok Reels Serisi",
    description: "Yeni spor giyim lansmanımız için 3 adet dinamik dikey video kurgusu.",
    category: "fitness",
    budgetCents: 1500000, // 15.000 TL
    deadline: new Date(Date.now() + 86400000 * 7).toISOString(),
    status: "published",
    guidelines: ["9:16 dikey", "İlk 3 saniye kanca", "Marka müziği"],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString()
  },
  {
    id: "brief-002",
    campaignId: "camp-02",
    brandId: "brand-bdm",
    title: "SaaS Tanıtım Viral Kanca Videosu",
    description: "Yapay zeka video editörü ürünümüz için problem-çözüm formatında CapCut tarzı edit.",
    category: "saas",
    budgetCents: 2500000, // 25.000 TL
    deadline: new Date(Date.now() + 86400000 * 5).toISOString(),
    status: "submitted",
    assignedCreatorId: "creator-alex",
    deliverableUrl: "https://storage.bdmmedia.com/videos/saas-preview.mp4",
    guidelines: ["Hızlı geçişler", "Altyazı zorunlu", "Call to Action"],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString()
  },
  {
    id: "brief-003",
    campaignId: "camp-03",
    brandId: "brand-bdm",
    title: "Organik Cilt Bakımı Günlük Rutin",
    description: "Sabah rutini eşliğinde doğal içerikli krem serisi deneyimi.",
    category: "beauty",
    budgetCents: 1200000, // 12.000 TL
    deadline: new Date(Date.now() + 86400000 * 10).toISOString(),
    status: "approved",
    assignedCreatorId: "creator-selin",
    deliverableUrl: "https://storage.bdmmedia.com/videos/beauty-final.mp4",
    guidelines: ["Doğal ışık", "ASMR ses tasarımı"],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString()
  }
];

export default function HomePage() {
  const [fetchState, setFetchState] = useState<FetchState>("loading");
  const [healthData, setHealthData] = useState<HealthStatus | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Collab Brief Yönetim Durumları
  const [briefs, setBriefs] = useState<Brief[]>(INITIAL_BRIEFS);
  const [activeFilter, setActiveFilter] = useState<"all" | BriefStatus>("all");
  const [showCreateModal, setShowCreateModal] = useState<boolean>(false);
  const [newTitle, setNewTitle] = useState("");
  const [newBudget, setNewBudget] = useState("18000");
  const [newCategory, setNewCategory] = useState<Brief["category"]>("tech");
  const [newDescription, setNewDescription] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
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
        setFetchState("success");
      } catch (err: unknown) {
        setErrorMessage(err instanceof Error ? err.message : "Bilinmeyen hata");
        setFetchState("error");
      }
    }, 400);

    return () => clearTimeout(timer);
  }, []);

  const handleApprove = (brief: Brief) => {
    try {
      const updated = transitionBrief(brief, "approved", {
        role: "brand",
        userId: "brand-bdm"
      });
      setBriefs((prev) => prev.map((b) => (b.id === brief.id ? updated : b)));
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Onaylama başarısız");
    }
  };

  const handleCreateBrief = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    const budgetCents = parseInt(newBudget, 10) * 100;
    const candidate = {
      id: `brief-${Date.now()}`,
      campaignId: "camp-001",
      brandId: "brand-bdm",
      title: newTitle,
      description: newDescription,
      category: newCategory,
      budgetCents,
      deadline: new Date(Date.now() + 86400000 * 14).toISOString(),
      status: "published" as const,
      guidelines: ["BDM Media kreatif yönergeleri"],
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString()
    };

    const validation = validateCreateBriefInput(candidate);
    if (!validation.valid) {
      setFormError(validation.errors?.[0] || "Doğrulama hatası");
      return;
    }

    setBriefs((prev) => [candidate, ...prev]);
    setShowCreateModal(false);
    setNewTitle("");
    setNewDescription("");
  };

  const filteredBriefs = briefs.filter((b) => {
    if (activeFilter === "all") return true;
    return b.status === activeFilter;
  });

  const getStatusBadge = (status: BriefStatus) => {
    switch (status) {
      case "published":
        return { label: "Açık Brief", bg: "rgba(99, 102, 241, 0.15)", text: "#818CF8", border: "#6366F1" };
      case "assigned":
        return { label: "Üretimde", bg: "rgba(59, 130, 246, 0.15)", text: "#60A5FA", border: "#3B82F6" };
      case "submitted":
        return { label: "İncelemede", bg: "rgba(245, 158, 11, 0.15)", text: "#FBBF24", border: "#F59E0B" };
      case "approved":
        return { label: "Onaylandı", bg: "rgba(16, 185, 129, 0.15)", text: "#34D399", border: "#10B981" };
      case "completed":
        return { label: "Tamamlandı", bg: "rgba(107, 114, 128, 0.15)", text: "#9CA3AF", border: "#6B7280" };
      case "cancelled":
        return { label: "İptal", bg: "rgba(239, 68, 68, 0.15)", text: "#F87171", border: "#EF4444" };
      default:
        return { label: status, bg: "rgba(255,255,255,0.1)", text: "#FFF", border: "#555" };
    }
  };

  return (
    <main
      style={{
        maxWidth: "1200px",
        margin: "0 auto",
        padding: "3rem 1.5rem",
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between"
      }}
    >
      <div>
        {/* Üst Bilgi Başlığı */}
        <header style={{ marginBottom: "2.5rem", textAlign: "center" }}>
          {fetchState === "loading" && (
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
                  backgroundColor: "#818CF8"
                }}
              />
              Sistem Başlatılıyor...
            </div>
          )}

          {fetchState === "success" && (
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
              <span style={{ color: "#10B981" }}>●</span> Sistem Hazır · BDM Media v0.2.0 (Spec 0002)
            </div>
          )}

          <h1
            style={{
              fontSize: "2.5rem",
              fontWeight: 800,
              letterSpacing: "-0.025em",
              margin: "0 0 0.75rem 0"
            }}
          >
            BDM Media — Creator x Brand İş Birliği Paneli
          </h1>
          <p
            style={{
              fontSize: "1.1rem",
              color: "#9CA3AF",
              maxWidth: "650px",
              margin: "0 auto",
              lineHeight: 1.6
            }}
          >
            Marka briefleri, içerik üretici eşleşmesi ve güvenli onay akışı.
          </p>
        </header>

        {/* Aksiyon Barı & Filtre Sekmeleri */}
        <section
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "1rem",
            marginBottom: "2rem",
            paddingBottom: "1rem",
            borderBottom: "1px solid rgba(255, 255, 255, 0.08)"
          }}
        >
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            {[
              { id: "all", label: "Tüm Briefler" },
              { id: "published", label: "Açık (Başvuruya Hazır)" },
              { id: "submitted", label: "İncelemede (Teslim Edilen)" },
              { id: "approved", label: "Onaylananlar" }
            ].map((tab) => (
              <button
                key={tab.id}
                data-testid={`filter-${tab.id}`}
                onClick={() => setActiveFilter(tab.id as typeof activeFilter)}
                style={{
                  padding: "0.4rem 0.85rem",
                  borderRadius: "0.5rem",
                  fontSize: "0.875rem",
                  fontWeight: 600,
                  backgroundColor: activeFilter === tab.id ? "#6366F1" : "rgba(255, 255, 255, 0.05)",
                  color: activeFilter === tab.id ? "#FFFFFF" : "#9CA3AF",
                  border: "none",
                  cursor: "pointer",
                  transition: "all 0.15s ease"
                }}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <button
            data-testid="create-brief-btn"
            onClick={() => setShowCreateModal(true)}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "0.5rem",
              padding: "0.5rem 1rem",
              borderRadius: "0.5rem",
              backgroundColor: "#10B981",
              color: "#FFFFFF",
              fontSize: "0.875rem",
              fontWeight: 700,
              border: "none",
              cursor: "pointer",
              boxShadow: "0 4px 12px rgba(16, 185, 129, 0.25)"
            }}
          >
            + Yeni Brief Oluştur
          </button>
        </section>

        {/* Brief Kartları Grid */}
        {fetchState === "loading" ? (
          <div
            data-testid="skeleton-container"
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
              gap: "1.5rem"
            }}
          >
            {[1, 2, 3].map((n) => (
              <div
                key={n}
                style={{
                  backgroundColor: "rgba(17, 24, 39, 0.4)",
                  border: "1px solid rgba(255, 255, 255, 0.05)",
                  borderRadius: "1rem",
                  padding: "1.5rem",
                  minHeight: "180px"
                }}
              >
                <div style={{ width: "60px", height: "16px", backgroundColor: "rgba(255,255,255,0.06)", marginBottom: "1rem", borderRadius: "4px" }} />
                <div style={{ width: "80%", height: "24px", backgroundColor: "rgba(255,255,255,0.08)", marginBottom: "0.5rem", borderRadius: "4px" }} />
                <div style={{ width: "100%", height: "16px", backgroundColor: "rgba(255,255,255,0.05)", borderRadius: "4px" }} />
              </div>
            ))}
          </div>
        ) : filteredBriefs.length === 0 ? (
          /* Boş Durum (Empty State) */
          <div
            data-testid="empty-briefs"
            style={{
              textAlign: "center",
              padding: "4rem 2rem",
              backgroundColor: "rgba(17, 24, 39, 0.5)",
              borderRadius: "1rem",
              border: "1px dashed rgba(255, 255, 255, 0.15)"
            }}
          >
            <div style={{ fontSize: "2rem", marginBottom: "0.75rem" }}>📋</div>
            <h3 style={{ fontSize: "1.25rem", fontWeight: 700, margin: "0 0 0.5rem 0", color: "#F9FAFB" }}>
              Bu filtrede brief bulunamadı
            </h3>
            <p style={{ color: "#9CA3AF", fontSize: "0.95rem", margin: "0 0 1.5rem 0" }}>
              Yeni bir kreatif kampanya briefi oluşturarak içerik üreticileriyle iş birliğine başlayabilirsiniz.
            </p>
            <button
              onClick={() => setShowCreateModal(true)}
              style={{
                padding: "0.5rem 1.25rem",
                borderRadius: "0.5rem",
                backgroundColor: "#6366F1",
                color: "#FFFFFF",
                fontSize: "0.875rem",
                fontWeight: 600,
                border: "none",
                cursor: "pointer"
              }}
            >
              Hemen Brief Oluştur
            </button>
          </div>
        ) : (
          /* Brief Listesi */
          <div
            data-testid="briefs-grid"
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
              gap: "1.5rem"
            }}
          >
            {filteredBriefs.map((brief) => {
              const badge = getStatusBadge(brief.status);
              return (
                <div
                  key={brief.id}
                  data-testid={`brief-card-${brief.id}`}
                  style={{
                    backgroundColor: "rgba(17, 24, 39, 0.75)",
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
                    {/* Kart Üst Bilgisi */}
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        marginBottom: "1rem"
                      }}
                    >
                      <span
                        style={{
                          fontSize: "0.75rem",
                          fontWeight: 700,
                          textTransform: "uppercase",
                          padding: "0.2rem 0.5rem",
                          borderRadius: "0.375rem",
                          backgroundColor: "rgba(99, 102, 241, 0.15)",
                          color: "#818CF8"
                        }}
                      >
                        #{brief.category}
                      </span>
                      <span
                        data-testid={`status-badge-${brief.id}`}
                        style={{
                          fontSize: "0.75rem",
                          fontWeight: 600,
                          padding: "0.25rem 0.6rem",
                          borderRadius: "9999px",
                          backgroundColor: badge.bg,
                          color: badge.text,
                          border: `1px solid ${badge.border}44`
                        }}
                      >
                        {badge.label}
                      </span>
                    </div>

                    <h2
                      style={{
                        fontSize: "1.2rem",
                        fontWeight: 700,
                        margin: "0 0 0.5rem 0",
                        color: "#F9FAFB"
                      }}
                    >
                      {brief.title}
                    </h2>
                    <p
                      style={{
                        fontSize: "0.9rem",
                        color: "#9CA3AF",
                        lineHeight: 1.5,
                        margin: "0 0 1rem 0"
                      }}
                    >
                      {brief.description}
                    </p>

                    {/* Yönergeler */}
                    <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", marginBottom: "1.25rem" }}>
                      {brief.guidelines.map((g, idx) => (
                        <span
                          key={idx}
                          style={{
                            fontSize: "0.75rem",
                            color: "#D1D5DB",
                            backgroundColor: "rgba(255, 255, 255, 0.05)",
                            padding: "0.15rem 0.45rem",
                            borderRadius: "0.25rem"
                          }}
                        >
                          ✓ {g}
                        </span>
                      ))}
                    </div>
                  </div>

                  {/* Kart Altı: Bütçe ve Aksiyon */}
                  <div
                    style={{
                      borderTop: "1px solid rgba(255, 255, 255, 0.06)",
                      paddingTop: "1rem",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center"
                    }}
                  >
                    <div>
                      <span style={{ fontSize: "0.75rem", color: "#6B7280", display: "block" }}>Bütçe</span>
                      <strong style={{ fontSize: "1.1rem", color: "#10B981" }}>
                        {(brief.budgetCents / 100).toLocaleString("tr-TR")} ₺
                      </strong>
                    </div>

                    {/* Duruma göre aksiyon butonu */}
                    {brief.status === "submitted" && (
                      <button
                        data-testid={`approve-btn-${brief.id}`}
                        onClick={() => handleApprove(brief)}
                        style={{
                          padding: "0.4rem 0.85rem",
                          borderRadius: "0.5rem",
                          backgroundColor: "#10B981",
                          color: "#FFFFFF",
                          fontSize: "0.8rem",
                          fontWeight: 700,
                          border: "none",
                          cursor: "pointer"
                        }}
                      >
                        ✓ Teslimatı Onayla
                      </button>
                    )}

                    {brief.status === "published" && (
                      <span style={{ fontSize: "0.8rem", color: "#818CF8", fontWeight: 600 }}>
                        Başvuruya Açık
                      </span>
                    )}

                    {brief.status === "approved" && (
                      <span style={{ fontSize: "0.8rem", color: "#34D399", fontWeight: 600 }}>
                        ✓ Onaylandı
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Modal: Yeni Brief Oluştur */}
        {showCreateModal && (
          <div
            data-testid="create-brief-modal"
            style={{
              position: "fixed",
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
              backgroundColor: "rgba(0, 0, 0, 0.75)",
              backdropFilter: "blur(4px)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              padding: "1rem",
              zIndex: 100
            }}
          >
            <div
              style={{
                backgroundColor: "#111827",
                border: "1px solid rgba(255, 255, 255, 0.12)",
                borderRadius: "1rem",
                padding: "2rem",
                width: "100%",
                maxWidth: "500px"
              }}
            >
              <h2 style={{ fontSize: "1.35rem", fontWeight: 800, margin: "0 0 1.25rem 0", color: "#F9FAFB" }}>
                Yeni Kampanya Briefi Tanımla
              </h2>

              {formError && (
                <div
                  data-testid="form-error"
                  style={{
                    backgroundColor: "rgba(239, 68, 68, 0.15)",
                    border: "1px solid rgba(239, 68, 68, 0.3)",
                    color: "#FCA5A5",
                    padding: "0.5rem 0.75rem",
                    borderRadius: "0.5rem",
                    fontSize: "0.85rem",
                    marginBottom: "1rem"
                  }}
                >
                  {formError}
                </div>
              )}

              <form onSubmit={handleCreateBrief}>
                <div style={{ marginBottom: "1rem" }}>
                  <label style={{ display: "block", fontSize: "0.85rem", color: "#9CA3AF", marginBottom: "0.35rem" }}>
                    Brief Başlığı
                  </label>
                  <input
                    data-testid="input-title"
                    required
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    placeholder="Örn: E-ticaret Ürün Tanıtım Reels"
                    style={{
                      width: "100%",
                      padding: "0.5rem 0.75rem",
                      borderRadius: "0.5rem",
                      backgroundColor: "rgba(255, 255, 255, 0.05)",
                      border: "1px solid rgba(255, 255, 255, 0.1)",
                      color: "#FFFFFF",
                      fontSize: "0.9rem"
                    }}
                  />
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", marginBottom: "1rem" }}>
                  <div>
                    <label style={{ display: "block", fontSize: "0.85rem", color: "#9CA3AF", marginBottom: "0.35rem" }}>
                      Kategori
                    </label>
                    <select
                      data-testid="select-category"
                      value={newCategory}
                      onChange={(e) => setNewCategory(e.target.value as Brief["category"])}
                      style={{
                        width: "100%",
                        padding: "0.5rem",
                        borderRadius: "0.5rem",
                        backgroundColor: "#1F2937",
                        border: "1px solid rgba(255, 255, 255, 0.1)",
                        color: "#FFFFFF",
                        fontSize: "0.9rem"
                      }}
                    >
                      <option value="fashion">Fashion</option>
                      <option value="tech">Tech</option>
                      <option value="fitness">Fitness</option>
                      <option value="saas">SaaS</option>
                      <option value="beauty">Beauty</option>
                    </select>
                  </div>

                  <div>
                    <label style={{ display: "block", fontSize: "0.85rem", color: "#9CA3AF", marginBottom: "0.35rem" }}>
                      Bütçe (₺)
                    </label>
                    <input
                      data-testid="input-budget"
                      type="number"
                      required
                      value={newBudget}
                      onChange={(e) => setNewBudget(e.target.value)}
                      style={{
                        width: "100%",
                        padding: "0.5rem 0.75rem",
                        borderRadius: "0.5rem",
                        backgroundColor: "rgba(255, 255, 255, 0.05)",
                        border: "1px solid rgba(255, 255, 255, 0.1)",
                        color: "#FFFFFF",
                        fontSize: "0.9rem"
                      }}
                    />
                  </div>
                </div>

                <div style={{ marginBottom: "1.5rem" }}>
                  <label style={{ display: "block", fontSize: "0.85rem", color: "#9CA3AF", marginBottom: "0.35rem" }}>
                    Kreatif Açıklama
                  </label>
                  <textarea
                    data-testid="input-description"
                    required
                    rows={3}
                    value={newDescription}
                    onChange={(e) => setNewDescription(e.target.value)}
                    placeholder="İçerik üreticisinden beklenen kurgu ve detaylar..."
                    style={{
                      width: "100%",
                      padding: "0.5rem 0.75rem",
                      borderRadius: "0.5rem",
                      backgroundColor: "rgba(255, 255, 255, 0.05)",
                      border: "1px solid rgba(255, 255, 255, 0.1)",
                      color: "#FFFFFF",
                      fontSize: "0.9rem"
                    }}
                  />
                </div>

                <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
                  <button
                    type="button"
                    onClick={() => setShowCreateModal(false)}
                    style={{
                      padding: "0.5rem 1rem",
                      borderRadius: "0.5rem",
                      backgroundColor: "transparent",
                      color: "#9CA3AF",
                      border: "1px solid rgba(255, 255, 255, 0.1)",
                      fontSize: "0.875rem",
                      cursor: "pointer"
                    }}
                  >
                    Vazgeç
                  </button>
                  <button
                    data-testid="submit-brief-btn"
                    type="submit"
                    style={{
                      padding: "0.5rem 1.25rem",
                      borderRadius: "0.5rem",
                      backgroundColor: "#6366F1",
                      color: "#FFFFFF",
                      fontSize: "0.875rem",
                      fontWeight: 600,
                      border: "none",
                      cursor: "pointer"
                    }}
                  >
                    Yayınla
                  </button>
                </div>
              </form>
            </div>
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
        OWASP Top 10 ve Karpathy Mühendislik İlkeleri ile ANEW çerçevesinde geliştirilmektedir.
      </footer>
    </main>
  );
}
