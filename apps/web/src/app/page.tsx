"use client";

import React, { useEffect, useState } from "react";
import { PanelHeader } from "../components/panel-header";
import { fetchWithSession } from "../lib/session-client";
import {
  HealthStatusSchema,
  type HealthStatus,
  type Brief,
  type BriefStatus,
  transitionBrief,
  validateCreateBriefInput,
  type DailyStory,
  type Niche,
  type HookType,
  validateGenerateStoryInput,
  sanitizePromptTopic,
  type TimelineOp,
  type TimelineState,
  applyTimelineOp,
  undoTimelineOp,
  redoTimelineOp,
  type VideoExportJob
} from "@bdm/shared";

type FetchState = "loading" | "success" | "error";
type ActiveTab = "briefs" | "story-studio" | "video-editor";

const INITIAL_BRIEFS: Brief[] = [
  {
    id: "brief-001",
    campaignId: "camp-01",
    brandId: "brand-bdm",
    title: "Yaz Koleksiyonu TikTok Reels Serisi",
    description: "Yeni spor giyim lansmanımız için 3 adet dinamik dikey video kurgusu.",
    category: "fitness",
    budgetCents: 1500000,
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
    budgetCents: 2500000,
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
    budgetCents: 1200000,
    deadline: new Date(Date.now() + 86400000 * 10).toISOString(),
    status: "approved",
    assignedCreatorId: "creator-selin",
    deliverableUrl: "https://storage.bdmmedia.com/videos/beauty-final.mp4",
    guidelines: ["Doğal ışık", "ASMR ses tasarımı"],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString()
  }
];

const INITIAL_TIMELINE: TimelineState = {
  trackId: "track-main-01",
  totalDurationMs: 30000,
  operations: [
    {
      id: "op-init-1",
      type: "trim",
      startTimeMs: 0,
      endTimeMs: 2500,
      params: { action: "silence_removal" },
      appliedAt: new Date().toISOString()
    },
    {
      id: "op-init-2",
      type: "caption",
      startTimeMs: 2500,
      endTimeMs: 7000,
      params: { text: "Yapay Zeka ile 3 Saniyede Kurgu" },
      appliedAt: new Date().toISOString()
    }
  ],
  undoStack: [],
  redoStack: []
};

export default function HomePage() {
  const [currentUser, setCurrentUser] = useState<{
    email: string;
    role: "brand" | "creator" | "admin";
  } | null>(null);
  const [authLoading, setAuthLoading] = useState(true);

  useEffect(() => {
    fetchWithSession("/api/auth/me")
      .then((res) => {
        if (res.ok) {
          return res.json().then((data) => {
            setCurrentUser(data);
            setAuthLoading(false);
          });
        }
        if (typeof window !== "undefined") {
          const isExpired =
            (res as { sessionExpired?: boolean }).sessionExpired || res.status === 401;
          window.location.href = isExpired ? "/giris?oturum=bitti" : "/giris";
        }
      })
      .catch(() => {
        if (typeof window !== "undefined") {
          window.location.href = "/giris";
        }
      });
  }, []);

  const [activeTab, setActiveTab] = useState<ActiveTab>("briefs");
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

  // Daily Story & Hook Studio Durumları (Spec 0003)
  const [storyNiche, setStoryNiche] = useState<Niche>("saas");
  const [storyHookType, setStoryHookType] = useState<HookType>("pain_point");
  const [storyTopic, setStoryTopic] = useState("");
  const [storyState, setStoryState] = useState<"empty" | "loading" | "success" | "error">("empty");
  const [generatedStory, setGeneratedStory] = useState<DailyStory | null>(null);
  const [storyError, setStoryError] = useState<string | null>(null);
  const [copyFeedback, setCopyFeedback] = useState(false);

  // Voice AI Video Editor Durumları (Spec 0004)
  const [timeline, setTimeline] = useState<TimelineState>(INITIAL_TIMELINE);
  const [voiceInput, setVoiceInput] = useState("");
  const [editorState, setEditorState] = useState<"ready" | "processing" | "rendering" | "error">("ready");
  const [editorError, setEditorError] = useState<string | null>(null);
  const [renderJob, setRenderJob] = useState<VideoExportJob | null>(null);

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

  const handleGenerateStory = (e: React.FormEvent) => {
    e.preventDefault();
    setStoryError(null);

    const validation = validateGenerateStoryInput({
      niche: storyNiche,
      hookType: storyHookType,
      topic: storyTopic
    });

    if (!validation.success) {
      setStoryError(validation.errors?.[0] || "Girdi doğrulama hatası");
      setStoryState("error");
      return;
    }

    setStoryState("loading");

    setTimeout(() => {
      const cleanTopic = sanitizePromptTopic(storyTopic);
      const topicTag = cleanTopic ? ` [${cleanTopic}]` : "";

      const newStory: DailyStory = {
        id: `story-${Date.now().toString(36)}`,
        niche: storyNiche,
        hookType: storyHookType,
        hookText:
          storyHookType === "pain_point"
            ? `Hala manuel iş akışlarıyla zaman mı kaybediyorsunuz?${topicTag}`
            : storyHookType === "curiosity"
              ? `Bu stratejiyi deneyen markaların dönüşüm oranı 2 katına çıkıyor!${topicTag}`
              : `Sektörün %80'i bu basit adımı atladığı için geride kalıyor!${topicTag}`,
        targetPlatform: "instagram_reels",
        scenes: [
          {
            sceneNumber: 1,
            durationSeconds: 3,
            spokenText: "İlk 3 saniye: Dikkat çeken kanca cümlesi ve doğrudan kameraya bakış.",
            visualCue: "Hızlı zoom efekti ve dikkat çekici yüz ifadesi (B-roll)"
          },
          {
            sceneNumber: 2,
            durationSeconds: 10,
            spokenText: "Problem: Hedef kitlenin her gün yaşadığı en büyük zorluğu somutlaştırın.",
            visualCue: "Uygulama arayüzü veya ürün kullanımından kısa timelapse kesiti"
          },
          {
            sceneNumber: 3,
            durationSeconds: 12,
            spokenText: "Çözüm: BDM Media motorunun sağladığı pratik ve kanıtlanmış yaklaşım.",
            visualCue: "Ekranda beliren 3 maddelik infografik ve vurgu geçişi"
          },
          {
            sceneNumber: 4,
            durationSeconds: 5,
            spokenText: "Eyleme Çağrı: Yorumlara 'ŞABLON' yaz, detaylı rehberi DM'den gönderelim!",
            visualCue: "Dinamik outro kartı, kaydet ve takip et ikonları"
          }
        ],
        callToAction: "Yorumlara 'ŞABLON' yaz, detaylı rehberi DM'den gönderelim!",
        estimatedDurationSeconds: 30,
        createdAt: new Date().toISOString()
      };

      setGeneratedStory(newStory);
      setStoryState("success");
    }, 700);
  };

  const handleCopyScript = () => {
    if (!generatedStory) return;
    const script = `--- BDM Media Viral Dikey Senaryo ---
Niş: ${generatedStory.niche.toUpperCase()} | Kanca Türü: ${generatedStory.hookType}
Kanca: ${generatedStory.hookText}

${generatedStory.scenes
  .map(
    (s) =>
      `[Sahne ${s.sceneNumber} - ${s.durationSeconds}s]
Metin: ${s.spokenText}
Görsel: ${s.visualCue}`
  )
  .join("\n\n")}

CTA: ${generatedStory.callToAction}`;

    navigator.clipboard?.writeText(script);
    setCopyFeedback(true);
    setTimeout(() => setCopyFeedback(false), 2000);
  };

  // Video Editör Sesli Komut & İşlem Yönetimi (Spec 0004)
  const handleExecuteVoiceCommand = (cmdText: string) => {
    if (!cmdText.trim()) return;
    setEditorError(null);
    setEditorState("processing");

    setTimeout(() => {
      const lower = cmdText.toLowerCase();
      let newOp: TimelineOp | null = null;
      const opId = `op-${Date.now().toString(36)}`;
      const now = new Date().toISOString();

      if (lower.includes("ilk 3") || lower.includes("sessizliği") || lower.includes("kes") || lower.includes("kırp")) {
        newOp = {
          id: opId,
          type: "trim",
          startTimeMs: 0,
          endTimeMs: 3000,
          params: { action: "silence_removal" },
          appliedAt: now
        };
      } else if (lower.includes("altyazı") || lower.includes("caption")) {
        newOp = {
          id: opId,
          type: "caption",
          startTimeMs: 3000,
          endTimeMs: 8000,
          params: { text: "Viral Kanca: Bu Fırsatı Kaçırma!" },
          appliedAt: now
        };
      } else if (lower.includes("b-roll") || lower.includes("broll")) {
        newOp = {
          id: opId,
          type: "b_roll",
          startTimeMs: 5000,
          endTimeMs: 12000,
          params: { assetKey: "broll-saas-dashboard" },
          appliedAt: now
        };
      } else if (lower.includes("hız") || lower.includes("speed")) {
        newOp = {
          id: opId,
          type: "speed",
          startTimeMs: 0,
          endTimeMs: 15000,
          params: { speedFactor: 1.25 },
          appliedAt: now
        };
      }

      if (newOp) {
        setTimeline((prev) => applyTimelineOp(prev, newOp!));
        setVoiceInput("");
        setEditorState("ready");
      } else {
        setEditorError("Ses komutu anlaşılamadı. Lütfen 'İlk 3 saniyeyi kes' veya 'Altyazı ekle' gibi net bir kurgu komutu verin.");
        setEditorState("error");
      }
    }, 600);
  };

  const handleUndo = () => {
    setTimeline((prev) => undoTimelineOp(prev));
  };

  const handleRedo = () => {
    setTimeline((prev) => redoTimelineOp(prev));
  };

  const handleExport = () => {
    setEditorState("rendering");
    setTimeout(() => {
      const job: VideoExportJob = {
        jobId: `job-${Date.now().toString(36)}`,
        timelineTrackId: timeline.trackId,
        status: "completed",
        timeoutMs: 600000, // 10 dakika (BR-3)
        outputMediaKey: `export-uuid7-${Date.now()}`,
        presignedUrl: "https://storage.bdmmedia.com/exports/final-9-16.mp4",
        expiresInSeconds: 3600, // 1 saat (BR-4)
        createdAt: new Date().toISOString()
      };
      setRenderJob(job);
      setEditorState("ready");
    }, 1200);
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

  const getOpBadge = (type: TimelineOp["type"]) => {
    switch (type) {
      case "trim":
      case "cut":
        return { label: "✂️ Kırpma", bg: "rgba(245, 158, 11, 0.2)", text: "#FBBF24", border: "#F59E0B" };
      case "caption":
        return { label: "💬 Altyazı", bg: "rgba(6, 182, 212, 0.2)", text: "#22D3EE", border: "#06B6D4" };
      case "b_roll":
        return { label: "🎬 B-Roll", bg: "rgba(16, 185, 129, 0.2)", text: "#34D399", border: "#10B981" };
      case "speed":
        return { label: "⚡ Hız", bg: "rgba(236, 72, 153, 0.2)", text: "#F472B6", border: "#EC4899" };
      case "filter":
        return { label: "🎨 Filtre", bg: "rgba(139, 92, 246, 0.2)", text: "#C084FC", border: "#8B5CF6" };
      default:
        return { label: type, bg: "rgba(255,255,255,0.1)", text: "#FFF", border: "#555" };
    }
  };

  if (authLoading || !currentUser) {
    return null;
  }

  const panelTab =
    activeTab === "briefs"
      ? "briefler"
      : activeTab === "story-studio"
      ? "story"
      : "editor";

  return (
    <div style={{ minHeight: "100vh", background: "#0B0F19", color: "#F3F4F6" }}>
      <PanelHeader
        activeTab={panelTab}
        onTabChange={(tab) =>
          setActiveTab(
            tab === "briefler"
              ? "briefs"
              : tab === "story"
              ? "story-studio"
              : "video-editor"
          )
        }
        user={currentUser}
      />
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
        <header style={{ marginBottom: "2rem", textAlign: "center" }}>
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
              <span style={{ color: "#10B981" }}>●</span> Sistem Hazır · BDM Media v0.4.0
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
            BDM Media — AI Pazarlama & Kurgu Stüdyosu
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
            Marka-Creator iş birlikleri, viral dikey hikaye kancaları ve ses kontrollü AI video editörü.
          </p>

          {/* Modül Sekme Seçici */}
          <div
            style={{
              display: "inline-flex",
              backgroundColor: "rgba(31, 41, 55, 0.6)",
              padding: "0.35rem",
              borderRadius: "1rem",
              gap: "0.5rem",
              marginTop: "1.5rem",
              border: "1px solid rgba(255, 255, 255, 0.08)"
            }}
          >
            <button
              onClick={() => setActiveTab("briefs")}
              style={{
                padding: "0.5rem 1.25rem",
                borderRadius: "0.75rem",
                border: "none",
                fontWeight: 600,
                fontSize: "0.95rem",
                cursor: "pointer",
                transition: "all 0.2s",
                backgroundColor: activeTab === "briefs" ? "#6366F1" : "transparent",
                color: activeTab === "briefs" ? "#FFFFFF" : "#9CA3AF"
              }}
            >
              🤝 Marka Brief Paneli
            </button>
            <button
              onClick={() => setActiveTab("story-studio")}
              style={{
                padding: "0.5rem 1.25rem",
                borderRadius: "0.75rem",
                border: "none",
                fontWeight: 600,
                fontSize: "0.95rem",
                cursor: "pointer",
                transition: "all 0.2s",
                backgroundColor: activeTab === "story-studio" ? "#6366F1" : "transparent",
                color: activeTab === "story-studio" ? "#FFFFFF" : "#9CA3AF"
              }}
            >
              ⚡ AI Kanca & Story Stüdyosu
            </button>
            <button
              onClick={() => setActiveTab("video-editor")}
              style={{
                padding: "0.5rem 1.25rem",
                borderRadius: "0.75rem",
                border: "none",
                fontWeight: 600,
                fontSize: "0.95rem",
                cursor: "pointer",
                transition: "all 0.2s",
                backgroundColor: activeTab === "video-editor" ? "#8B5CF6" : "transparent",
                color: activeTab === "video-editor" ? "#FFFFFF" : "#9CA3AF"
              }}
            >
              🎬 Ses Kontrollü Video Editörü
            </button>
          </div>
        </header>

        {/* SEKME 1: BRIEFS PANELI */}
        {activeTab === "briefs" && (
          <section>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: "1rem",
                marginBottom: "1.5rem"
              }}
            >
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                {(["all", "published", "assigned", "submitted", "approved"] as const).map((st) => (
                  <button
                    key={st}
                    onClick={() => setActiveFilter(st)}
                    style={{
                      padding: "0.45rem 1rem",
                      borderRadius: "0.5rem",
                      border: "1px solid",
                      borderColor: activeFilter === st ? "#6366F1" : "rgba(255, 255, 255, 0.1)",
                      backgroundColor: activeFilter === st ? "rgba(99, 102, 241, 0.2)" : "rgba(17, 24, 39, 0.5)",
                      color: activeFilter === st ? "#A5B4FC" : "#9CA3AF",
                      fontSize: "0.875rem",
                      fontWeight: 600,
                      cursor: "pointer"
                    }}
                  >
                    {st === "all" ? "Tüm Briefler" : getStatusBadge(st).label}
                  </button>
                ))}
              </div>

              <button
                onClick={() => setShowCreateModal(true)}
                style={{
                  padding: "0.6rem 1.25rem",
                  borderRadius: "0.5rem",
                  backgroundColor: "#6366F1",
                  color: "#FFFFFF",
                  border: "none",
                  fontWeight: 600,
                  fontSize: "0.9rem",
                  cursor: "pointer",
                  display: "flex",
                  alignItems: "center",
                  gap: "0.5rem"
                }}
              >
                <span>+</span> Yeni Brief Oluştur
              </button>
            </div>

            {filteredBriefs.length === 0 ? (
              <div
                data-testid="briefs-empty-state"
                style={{
                  textAlign: "center",
                  padding: "4rem 2rem",
                  backgroundColor: "rgba(17, 24, 39, 0.6)",
                  borderRadius: "1rem",
                  border: "1px dashed rgba(255, 255, 255, 0.15)"
                }}
              >
                <div style={{ fontSize: "2.5rem", marginBottom: "1rem" }}>📋</div>
                <h3 style={{ fontSize: "1.25rem", fontWeight: 700, margin: "0 0 0.5rem 0" }}>
                  Bu Kriterde Brief Bulunamadı
                </h3>
                <p style={{ color: "#9CA3AF", maxWidth: "400px", margin: "0 auto 1.5rem auto", fontSize: "0.95rem" }}>
                  Farklı bir durum filtresi seçebilir veya yeni bir kampanya briefi oluşturarak içerik üreticilerini davet edebilirsiniz.
                </p>
                <button
                  onClick={() => setShowCreateModal(true)}
                  style={{
                    padding: "0.5rem 1.25rem",
                    borderRadius: "0.5rem",
                    backgroundColor: "#6366F1",
                    color: "#FFFFFF",
                    border: "none",
                    fontWeight: 600,
                    cursor: "pointer"
                  }}
                >
                  İlk Briefinizi Oluşturun
                </button>
              </div>
            ) : (
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fill, minmax(350px, 1fr))",
                  gap: "1.5rem"
                }}
              >
                {filteredBriefs.map((brief) => {
                  const badge = getStatusBadge(brief.status);
                  return (
                    <article
                      key={brief.id}
                      data-testid={`brief-card-${brief.id}`}
                      style={{
                        backgroundColor: "rgba(17, 24, 39, 0.75)",
                        borderRadius: "1rem",
                        padding: "1.5rem",
                        border: "1px solid rgba(255, 255, 255, 0.08)",
                        display: "flex",
                        flexDirection: "column",
                        justifyContent: "space-between"
                      }}
                    >
                      <div>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                          <span
                            style={{
                              padding: "0.25rem 0.6rem",
                              borderRadius: "9999px",
                              backgroundColor: badge.bg,
                              color: badge.text,
                              fontSize: "0.75rem",
                              fontWeight: 700,
                              border: `1px solid ${badge.border}`
                            }}
                          >
                            {badge.label}
                          </span>
                          <span style={{ fontSize: "0.85rem", color: "#9CA3AF", textTransform: "uppercase" }}>
                            {brief.category}
                          </span>
                        </div>

                        <h3 style={{ fontSize: "1.15rem", fontWeight: 700, margin: "0 0 0.5rem 0" }}>
                          {brief.title}
                        </h3>
                        <p style={{ fontSize: "0.9rem", color: "#9CA3AF", lineHeight: 1.5, marginBottom: "1rem" }}>
                          {brief.description}
                        </p>

                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            fontSize: "0.875rem",
                            padding: "0.75rem 0",
                            borderTop: "1px solid rgba(255, 255, 255, 0.06)",
                            marginBottom: "0.75rem"
                          }}
                        >
                          <span style={{ color: "#9CA3AF" }}>Bütçe:</span>
                          <span style={{ fontWeight: 700, color: "#10B981" }}>
                            ₺{(brief.budgetCents / 100).toLocaleString("tr-TR")}
                          </span>
                        </div>
                      </div>

                      {brief.status === "submitted" && (
                        <div style={{ marginTop: "1rem", paddingTop: "0.75rem", borderTop: "1px solid rgba(255,255,255,0.06)" }}>
                          <div style={{ fontSize: "0.8rem", color: "#FBBF24", marginBottom: "0.5rem" }}>
                            İçerik teslim edildi. Onay bekliyor:
                          </div>
                          <button
                            data-testid={`approve-btn-${brief.id}`}
                            onClick={() => handleApprove(brief)}
                            style={{
                              width: "100%",
                              padding: "0.5rem",
                              borderRadius: "0.5rem",
                              backgroundColor: "#10B981",
                              color: "#FFFFFF",
                              border: "none",
                              fontWeight: 600,
                              cursor: "pointer"
                            }}
                          >
                            İçeriği Onayla & Ödemeyi Tamamla
                          </button>
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {/* SEKME 2: AI KANCA & STORY STÜDYOSU (SPEC 0003) */}
        {activeTab === "story-studio" && (
          <section data-testid="story-studio-section">
            <div
              style={{
                backgroundColor: "rgba(17, 24, 39, 0.75)",
                borderRadius: "1.25rem",
                padding: "2rem",
                border: "1px solid rgba(255, 255, 255, 0.08)",
                marginBottom: "2rem"
              }}
            >
              <h2 style={{ fontSize: "1.5rem", fontWeight: 700, marginBottom: "0.5rem" }}>
                Viral Dikey Kanca & Hikaye Oluşturucu
              </h2>
              <p style={{ color: "#9CA3AF", fontSize: "0.95rem", marginBottom: "1.5rem" }}>
                Hedef sektörünüzü ve kanca türünüzü seçin; yapay zeka 15-60 saniyelik 9:16 sahne çekim planını hazırlasın.
              </p>

              <form onSubmit={handleGenerateStory}>
                <div style={{ marginBottom: "1.25rem" }}>
                  <label style={{ display: "block", fontSize: "0.875rem", fontWeight: 600, color: "#D1D5DB", marginBottom: "0.5rem" }}>
                    Sektör / Niş:
                  </label>
                  <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                    {(["saas", "ecommerce", "fitness", "realestate", "general"] as const).map((n) => (
                      <button
                        type="button"
                        key={n}
                        onClick={() => setStoryNiche(n)}
                        style={{
                          padding: "0.5rem 1rem",
                          borderRadius: "0.5rem",
                          border: "1px solid",
                          borderColor: storyNiche === n ? "#6366F1" : "rgba(255, 255, 255, 0.1)",
                          backgroundColor: storyNiche === n ? "rgba(99, 102, 241, 0.25)" : "rgba(31, 41, 55, 0.5)",
                          color: storyNiche === n ? "#FFFFFF" : "#9CA3AF",
                          fontWeight: 600,
                          cursor: "pointer",
                          textTransform: "capitalize"
                        }}
                      >
                        {n}
                      </button>
                    ))}
                  </div>
                </div>

                <div style={{ marginBottom: "1.25rem" }}>
                  <label style={{ display: "block", fontSize: "0.875rem", fontWeight: 600, color: "#D1D5DB", marginBottom: "0.5rem" }}>
                    Kanca (Hook) Tonu:
                  </label>
                  <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                    {(["pain_point", "curiosity", "statistic", "controversial", "story"] as const).map((h) => (
                      <button
                        type="button"
                        key={h}
                        onClick={() => setStoryHookType(h)}
                        style={{
                          padding: "0.5rem 1rem",
                          borderRadius: "0.5rem",
                          border: "1px solid",
                          borderColor: storyHookType === h ? "#EC4899" : "rgba(255, 255, 255, 0.1)",
                          backgroundColor: storyHookType === h ? "rgba(236, 72, 153, 0.25)" : "rgba(31, 41, 55, 0.5)",
                          color: storyHookType === h ? "#FFFFFF" : "#9CA3AF",
                          fontWeight: 600,
                          cursor: "pointer"
                        }}
                      >
                        {h.replace("_", " ")}
                      </button>
                    ))}
                  </div>
                </div>

                <div style={{ marginBottom: "1.5rem" }}>
                  <label style={{ display: "block", fontSize: "0.875rem", fontWeight: 600, color: "#D1D5DB", marginBottom: "0.5rem" }}>
                    Odak Konusu (İsteğe Bağlı, max 300 karakter):
                  </label>
                  <input
                    type="text"
                    maxLength={300}
                    value={storyTopic}
                    onChange={(e) => setStoryTopic(e.target.value)}
                    placeholder="Örn. Yeni yapay zeka video editörü lansmanı"
                    style={{
                      width: "100%",
                      padding: "0.75rem 1rem",
                      borderRadius: "0.5rem",
                      backgroundColor: "rgba(15, 23, 42, 0.6)",
                      border: "1px solid rgba(255, 255, 255, 0.12)",
                      color: "#FFFFFF",
                      fontSize: "0.95rem"
                    }}
                  />
                </div>

                {storyError && (
                  <div
                    data-testid="story-error-card"
                    style={{
                      padding: "0.75rem 1rem",
                      borderRadius: "0.5rem",
                      backgroundColor: "rgba(239, 68, 68, 0.15)",
                      color: "#F87171",
                      marginBottom: "1rem",
                      border: "1px solid rgba(239, 68, 68, 0.3)",
                      fontSize: "0.875rem"
                    }}
                  >
                    ⚠️ {storyError}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={storyState === "loading"}
                  style={{
                    padding: "0.75rem 1.75rem",
                    borderRadius: "0.5rem",
                    backgroundColor: storyState === "loading" ? "#4B5563" : "#6366F1",
                    color: "#FFFFFF",
                    border: "none",
                    fontWeight: 700,
                    fontSize: "1rem",
                    cursor: storyState === "loading" ? "not-allowed" : "pointer"
                  }}
                >
                  {storyState === "loading" ? "AI Kurgu Hazırlanıyor..." : "⚡ AI Hikaye & Kanca Üret"}
                </button>
              </form>
            </div>

            {storyState === "empty" && (
              <div
                data-testid="story-empty-state"
                style={{
                  textAlign: "center",
                  padding: "3rem",
                  backgroundColor: "rgba(17, 24, 39, 0.4)",
                  borderRadius: "1rem",
                  border: "1px dashed rgba(255, 255, 255, 0.1)"
                }}
              >
                <div style={{ fontSize: "2rem", marginBottom: "0.5rem" }}>💡</div>
                <h3 style={{ fontSize: "1.1rem", fontWeight: 600, color: "#E5E7EB" }}>
                  Henüz bir senaryo üretilmedi
                </h3>
                <p style={{ color: "#9CA3AF", fontSize: "0.9rem" }}>
                  Yukarıdaki seçenekleri belirleyip butona basarak viral video planınızı anında alın.
                </p>
              </div>
            )}

            {storyState === "loading" && (
              <div
                data-testid="story-loading-skeleton"
                style={{
                  padding: "2rem",
                  backgroundColor: "rgba(17, 24, 39, 0.6)",
                  borderRadius: "1rem",
                  border: "1px solid rgba(255, 255, 255, 0.08)"
                }}
              >
                <div style={{ height: "24px", width: "60%", backgroundColor: "rgba(255, 255, 255, 0.1)", borderRadius: "4px", marginBottom: "1.5rem" }} />
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "1rem" }}>
                  {[1, 2, 3, 4].map((i) => (
                    <div key={i} style={{ height: "120px", backgroundColor: "rgba(255, 255, 255, 0.05)", borderRadius: "8px" }} />
                  ))}
                </div>
              </div>
            )}

            {storyState === "success" && generatedStory && (
              <div
                data-testid="generated-story-card"
                style={{
                  backgroundColor: "rgba(17, 24, 39, 0.8)",
                  borderRadius: "1.25rem",
                  padding: "2rem",
                  border: "1px solid rgba(99, 102, 241, 0.3)"
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "1.5rem", flexWrap: "wrap", gap: "1rem" }}>
                  <div>
                    <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.5rem" }}>
                      <span style={{ padding: "0.2rem 0.6rem", borderRadius: "9999px", backgroundColor: "rgba(99, 102, 241, 0.2)", color: "#A5B4FC", fontSize: "0.75rem", fontWeight: 700 }}>
                        {generatedStory.niche.toUpperCase()}
                      </span>
                      <span style={{ padding: "0.2rem 0.6rem", borderRadius: "9999px", backgroundColor: "rgba(236, 72, 153, 0.2)", color: "#F472B6", fontSize: "0.75rem", fontWeight: 700 }}>
                        {generatedStory.hookType.replace("_", " ")}
                      </span>
                      <span style={{ padding: "0.2rem 0.6rem", borderRadius: "9999px", backgroundColor: "rgba(16, 185, 129, 0.2)", color: "#34D399", fontSize: "0.75rem", fontWeight: 700 }}>
                        ⏱ {generatedStory.estimatedDurationSeconds}s
                      </span>
                    </div>
                    <h3 style={{ fontSize: "1.35rem", fontWeight: 800, color: "#FFFFFF", margin: 0 }}>
                      "{generatedStory.hookText}"
                    </h3>
                  </div>

                  <button
                    onClick={handleCopyScript}
                    style={{
                      padding: "0.5rem 1rem",
                      borderRadius: "0.5rem",
                      backgroundColor: copyFeedback ? "#10B981" : "rgba(255, 255, 255, 0.1)",
                      color: "#FFFFFF",
                      border: "none",
                      fontWeight: 600,
                      fontSize: "0.85rem",
                      cursor: "pointer"
                    }}
                  >
                    {copyFeedback ? "✓ Kopyalandı!" : "📋 Senaryoyu Kopyala"}
                  </button>
                </div>

                <h4 style={{ fontSize: "1rem", fontWeight: 700, color: "#D1D5DB", marginBottom: "0.75rem" }}>
                  9:16 Video Çekim & Kurgu Planı:
                </h4>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "1rem", marginBottom: "1.5rem" }}>
                  {generatedStory.scenes.map((s) => (
                    <div
                      key={s.sceneNumber}
                      style={{
                        backgroundColor: "rgba(31, 41, 55, 0.5)",
                        padding: "1rem",
                        borderRadius: "0.75rem",
                        border: "1px solid rgba(255, 255, 255, 0.05)"
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75rem", color: "#818CF8", fontWeight: 700, marginBottom: "0.35rem" }}>
                        <span>SAHNE {s.sceneNumber}</span>
                        <span>{s.durationSeconds} saniye</span>
                      </div>
                      <p style={{ fontSize: "0.85rem", color: "#F3F4F6", lineHeight: 1.4, marginBottom: "0.5rem" }}>
                        "{s.spokenText}"
                      </p>
                      <div style={{ fontSize: "0.75rem", color: "#9CA3AF", backgroundColor: "rgba(0,0,0,0.25)", padding: "0.4rem", borderRadius: "4px" }}>
                        🎬 <strong>Görsel / B-roll:</strong> {s.visualCue}
                      </div>
                    </div>
                  ))}
                </div>

                <div
                  style={{
                    padding: "0.75rem 1rem",
                    backgroundColor: "rgba(99, 102, 241, 0.1)",
                    borderRadius: "0.5rem",
                    border: "1px solid rgba(99, 102, 241, 0.25)",
                    fontSize: "0.875rem",
                    color: "#A5B4FC"
                  }}
                >
                  📢 <strong>CTA (Eyleme Çağrı):</strong> {generatedStory.callToAction}
                </div>
              </div>
            )}
          </section>
        )}

        {/* SEKME 3: SES KONTROLLÜ AI VİDEO EDİTÖRÜ (SPEC 0004) */}
        {activeTab === "video-editor" && (
          <section data-testid="video-editor-section">
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(300px, 360px) 1fr",
                gap: "2rem",
                marginBottom: "2rem"
              }}
            >
              {/* Sol: 9:16 Dikey Önizleme Oynatıcısı */}
              <div
                style={{
                  backgroundColor: "#030712",
                  borderRadius: "1.25rem",
                  border: "1px solid rgba(255, 255, 255, 0.1)",
                  padding: "1.25rem",
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  justifyContent: "space-between",
                  minHeight: "520px",
                  position: "relative",
                  overflow: "hidden"
                }}
              >
                <div style={{ width: "100%", display: "flex", justifyContent: "space-between", fontSize: "0.8rem", color: "#9CA3AF" }}>
                  <span>9:16 Reels / Shorts</span>
                  <span style={{ color: "#34D399" }}>● 1080x1920</span>
                </div>

                {/* Önizleme Ortası / Mock Video Katmanı */}
                <div
                  style={{
                    textAlign: "center",
                    padding: "2rem 1rem",
                    width: "100%"
                  }}
                >
                  <div style={{ fontSize: "3rem", marginBottom: "1rem" }}>🎬</div>
                  <div style={{ fontSize: "1.1rem", fontWeight: 700, color: "#FFFFFF", marginBottom: "0.5rem" }}>
                    Önizleme Akışı
                  </div>
                  <div style={{ fontSize: "0.85rem", color: "#9CA3AF" }}>
                    Toplam Süre: {(timeline.totalDurationMs / 1000).toFixed(1)} sn
                  </div>

                  {/* Aktif Altyazı Bindirmesi */}
                  {timeline.operations.some((o) => o.type === "caption") && (
                    <div
                      style={{
                        marginTop: "1.5rem",
                        padding: "0.5rem 1rem",
                        backgroundColor: "rgba(6, 182, 212, 0.3)",
                        border: "1px solid #06B6D4",
                        borderRadius: "0.5rem",
                        color: "#E0F2FE",
                        fontSize: "0.9rem",
                        fontWeight: 700
                      }}
                    >
                      💬 "Viral Kanca: Bu Fırsatı Kaçırma!"
                    </div>
                  )}

                  {/* B-roll Bindirmesi */}
                  {timeline.operations.some((o) => o.type === "b_roll") && (
                    <div
                      style={{
                        marginTop: "0.5rem",
                        padding: "0.4rem 0.8rem",
                        backgroundColor: "rgba(16, 185, 129, 0.2)",
                        border: "1px solid #10B981",
                        borderRadius: "0.5rem",
                        color: "#D1FAE5",
                        fontSize: "0.8rem",
                        fontWeight: 600
                      }}
                    >
                      🎥 B-Roll: SaaS Dashboard
                    </div>
                  )}
                </div>

                {/* Oynatıcı Kontrolleri */}
                <div
                  style={{
                    width: "100%",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    paddingTop: "1rem",
                    borderTop: "1px solid rgba(255, 255, 255, 0.1)"
                  }}
                >
                  <span style={{ fontSize: "0.85rem", color: "#818CF8", fontWeight: 700 }}>
                    ▶ 00:04.250 / 00:30.000
                  </span>
                  <span style={{ fontSize: "0.75rem", color: "#6B7280" }}>
                    {timeline.operations.length} İşlem Aktif
                  </span>
                </div>
              </div>

              {/* Sağ: Sesli Komut & Stüdyo Kontrolü */}
              <div
                style={{
                  backgroundColor: "rgba(17, 24, 39, 0.75)",
                  borderRadius: "1.25rem",
                  padding: "1.5rem",
                  border: "1px solid rgba(255, 255, 255, 0.08)",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between"
                }}
              >
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
                    <h2 style={{ fontSize: "1.35rem", fontWeight: 800, margin: 0, color: "#FFFFFF" }}>
                      🎙️ Sesli Kurgu Kontrol Merkezi
                    </h2>
                    <div style={{ display: "flex", gap: "0.5rem" }}>
                      <button
                        onClick={handleUndo}
                        disabled={timeline.operations.length === 0}
                        style={{
                          padding: "0.4rem 0.8rem",
                          borderRadius: "0.5rem",
                          backgroundColor: timeline.operations.length === 0 ? "rgba(255,255,255,0.05)" : "rgba(99, 102, 241, 0.2)",
                          color: timeline.operations.length === 0 ? "#6B7280" : "#A5B4FC",
                          border: "1px solid rgba(255, 255, 255, 0.1)",
                          cursor: timeline.operations.length === 0 ? "not-allowed" : "pointer",
                          fontWeight: 600,
                          fontSize: "0.85rem"
                        }}
                      >
                        ↩ Geri Al (Undo)
                      </button>
                      <button
                        onClick={handleRedo}
                        disabled={timeline.redoStack.length === 0}
                        style={{
                          padding: "0.4rem 0.8rem",
                          borderRadius: "0.5rem",
                          backgroundColor: timeline.redoStack.length === 0 ? "rgba(255,255,255,0.05)" : "rgba(99, 102, 241, 0.2)",
                          color: timeline.redoStack.length === 0 ? "#6B7280" : "#A5B4FC",
                          border: "1px solid rgba(255, 255, 255, 0.1)",
                          cursor: timeline.redoStack.length === 0 ? "not-allowed" : "pointer",
                          fontWeight: 600,
                          fontSize: "0.85rem"
                        }}
                      >
                        ↪ Yinele (Redo)
                      </button>
                    </div>
                  </div>

                  <p style={{ color: "#9CA3AF", fontSize: "0.9rem", marginBottom: "1.25rem" }}>
                    Doğal dildeki sesli komutlarınızı yazın veya örnek komutlara tıklayarak zaman çizelgesine anında TimelineOp ekleyin.
                  </p>

                  {/* Hızlı Komut Butonları */}
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginBottom: "1.25rem" }}>
                    {[
                      "İlk 3 saniyedeki sessizliği at",
                      "Altyazı ekle: 'Viral Fırsat'",
                      "Arkaya SaaS b-roll videosu ekle",
                      "Hızı 1.25x yap"
                    ].map((cmd) => (
                      <button
                        key={cmd}
                        onClick={() => handleExecuteVoiceCommand(cmd)}
                        style={{
                          padding: "0.4rem 0.8rem",
                          borderRadius: "9999px",
                          backgroundColor: "rgba(139, 92, 246, 0.15)",
                          border: "1px solid rgba(139, 92, 246, 0.3)",
                          color: "#C4B5FD",
                          fontSize: "0.8rem",
                          fontWeight: 600,
                          cursor: "pointer"
                        }}
                      >
                        🎤 {cmd}
                      </button>
                    ))}
                  </div>

                  {/* Sesli Komut Giriş Alanı */}
                  <div style={{ display: "flex", gap: "0.5rem", marginBottom: "1rem" }}>
                    <input
                      type="text"
                      value={voiceInput}
                      onChange={(e) => setVoiceInput(e.target.value)}
                      placeholder="Örn. 'İlk 3 saniyeyi kes' veya 'Altyazı ekle'..."
                      style={{
                        flex: 1,
                        padding: "0.75rem 1rem",
                        borderRadius: "0.5rem",
                        backgroundColor: "rgba(15, 23, 42, 0.6)",
                        border: "1px solid rgba(255, 255, 255, 0.12)",
                        color: "#FFFFFF",
                        fontSize: "0.95rem"
                      }}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          handleExecuteVoiceCommand(voiceInput);
                        }
                      }}
                    />
                    <button
                      onClick={() => handleExecuteVoiceCommand(voiceInput)}
                      disabled={editorState === "processing"}
                      style={{
                        padding: "0.75rem 1.25rem",
                        borderRadius: "0.5rem",
                        backgroundColor: "#8B5CF6",
                        color: "#FFFFFF",
                        border: "none",
                        fontWeight: 700,
                        cursor: editorState === "processing" ? "not-allowed" : "pointer"
                      }}
                    >
                      {editorState === "processing" ? "İşleniyor..." : "Komutu İşle"}
                    </button>
                  </div>

                  {editorError && (
                    <div
                      data-testid="editor-error-alert"
                      style={{
                        padding: "0.75rem 1rem",
                        borderRadius: "0.5rem",
                        backgroundColor: "rgba(239, 68, 68, 0.15)",
                        color: "#F87171",
                        marginBottom: "1rem",
                        border: "1px solid rgba(239, 68, 68, 0.3)",
                        fontSize: "0.875rem"
                      }}
                    >
                      ⚠️ {editorError}
                    </div>
                  )}
                </div>

                {/* Alt Eylemler & Export */}
                <div style={{ paddingTop: "1rem", borderTop: "1px solid rgba(255, 255, 255, 0.08)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div style={{ fontSize: "0.85rem", color: "#9CA3AF" }}>
                    ⏱ Timeout: 10 dk (BR-3) · 🔒 Presigned: 1 saat (BR-4)
                  </div>
                  <button
                    onClick={handleExport}
                    disabled={editorState === "rendering"}
                    style={{
                      padding: "0.6rem 1.25rem",
                      borderRadius: "0.5rem",
                      backgroundColor: "#10B981",
                      color: "#FFFFFF",
                      border: "none",
                      fontWeight: 700,
                      cursor: editorState === "rendering" ? "not-allowed" : "pointer"
                    }}
                  >
                    {editorState === "rendering" ? "Render Alınıyor..." : "🚀 Render & Export Al"}
                  </button>
                </div>
              </div>
            </div>

            {/* Alt Bölüm: Çok Kanallı Zaman Çizelgesi (Multi-track Timeline) */}
            <div
              style={{
                backgroundColor: "rgba(17, 24, 39, 0.85)",
                borderRadius: "1.25rem",
                padding: "1.5rem",
                border: "1px solid rgba(255, 255, 255, 0.08)"
              }}
            >
              <h3 style={{ fontSize: "1.1rem", fontWeight: 700, color: "#E5E7EB", marginBottom: "1rem" }}>
                Zaman Çizelgesi Kanalları (Timeline Tracks):
              </h3>

              {timeline.operations.length === 0 ? (
                <div
                  data-testid="timeline-empty-state"
                  style={{
                    padding: "2rem",
                    textAlign: "center",
                    backgroundColor: "rgba(0,0,0,0.2)",
                    borderRadius: "0.75rem",
                    border: "1px dashed rgba(255,255,255,0.1)",
                    color: "#9CA3AF"
                  }}
                >
                  Henüz bir kurgu işlemi uygulanmadı. Sesli komut vererek başlayın.
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                  {timeline.operations.map((op, idx) => {
                    const badge = getOpBadge(op.type);
                    return (
                      <div
                        key={op.id}
                        data-testid={`timeline-op-${op.id}`}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          padding: "0.75rem 1rem",
                          backgroundColor: badge.bg,
                          border: `1px solid ${badge.border}`,
                          borderRadius: "0.75rem"
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
                          <span style={{ fontSize: "0.8rem", color: "#9CA3AF", fontWeight: 700 }}>
                            #{idx + 1}
                          </span>
                          <span style={{ fontWeight: 700, color: badge.text, fontSize: "0.9rem" }}>
                            {badge.label}
                          </span>
                          <span style={{ fontSize: "0.85rem", color: "#F3F4F6" }}>
                            {op.params?.text
                              ? `Metin: "${op.params.text}"`
                              : op.params?.speedFactor
                                ? `Hız: ${op.params.speedFactor}x`
                                : op.params?.action || "İşlem"}
                          </span>
                        </div>

                        <div style={{ fontSize: "0.8rem", color: "#9CA3AF" }}>
                          {(op.startTimeMs / 1000).toFixed(1)}s ➔ {(op.endTimeMs / 1000).toFixed(1)}s (
                          {((op.endTimeMs - op.startTimeMs) / 1000).toFixed(1)}s)
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {renderJob && (
                <div
                  data-testid="render-job-banner"
                  style={{
                    marginTop: "1.5rem",
                    padding: "1rem",
                    backgroundColor: "rgba(16, 185, 129, 0.15)",
                    border: "1px solid #10B981",
                    borderRadius: "0.75rem",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center"
                  }}
                >
                  <div>
                    <span style={{ color: "#34D399", fontWeight: 700 }}>✓ Render Tamamlandı!</span>
                    <span style={{ marginLeft: "0.5rem", fontSize: "0.85rem", color: "#9CA3AF" }}>
                      Key: {renderJob.outputMediaKey} (1 saat geçerli)
                    </span>
                  </div>
                  <a
                    href={renderJob.presignedUrl}
                    target="_blank"
                    rel="noreferrer"
                    style={{
                      padding: "0.4rem 0.8rem",
                      borderRadius: "0.5rem",
                      backgroundColor: "#10B981",
                      color: "#FFFFFF",
                      fontSize: "0.85rem",
                      fontWeight: 600,
                      textDecoration: "none"
                    }}
                  >
                    İndir (MP4)
                  </a>
                </div>
              )}
            </div>
          </section>
        )}
      </div>

      {/* Modal - Yeni Brief Oluşturma */}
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
            zIndex: 50
          }}
        >
          <div
            style={{
              backgroundColor: "#111827",
              border: "1px solid rgba(255, 255, 255, 0.1)",
              borderRadius: "1rem",
              padding: "2rem",
              width: "100%",
              maxWidth: "500px"
            }}
          >
            <h2 style={{ fontSize: "1.25rem", fontWeight: 700, margin: "0 0 1rem 0" }}>Yeni Kampanya Briefi</h2>
            {formError && (
              <div style={{ padding: "0.5rem", backgroundColor: "rgba(239, 68, 68, 0.2)", color: "#F87171", borderRadius: "0.5rem", marginBottom: "1rem", fontSize: "0.875rem" }}>
                {formError}
              </div>
            )}
            <form onSubmit={handleCreateBrief}>
              <div style={{ marginBottom: "1rem" }}>
                <label style={{ display: "block", fontSize: "0.875rem", marginBottom: "0.25rem", color: "#9CA3AF" }}>Başlık</label>
                <input
                  type="text"
                  required
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  style={{ width: "100%", padding: "0.5rem", borderRadius: "0.375rem", backgroundColor: "#1F2937", border: "1px solid #374151", color: "#FFF" }}
                />
              </div>
              <div style={{ marginBottom: "1rem" }}>
                <label style={{ display: "block", fontSize: "0.875rem", marginBottom: "0.25rem", color: "#9CA3AF" }}>Bütçe (TL)</label>
                <input
                  type="number"
                  required
                  min="1"
                  value={newBudget}
                  onChange={(e) => setNewBudget(e.target.value)}
                  style={{ width: "100%", padding: "0.5rem", borderRadius: "0.375rem", backgroundColor: "#1F2937", border: "1px solid #374151", color: "#FFF" }}
                />
              </div>
              <div style={{ marginBottom: "1.5rem" }}>
                <label style={{ display: "block", fontSize: "0.875rem", marginBottom: "0.25rem", color: "#9CA3AF" }}>Açıklama</label>
                <textarea
                  required
                  value={newDescription}
                  onChange={(e) => setNewDescription(e.target.value)}
                  rows={3}
                  style={{ width: "100%", padding: "0.5rem", borderRadius: "0.375rem", backgroundColor: "#1F2937", border: "1px solid #374151", color: "#FFF" }}
                />
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  style={{ padding: "0.5rem 1rem", borderRadius: "0.375rem", backgroundColor: "transparent", border: "1px solid #4B5563", color: "#9CA3AF", cursor: "pointer" }}
                >
                  İptal
                </button>
                <button
                  type="submit"
                  style={{ padding: "0.5rem 1rem", borderRadius: "0.375rem", backgroundColor: "#6366F1", border: "none", color: "#FFF", fontWeight: 600, cursor: "pointer" }}
                >
                  Yayınla
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Alt Bilgi */}
      <footer
        style={{
          marginTop: "3rem",
          paddingTop: "1.5rem",
          borderTop: "1px solid rgba(255, 255, 255, 0.08)",
          textAlign: "center",
          color: "#6B7280",
          fontSize: "0.875rem"
        }}
      >
        BDM Media Platformu — Creator x Brand İş Birliği, AI Story & Ses Kontrollü Video Editörü
      </footer>
    </main>
    </div>
  );
}
