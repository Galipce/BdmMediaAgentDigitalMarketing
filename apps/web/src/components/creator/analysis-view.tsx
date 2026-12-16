"use client";

import React from "react";
import { CREATOR_ANALYSIS_DAILY_LIMIT, POST_TYPE_LABELS, type CreatorAnalysis } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { busyButton, primaryButton, secondaryButton, ui } from "../ui";
import { alertBox, ERROR_TONE, NOTE_TONE, WARN_TONE } from "./instagram-connection";

/* Spec 0018 R-6–R-12: the creator analysis (designs `CxmAnalysis`, `CxmAnalysisStates`, `CxmPhone`).
   Every number comes from the panel (R-9); the texts are the model's, shown as plain text. */

const COMPACT = new Intl.NumberFormat("tr-TR", { notation: "compact", maximumFractionDigits: 1 });
const WHOLE = new Intl.NumberFormat("tr-TR");
const DAY = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", year: "numeric" });
const DAY_SHORT = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short" });

/** `unknown`: the answer was lost on the way (A-5); the server may have finished, so nothing is said
    about the previous analysis or the day's rights */
export type AnalysisError = { code: string; message: string; unknown?: boolean };

interface AnalysisViewProps {
  analysis: CreatorAnalysis | null;
  remaining: number;
  running: boolean;
  writer: boolean;
  starting: boolean;
  error: AnalysisError | null;
  onStart: () => void;
  /** spec 0020: the categories section with brand discovery in place of the plain category chips */
  categoriesSlot?: React.ReactNode;
}

const RETRYABLE = new Set(["AI_TIMEOUT", "AI_UNAVAILABLE", "AI_BAD_OUTPUT", "AI_REFUSED", "ANALYSIS_TIMEOUT", "INSTAGRAM_BUSY", "OFFLINE", "BAD_RESPONSE", "INTERNAL_ERROR"]);

const section: React.CSSProperties = {
  padding: "18px 20px",
  borderRadius: 14,
  background: ui.surface,
  border: `1px solid ${ui.border}`,
  display: "flex",
  flexDirection: "column",
  gap: 10,
  minWidth: 0,
};
const h3: React.CSSProperties = { margin: 0, fontSize: 17, fontWeight: 700 };
const body: React.CSSProperties = { margin: 0, fontSize: 15, lineHeight: 1.55, color: "#D1D5DB" };
const chip = (filled: boolean): React.CSSProperties => ({
  padding: "5px 12px",
  borderRadius: 999,
  background: filled ? "#1E1B4B" : "transparent",
  border: filled ? "none" : `1px solid ${ui.inputBorder}`,
  color: filled ? "#E0E7FF" : "#E5E7EB",
  fontSize: 13,
  fontWeight: 600,
});

function Note({ title, children, tone = NOTE_TONE }: { title: string; children: React.ReactNode; tone?: readonly [string, string, string] }) {
  return (
    <div role="note" style={alertBox(...tone)}>
      <span><strong style={{ color: tone === NOTE_TONE ? ui.text : undefined }}>{title}</strong> {children}</span>
    </div>
  );
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <li style={{ padding: 14, borderRadius: 12, background: ui.surface, border: `1px solid ${ui.border}`, display: "flex", flexDirection: "column", gap: 4 }}>
      <span style={{ fontSize: 12, color: ui.muted }}>{label}</span>
      <span style={{ fontSize: 22, fontWeight: 700 }}>{value}</span>
    </li>
  );
}

function shares(list: { label: string; percent: number }[]): string {
  return list.map((s) => `${s.label} %${WHOLE.format(Math.round(s.percent))}`).join(" · ");
}

export function AnalysisView({ analysis, remaining, running, writer, starting, error, onStart, categoriesSlot }: AnalysisViewProps) {
  const limitReached = remaining <= 0;
  const busy = starting || running;
  const canStart = writer && !busy && !limitReached;
  const startLabel = analysis ? "Analizi yenile" : "Analizi başlat";
  const startButton = (
    <button
      type="button"
      onClick={onStart}
      disabled={!canStart}
      aria-busy={starting}
      style={analysis ? { ...secondaryButton, border: `1px solid ${canStart ? "#6366F1" : ui.inputBorder}`, color: canStart ? "#E0E7FF" : ui.muted } : starting ? busyButton : primaryButton}
    >
      {startLabel}
    </button>
  );
  const remainingText = `Bugün kalan: ${remaining} / ${CREATOR_ANALYSIS_DAILY_LIMIT}${analysis ? "" : " analiz"}`;

  return (
    <div data-testid="creator-analysis" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* always present, so screen readers announce what is written into it (B-043 lesson) */}
      <div role="status" data-testid="analysis-live" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {starting && (
          <div style={{ ...alertBox(...NOTE_TONE) }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 12 }}>
              <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#A5B4FC" strokeWidth="2"><circle cx="12" cy="12" r="9" strokeOpacity="0.3" /><path d="M21 12a9 9 0 0 0-9-9" /></svg>
              <span><strong style={{ color: ui.text }}>Analiz hazırlanıyor.</strong> Instagram'dan veriler okunuyor; en fazla 90 saniye sürer.</span>
            </span>
          </div>
        )}
        {!starting && running && (
          <div style={alertBox(...NOTE_TONE)}>
            <span><strong style={{ color: ui.text }}>Bu şirkette bir analiz zaten hazırlanıyor.</strong> Bitince sonuç burada görünür.</span>
          </div>
        )}
        {!starting && limitReached && writer && (
          <div style={alertBox(...WARN_TONE)}>
            <span><strong>Bugünkü {CREATOR_ANALYSIS_DAILY_LIMIT} analiz hakkı doldu.</strong> Haklar gece 00:00'da (Türkiye saati) yenilenir.</span>
          </div>
        )}
      </div>
      <div role="alert" data-testid="analysis-alert">
        {error && error.code !== "ANALYSIS_LIMIT" && error.code !== "ANALYSIS_RUNNING" && (
          <div style={alertBox(...ERROR_TONE)}>
            <span>
              <strong>Analiz hazırlanamadı.</strong> {error.message}
              {error.unknown ? null : analysis ? ` Önceki analiz (${DAY.format(new Date(analysis.generatedAt))}) yerinde; hak düşmedi.` : " Hak düşmedi."}
            </span>
            {writer && RETRYABLE.has(error.code) && !limitReached && (
              <button type="button" onClick={onStart} disabled={busy} style={{ ...secondaryButton, flex: "none" }}>Tekrar dene</button>
            )}
          </div>
        )}
      </div>

      {!analysis && !starting && (
        <section aria-labelledby="ca-title" style={{ padding: "28px 24px", borderRadius: 16, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 10 }}>
          <h2 id="ca-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Henüz creator analizi yok</h2>
          {writer ? (
            <>
              <p style={{ margin: 0, maxWidth: 500, fontSize: 15, lineHeight: 1.5, color: ui.muted }}>
                AI son 50 gönderiyi ve son 30 günün istatistiklerini okuyup niş, ton, güçlü formatlar, kitle ve en iyi gönderileri çıkarır. Ham veriler panelde saklanmaz.
              </p>
              {startButton}
              <span style={{ fontSize: 13, color: ui.muted }}>{remainingText}</span>
            </>
          ) : (
            <p style={{ margin: 0, fontSize: 15, color: ui.muted }}>Analizi bu şirketin Editörleri ve Yöneticileri başlatır.</p>
          )}
        </section>
      )}

      {analysis && (
        <>
          <section aria-labelledby="an-title" style={{ ...section, flexDirection: "row", flexWrap: "wrap", alignItems: "flex-start", justifyContent: "space-between", gap: 16, padding: 20, borderRadius: 16 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 0 }}>
              <h2 id="an-title" style={{ margin: 0, fontSize: 22, fontWeight: 700 }}>Creator analizi</h2>
              <p style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>
                {analysis.generatedBy ?? ""} · {formatDateTime(analysis.generatedAt)}
                <br />
                Son {analysis.stats.postsAnalyzed} gönderi ({DAY_SHORT.format(new Date(analysis.periodStart))} – {DAY.format(new Date(analysis.periodEnd))}) · istatistikler son 30 gün
              </p>
            </div>
            {writer && (
              <div style={{ flex: "none", display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 6 }}>
                {startButton}
                <span style={{ fontSize: 13, color: ui.muted }}>{remainingText}</span>
              </div>
            )}
          </section>

          <ul aria-label="Özet sayılar" className="cxm-tiles" style={{ margin: 0, padding: 0, listStyle: "none", display: "grid", gap: 12 }}>
            <Tile label="Takipçi" value={COMPACT.format(analysis.stats.followers)} />
            <Tile label="Analiz edilen gönderi" value={WHOLE.format(analysis.stats.postsAnalyzed)} />
            <Tile label="30 günlük erişim" value={analysis.stats.reach30d === null ? "—" : COMPACT.format(analysis.stats.reach30d)} />
            <Tile label="Ort. etkileşim / gönderi" value={WHOLE.format(analysis.stats.avgEngagement)} />
          </ul>

          {analysis.captionsMissing && (
            <Note title="Gönderi açıklamaları Instagram'dan okunamadı;">analiz biyografi, türler ve sayılarla sınırlı.</Note>
          )}
          {analysis.fewPosts && (
            <Note title="Az gönderi, analiz sınırlı.">Hesapta {analysis.stats.postsAnalyzed} gönderi bulundu; daha çok gönderiyle analiz güçlenir.</Note>
          )}
          {analysis.audience === null && (
            <Note title="Kitle bölümü yok.">Takipçi sayısı 100'ün altında olduğu ya da Instagram vermediği için kitle dağılımı yok.</Note>
          )}

          <section aria-labelledby="an-nis" style={section}>
            <h3 id="an-nis" style={h3}>Niş ve ana konular</h3>
            <p style={body}>{analysis.text.niche}</p>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {analysis.text.topics.map((t) => <span key={t} style={chip(true)}>{t}</span>)}
            </div>
          </section>

          <section aria-labelledby="an-ton" style={section}>
            <h3 id="an-ton" style={h3}>Ton ve dil</h3>
            <p style={body}>{analysis.text.tone}</p>
          </section>

          <section aria-labelledby="an-fmt" style={section}>
            <h3 id="an-fmt" style={h3}>Güçlü formatlar</h3>
            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
                <thead>
                  <tr style={{ color: ui.muted, textAlign: "left" }}>
                    <th scope="col" style={{ padding: "6px 0", fontWeight: 600 }}>Tür</th>
                    <th scope="col" style={{ padding: "6px 0", fontWeight: 600 }}>Gönderi</th>
                    <th scope="col" style={{ padding: "6px 0", fontWeight: 600 }}>Ort. etkileşim</th>
                  </tr>
                </thead>
                <tbody>
                  {analysis.stats.formats.map((f) => (
                    <tr key={f.type} style={{ borderTop: `1px solid ${ui.border}` }}>
                      <th scope="row" style={{ padding: "10px 0", textAlign: "left", fontWeight: 600 }}>{POST_TYPE_LABELS[f.type]}</th>
                      <td>{WHOLE.format(f.posts)}</td>
                      <td>{WHOLE.format(f.avgEngagement)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>Sayıları panel hesaplar; etkileşim = beğeni + yorum.</p>
          </section>

          {analysis.audience && (
            <section aria-labelledby="an-kit" style={section}>
              <h3 id="an-kit" style={h3}>Kitle özeti</h3>
              {analysis.text.audience && <p style={body}>{analysis.text.audience}</p>}
              <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "96px minmax(0, 1fr)", rowGap: 8, columnGap: 12, fontSize: 14 }}>
                <dt style={{ color: ui.muted }}>Yaş</dt><dd style={{ margin: 0 }}>{shares(analysis.audience.age)}</dd>
                <dt style={{ color: ui.muted }}>Cinsiyet</dt><dd style={{ margin: 0 }}>{shares(analysis.audience.gender)}</dd>
                <dt style={{ color: ui.muted }}>Ülke</dt><dd style={{ margin: 0 }}>{shares(analysis.audience.country)}</dd>
                <dt style={{ color: ui.muted }}>Şehir</dt><dd style={{ margin: 0, overflowWrap: "anywhere" }}>{shares(analysis.audience.city)}</dd>
              </dl>
            </section>
          )}

          <section aria-labelledby="an-top" style={section}>
            <h3 id="an-top" style={h3}>En iyi {analysis.topPosts.length} gönderi</h3>
            <ol style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}>
              {analysis.topPosts.map((p, i) => (
                <li key={p.rank} style={{ display: "flex", flexDirection: "column", gap: 3, paddingBottom: i < analysis.topPosts.length - 1 ? 10 : 0, borderBottom: i < analysis.topPosts.length - 1 ? `1px solid ${ui.border}` : "none" }}>
                  <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 12, fontSize: 14 }}>
                    <strong>{p.rank} · {POST_TYPE_LABELS[p.type]} · {DAY.format(new Date(p.postedAt))} · {WHOLE.format(p.engagement)} etkileşim</strong>
                    <a href={p.permalink} target="_blank" rel="noopener noreferrer" style={{ color: ui.link }}>
                      Instagram'da aç<span className="bdm-sr"> ({p.rank}. gönderi, yeni sekmede)</span>
                    </a>
                  </div>
                  <span style={{ fontSize: 14, lineHeight: 1.45, color: "#D1D5DB" }}>{p.why}</span>
                </li>
              ))}
            </ol>
          </section>

          {categoriesSlot ?? (
            <section aria-labelledby="an-cat" style={section}>
              <h3 id="an-cat" style={h3}>İş birliğine uygun marka kategorileri</h3>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {analysis.text.categories.map((c) => <span key={c} style={chip(false)}>{c}</span>)}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
