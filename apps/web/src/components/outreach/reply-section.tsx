"use client";

import React from "react";
import { BRAND_STAGE_LABELS, replyStageSuggestion, type BrandStage, type DraftReply } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { busyButton, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0016 (design "Spec 0016 — gelen cevaplar", ADR 0006): replies to e-mails sent from the panel.
   The panel reads only who replied and when; the reply's text stays in Gmail. Nothing here shows a
   name, a subject or a message text — the server never sends them. */

const teal = { bg: "#052E2B", bd: "#0D9488", fg: "#99F6E4" };
const amber = { bg: "#2A1F06", bd: "#B45309", fg: "#FCD34D" };
const grey = { bg: "#1F2937", bd: "#4B5563", fg: "#E5E7EB" };

function Badge({ tone, children, dot = false }: { tone: typeof teal; children: React.ReactNode; dot?: boolean }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "3px 10px", borderRadius: 999, background: tone.bg, border: `1px solid ${tone.bd}`, color: tone.fg, fontSize: 12, fontWeight: 700, whiteSpace: "nowrap" }}>
      {dot && <span aria-hidden="true" style={{ width: 6, height: 6, borderRadius: 999, background: tone.fg }} />}
      {children}
    </span>
  );
}

/** R-5: the brand row's "Cevap geldi" badge (design `ReplyList`). */
export function ReplyBadge({ at }: { at?: string | null }) {
  return (
    <span data-testid="reply-badge">
      <Badge tone={teal} dot>{at ? `Cevap geldi · ${formatDateTime(at)}` : "Cevap geldi"}</Badge>
    </span>
  );
}

/** The state of the company's reply check, as the Markalar list shows it (design `ReplyListStates`). */
export type RepliesCheckState =
  | { kind: "idle" }
  | { kind: "checking" }
  | { kind: "failed"; message: string }
  | { kind: "no_read" }
  | { kind: "broken" }
  | { kind: "not_linked" };

interface RepliesBarProps {
  state: RepliesCheckState;
  checkedAt: string | null;
  /** editors and managers start a check; a viewer only sees the last one (R-4, R-10) */
  canCheck: boolean;
  manager: boolean;
  /** how many brands have a reply, for the announcement */
  replied: number;
  onCheck: () => void;
  onOpenGmail: () => void;
}

const lastCheck = (at: string | null) => (at ? `Son kontrol: ${formatDateTime(at)}` : "Henüz kontrol edilmedi");

export function RepliesBar({ state, checkedAt, canCheck, manager, replied, onCheck, onOpenGmail }: RepliesBarProps) {
  const box: React.CSSProperties = { padding: "14px 18px", borderRadius: 14, background: ui.surface, border: `1px solid ${state.kind === "failed" ? ui.errorBd : ui.border}`, display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 };
  const checking = state.kind === "checking";
  const checkButton = canCheck && (state.kind === "idle" || state.kind === "checking") && (
    <button type="button" data-testid="replies-check" aria-disabled={checking} onClick={() => !checking && onCheck()} style={checking ? busyButton : { ...secondaryButton, background: "transparent" }}>
      Cevapları kontrol et
    </button>
  );
  if (state.kind === "not_linked") return null; // 0014's own states say Gmail is not connected
  return (
    <section aria-label="Cevap kontrolü" data-testid="replies-bar" style={box}>
      <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0, flex: "1 1 280px" }}>
        {state.kind === "idle" && (
          <p role="status" style={{ margin: 0, fontSize: 14, color: ui.text }}>
            {replied > 0 ? `${replied} markadan cevap geldi.` : "Cevap gelen marka yok."}
            <span style={{ color: ui.muted }}> {lastCheck(checkedAt)}</span>
          </p>
        )}
        {state.kind === "checking" && (
          <p role="status" style={{ margin: 0, fontSize: 14 }}>Cevaplar kontrol ediliyor…</p>
        )}
        {state.kind === "failed" && (
          <div role="alert">
            <p style={{ margin: 0, fontSize: 14, fontWeight: 600, color: ui.errorFg }}>Cevaplar kontrol edilemedi.</p>
            <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>{state.message} {lastCheck(checkedAt)}</p>
          </div>
        )}
        {state.kind === "no_read" && (
          <>
            <p role="status" style={{ margin: 0, fontSize: 14, fontWeight: 600 }}>Cevapları görmek için Gmail'i yeniden bağlayın.</p>
            <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>
              {manager ? "Bağlantı yalnızca gönderim izniyle kurulmuş. Gönderim çalışmaya devam ediyor." : "Gmail'i şirketin Yöneticisi bağlar."}
            </p>
          </>
        )}
        {state.kind === "broken" && (
          <>
            <p role="status" style={{ margin: 0, fontSize: 14, fontWeight: 600 }}>Gmail bağlantısı koptu; cevaplar kontrol edilemiyor.</p>
            <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>Son bilinen durum gösteriliyor ({lastCheck(checkedAt).toLowerCase()}). Yönetici yeniden bağlamalı.</p>
          </>
        )}
      </div>
      {checkButton}
      {state.kind === "failed" && canCheck && (
        <button type="button" onClick={onCheck} style={{ ...secondaryButton, background: "transparent" }}>Tekrar dene</button>
      )}
      {(state.kind === "no_read" || state.kind === "broken") && manager && (
        <button type="button" onClick={onOpenGmail} style={primaryButton}>Yeniden bağla</button>
      )}
    </section>
  );
}

interface ReplySectionProps {
  reply: DraftReply;
  checkedAt: string | null;
  brandName: string;
  stage: BrandStage;
  canWrite: boolean;
  stageSaving: boolean;
  onAcceptStage: () => void;
}

/** A sent draft's replies (design `ReplySection`, `ReplySectionStates`) and the Görüşülüyor suggestion. */
export function ReplySection({ reply, checkedAt, brandName, stage, canWrite, stageSaving, onAcceptStage }: ReplySectionProps) {
  const [dismissed, setDismissed] = React.useState(false);
  const tracked = reply.tracking === "tracked";
  const has = reply.count > 0;
  const suggest = canWrite && !dismissed && replyStageSuggestion(stage, reply);
  const open = reply.gmailUrl && (
    <a href={reply.gmailUrl} target="_blank" rel="noopener noreferrer" style={{ alignSelf: "flex-start", display: "inline-flex", alignItems: "center", gap: 8, minHeight: 44, fontSize: 15, fontWeight: 600, color: ui.link }}>
      Gmail'de aç<span style={{ fontSize: 13, fontWeight: 400, color: ui.muted }}>(yeni sekmede açılır)</span>
    </a>
  );
  return (
    <>
      <section aria-labelledby="rp-title" data-testid="reply-section" style={{ padding: "18px 20px", borderRadius: 14, background: ui.bg, border: `1px solid ${has && !reply.auto ? teal.bd : reply.bounced ? amber.bd : ui.border}`, display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <h3 id="rp-title" style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Cevaplar</h3>
            {has && <Badge tone={teal} dot>{`${reply.count} cevap`}</Badge>}
            {has && reply.auto && <Badge tone={grey}>Otomatik yanıt</Badge>}
            {reply.bounced && <Badge tone={amber}>Teslim edilemedi</Badge>}
          </div>
          {tracked && <span style={{ fontSize: 13, color: ui.muted }}>{lastCheck(checkedAt)}</span>}
        </div>
        {reply.bounced && (
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5 }}>E-posta bir alıcıya teslim edilemedi. Alıcı adresini kişiler bölümünde kontrol edin.</p>
        )}
        {reply.tracking === "untracked" && (
          <>
            <p style={{ margin: 0, fontSize: 15 }}>Cevap izlenmiyor.</p>
            <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: ui.muted }}>Bu gönderimin Gmail yazışması bilinmiyor; cevapları Gmail'de kontrol edin.</p>
          </>
        )}
        {reply.tracking === "expired" && (
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: ui.muted }}>İzleme süresi doldu. Gönderimden 60 gün sonra cevaplar kontrol edilmez.</p>
        )}
        {reply.tracking === "other_account" && (
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: ui.muted }}>Gönderen hesap artık bağlı değil; yeni bağlı hesap bu yazışmayı göremez.</p>
        )}
        {reply.tracking !== "untracked" && (has ? (
          <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "max-content 1fr", gap: "6px 12px", fontSize: 15 }}>
            <dt style={{ color: ui.muted }}>Son cevap</dt>
            <dd data-testid="reply-from" style={{ margin: 0, overflowWrap: "anywhere" }}>{reply.lastFrom}</dd>
            <dt style={{ color: ui.muted }}>Zaman</dt>
            <dd style={{ margin: 0 }}>{reply.lastAt ? <time dateTime={reply.lastAt}>{formatDateTime(reply.lastAt)}</time> : "—"}</dd>
          </dl>
        ) : (
          !reply.bounced && <p style={{ margin: 0, fontSize: 15 }}>{tracked ? "Henüz cevap yok." : "Son durum: henüz cevap yok."}</p>
        ))}
        {has && reply.auto && (
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: ui.muted }}>Bu ileti otomatik gönderilmiş (ör. "ofis dışındayım").</p>
        )}
        {open}
        {has && <p style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>Cevabın metni panelde gösterilmez; yazışmayı Gmail'de okuyun.</p>}
      </section>
      {suggest && (
        <section aria-labelledby="rs-title" data-testid="reply-stage-suggestion" style={{ padding: "16px 18px", borderRadius: 14, background: "#1E1B4B", border: "1px solid #4F46E5", display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <p id="rs-title" style={{ margin: 0, fontSize: 15, lineHeight: 1.5 }}>
            {brandName} cevap verdi. Aşama şu an <strong>{BRAND_STAGE_LABELS[stage]}</strong>.
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <button type="button" aria-disabled={stageSaving} onClick={() => !stageSaving && onAcceptStage()} style={stageSaving ? busyButton : primaryButton}>
              {stageSaving ? "Kaydediliyor…" : "Aşamayı Görüşülüyor yap"}
            </button>
            <button type="button" onClick={() => setDismissed(true)} style={secondaryButton}>Şimdi değil</button>
          </div>
        </section>
      )}
    </>
  );
}
