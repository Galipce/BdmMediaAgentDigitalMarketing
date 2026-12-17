"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  BRAND_STAGE_LABELS,
  DRAFT_STATUS_LABELS,
  OUTREACH_CHANNEL_LABELS,
  OUTREACH_LANGUAGE_LABELS,
  draftTextProblems,
  type BrandStage,
  type Draft,
} from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { busyButton, card, dangerButton, inputStyle, primaryButton, secondaryButton, ui } from "../ui";
import { sendTone, sentLine } from "./send-section";

/* Spec 0013: one draft (design `Draft*`). A draft is edited by editors and managers and approved by a
   manager (R-4, R-5); an approved text is frozen and only it can be copied (R-6). The AI's text is
   shown as plain text everywhere: no HTML is rendered and no link is made (G-10). */

interface DraftViewProps {
  draft: Draft;
  brandName: string;
  brandStage: BrandStage;
  canWrite: boolean;
  canApprove: boolean;
  saving: boolean;
  deleting: boolean;
  /** R-5: someone changed the text since this page was read; `draft` already holds the current text */
  approveConflict: boolean;
  error: string | null;
  stageSaving: boolean;
  /** 0012 R-9 on the stage suggestion: the stage someone else set meanwhile */
  stageConflict: BrandStage | null;
  onSave: (input: { subject?: string; body?: string }) => void;
  onApprove: () => void;
  onDuplicate: () => void;
  onDelete: () => void;
  onAcceptStage: () => void;
  /** spec 0014: the "Gmail ile gönderim" section under an approved e-mail draft */
  sendSlot?: React.ReactNode;
  /** spec 0016: the replies of a sent e-mail and its Görüşülüyor suggestion */
  replySlot?: React.ReactNode;
  /** spec 0014 R-8: the e-mail was just sent from here; the stage suggestion follows */
  sentNow?: boolean;
  /** spec 0017: this reply draft was just prepared; `truncated`: the reply was cut to 5000 characters */
  replyReady?: { truncated: boolean } | null;
  /** spec 0017 R-11: whether the replier is one of the brand's contacts (the footnote says so) */
  replierIsContact?: boolean;
}

type CopyState = { what: "subject" | "body"; ok: boolean } | null;

const pill = (tone: { bg: string; bd: string; fg: string }) => ({
  padding: "3px 10px",
  borderRadius: 999,
  background: tone.bg,
  border: `1px solid ${tone.bd}`,
  color: tone.fg,
  fontSize: 12,
  fontWeight: 700,
  whiteSpace: "nowrap" as const,
});

function selectContents(el: HTMLElement | null) {
  if (!el) return;
  const range = document.createRange();
  range.selectNodeContents(el);
  const sel = window.getSelection();
  sel?.removeAllRanges();
  sel?.addRange(range);
}

/** spec 0019 R-12: the proposal a draft was based on, as the design shows it ("16 Ara 14:05") */
const PROPOSAL_TIME = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export function DraftView(props: DraftViewProps) {
  const { draft, canWrite, canApprove, saving, deleting } = props;
  const approved = draft.status === "approved";
  const email = draft.channel === "email";
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [copy, setCopy] = useState<CopyState>(null);
  const [dismissed, setDismissed] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const subjectRef = useRef<HTMLParagraphElement>(null);
  const bodyRef = useRef<HTMLParagraphElement>(null);
  const deleteRef = useRef<HTMLButtonElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  // VERIFY r1 UI-2: a reply draft just prepared opens here; the keyboard lands on "Cevap taslağı hazır."
  const replyReadyRef = useRef<HTMLParagraphElement>(null);
  // review r5 F-1: keyed on "is there a ready note", not on the prop object the panel makes anew each draw
  const hasReplyReady = Boolean(props.replyReady);
  useEffect(() => {
    if (hasReplyReady) replyReadyRef.current?.focus();
  }, [hasReplyReady]);
  const dialogRef = useRef<HTMLElement>(null);
  const deletingRef = useRef(deleting);
  deletingRef.current = deleting;

  // a new text from the server (saved, approved or someone else's) becomes what the form shows
  useEffect(() => {
    setSubject(draft.subject);
    setBody(draft.body);
  }, [draft.id, draft.version, draft.subject, draft.body]);
  useEffect(() => {
    setCopy(null);
    setDismissed(false);
  }, [draft.id]);

  const closeDialog = () => {
    setConfirming(false);
    setTimeout(() => deleteRef.current?.focus(), 0);
  };

  // the modal keeps the focus among its ENABLED buttons; Esc closes it unless a delete is in flight
  // (0012 verify G-2, and B-037 avoided from the start)
  useEffect(() => {
    if (!confirming) return;
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        if (!deletingRef.current) closeDialog();
        return;
      }
      if (e.key !== "Tab") return;
      const targets = [cancelRef.current, confirmRef.current].filter((b): b is HTMLButtonElement => Boolean(b) && !b!.disabled);
      if (targets.length === 0) return;
      const first = targets[0];
      const last = targets[targets.length - 1];
      const active = document.activeElement;
      const inside = dialogRef.current?.contains(active) ?? false;
      if (!inside || (e.shiftKey && active === first) || (!e.shiftKey && active === last)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [confirming]); // closeDialog only touches state setters and refs

  const dirty = subject !== draft.subject || body !== draft.body;
  const problems = draftTextProblems(draft.channel, email ? subject : "", body);

  const doCopy = async (what: "subject" | "body") => {
    const value = what === "subject" ? draft.subject : draft.body;
    try {
      if (!navigator.clipboard) throw new Error("no clipboard");
      await navigator.clipboard.writeText(value);
      setCopy({ what, ok: true });
    } catch {
      setCopy({ what, ok: false });
      selectContents(what === "subject" ? subjectRef.current : bodyRef.current);
    }
  };

  const showSuggestion = (copy?.ok === true || props.sentNow === true) && props.brandStage === "candidate" && !dismissed;
  const tone = sendTone(draft);
  const sentText = sentLine(draft);
  const titleText = `${OUTREACH_CHANNEL_LABELS[draft.channel]} taslağı · ${OUTREACH_LANGUAGE_LABELS[draft.language]}`;

  return (
    <div data-testid="draft-view" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {props.replyReady && (
        <p role="status" ref={replyReadyRef} tabIndex={-1} data-testid="reply-ready" style={{ margin: 0, fontSize: 14, fontWeight: 600, color: "#6EE7B7", outline: "none" }}>Cevap taslağı hazır.</p>
      )}
      <section aria-labelledby="dd-title" aria-busy={saving} style={{ ...card, display: "flex", flexDirection: "column", gap: 18 }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-start", justifyContent: "space-between", gap: 12 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 0 }}>
            <h2 id="dd-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>{titleText}</h2>
            <p style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>
              Hazırlayan {draft.createdBy} · <time dateTime={draft.createdAt}>{formatDateTime(draft.createdAt)}</time>
            </p>
            {approved && draft.approvedBy && draft.approvedAt && (
              <p style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: "#6EE7B7" }}>
                Onaylayan {draft.approvedBy} · <time dateTime={draft.approvedAt}>{formatDateTime(draft.approvedAt)}</time>
              </p>
            )}
            {sentText && (
              <p data-testid="draft-sent-line" style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: "#BFDBFE" }}>{sentText}</p>
            )}
          </div>
          <span style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
            <span style={pill(tone)}>
              <span className="bdm-sr">Durum: </span>
              {draft.sendState ? tone.label : DRAFT_STATUS_LABELS[draft.status]}
            </span>
            {draft.basedOnProposalAt && (
              <span data-testid="draft-proposal-tag" style={{ padding: "3px 10px", borderRadius: 999, border: "1px solid #4F46E5", color: "#C7D2FE", fontSize: 13, fontWeight: 600 }}>
                Öneriye dayalı · <time dateTime={draft.basedOnProposalAt}>{PROPOSAL_TIME.format(new Date(draft.basedOnProposalAt))}</time>
              </span>
            )}
            {draft.replyOf && (
              <span data-testid="reply-of" style={pill({ bg: "#052E2B", bd: "#0D9488", fg: "#99F6E4" })}>
                Cevaba yanıt{draft.replyOf.at ? <> · <time dateTime={draft.replyOf.at}>{formatDateTime(draft.replyOf.at)}</time></> : null}
              </span>
            )}
          </span>
        </div>
        {props.replyReady?.truncated && (
          <div role="note" data-testid="reply-truncated" style={{ padding: "10px 14px", borderRadius: 10, background: ui.infoBg, border: `1px solid ${ui.infoBd}`, color: ui.infoFg, fontSize: 13, lineHeight: 1.5 }}>
            Cevabın metni uzundu; AI'a ilk 5000 karakteri gitti.
          </div>
        )}

        <div role="alert" data-testid="draft-alert" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {props.approveConflict && (
            <div style={{ padding: "12px 14px", borderRadius: 10, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 14, lineHeight: 1.5 }}>
              Onaylanmadı: taslak bu arada başka bir üye tarafından değiştirildi. Güncel metni okuyup yeniden onaylayın.
            </div>
          )}
          {props.error && (
            <div style={{ padding: "12px 14px", borderRadius: 10, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 14, lineHeight: 1.5 }}>{props.error}</div>
          )}
          {copy?.ok === false && (
            <div style={{ padding: "12px 14px", borderRadius: 10, background: "#2A1F08", border: "1px solid #92400E", color: "#FDE68A", fontSize: 14, lineHeight: 1.5 }}>
              Kopyalanamadı; metin seçildi, Ctrl+C ile kopyalayın.
            </div>
          )}
        </div>

        {!approved && canWrite ? (
          <>
            {email && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <label htmlFor="dd-subject" style={{ fontSize: 14, fontWeight: 600 }}>Konu</label>
                <input id="dd-subject" type="text" value={subject} onChange={(e) => setSubject(e.target.value)} disabled={saving} aria-invalid={problems.subject ? true : undefined} aria-describedby="dd-subject-help" style={inputStyle(Boolean(problems.subject))} />
                <p id="dd-subject-help" style={{ margin: 0, fontSize: 13, color: problems.subject ? ui.errorFg : ui.muted }}>{problems.subject ?? "1–150 karakter."}</p>
              </div>
            )}
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <label htmlFor="dd-body" style={{ fontSize: 14, fontWeight: 600 }}>Metin</label>
              <textarea id="dd-body" rows={12} value={body} onChange={(e) => setBody(e.target.value)} disabled={saving} aria-invalid={problems.body ? true : undefined} aria-describedby="dd-body-help" style={{ ...inputStyle(Boolean(problems.body)), height: "auto", minHeight: 280, padding: "12px 14px", lineHeight: 1.6, resize: "vertical" }} />
              <p id="dd-body-help" style={{ margin: 0, fontSize: 13, color: problems.body ? ui.errorFg : ui.muted }}>
                {problems.body ?? `En fazla ${email ? 5000 : 1000} karakter. AI'nın hazırladığı metni göndermeden önce kontrol edin.`}
              </p>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
              <button ref={deleteRef} type="button" onClick={() => setConfirming(true)} disabled={saving} style={dangerButton}>Taslağı sil</button>
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12 }}>
                {canApprove && dirty && <span style={{ fontSize: 13, color: ui.muted }}>Onaylamadan önce kaydedin.</span>}
                <button
                  type="button"
                  aria-disabled={saving || !dirty || Object.keys(problems).length > 0}
                  aria-busy={saving}
                  onClick={() => {
                    if (saving || !dirty || Object.keys(problems).length > 0) return;
                    props.onSave(email ? { subject: subject.trim(), body: body.trim() } : { body: body.trim() });
                  }}
                  style={saving ? busyButton : secondaryButton}
                >
                  {saving ? "Kaydediliyor…" : "Kaydet"}
                </button>
                {canApprove && (
                  <button type="button" aria-disabled={saving || dirty} onClick={() => !saving && !dirty && props.onApprove()} style={{ ...primaryButton, background: saving || dirty ? "#1F2937" : "#047857", color: saving || dirty ? ui.muted : "#FFFFFF" }}>
                    Onayla
                  </button>
                )}
              </div>
            </div>
          </>
        ) : (
          <>
            {email && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
                  <h3 id="da-subject" style={{ margin: 0, fontSize: 14, fontWeight: 600, color: ui.muted }}>Konu</h3>
                  {approved && canWrite && (
                    <button type="button" aria-describedby="da-subject" onClick={() => void doCopy("subject")} style={{ ...secondaryButton, minHeight: 44, fontSize: 14 }}>Konuyu kopyala</button>
                  )}
                </div>
                <p ref={subjectRef} data-testid="draft-subject" style={{ margin: 0, padding: "12px 14px", borderRadius: 10, background: ui.bg, border: `1px solid ${ui.border}`, fontSize: 15, lineHeight: 1.5 }}>{draft.subject}</p>
              </div>
            )}
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
                <h3 id="da-body" style={{ margin: 0, fontSize: 14, fontWeight: 600, color: ui.muted }}>Metin</h3>
                {approved && canWrite && (
                  <button type="button" aria-describedby="da-body" onClick={() => void doCopy("body")} style={{ ...primaryButton, minHeight: 44, fontSize: 14 }}>Metni kopyala</button>
                )}
              </div>
              <p ref={bodyRef} data-testid="draft-body" style={{ margin: 0, padding: "14px 16px", borderRadius: 10, background: copy?.ok === false && copy.what === "body" ? "#312E81" : ui.bg, border: `1px solid ${ui.border}`, fontSize: 15, lineHeight: 1.6, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{draft.body}</p>
            </div>
            {props.sendSlot}
            {props.replySlot}
            {approved && canWrite && (
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
                <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>Onaylanan metin değiştirilemez.</p>
                <button type="button" onClick={props.onDuplicate} style={secondaryButton}>Taslak olarak çoğalt</button>
              </div>
            )}
          </>
        )}
        <p role="status" data-testid="draft-status" style={{ margin: 0, fontSize: 14, fontWeight: 600, color: "#6EE7B7" }}>
          {copy?.ok ? (copy.what === "subject" ? "Konu kopyalandı." : "Metin kopyalandı.") : ""}
        </p>
      </section>
      {draft.replyOf && draft.sendState !== "sent" && (
        <p data-testid="reply-footnote" style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>
          Onaylanınca "Gmail ile gönder" bu yazışmanın içine cevap olarak gider.
          {draft.replyOf.from
            ? props.replierIsContact
              ? ` Alıcı: cevabı yazan ${draft.replyOf.from} (markanın kişisi).`
              : ` Cevabı yazan ${draft.replyOf.from} markanın kişisi değil; Kime olarak seçmek için önce kişi olarak ekleyin.`
            : ""}
        </p>
      )}

      {(showSuggestion || props.stageConflict) && (
        <section aria-labelledby="ds-title" data-testid="stage-suggestion" style={{ padding: "18px 20px", borderRadius: 14, background: ui.infoBg, border: `1px solid ${ui.infoBd}`, display: "flex", flexDirection: "column", gap: 12 }}>
          {props.stageConflict ? (
            <p role="alert" id="ds-title" style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: ui.errorFg }}>
              Aşama değişmedi: marka bu arada başka bir üye tarafından güncellendi. Güncel aşama: {BRAND_STAGE_LABELS[props.stageConflict]}.
            </p>
          ) : (
            <>
              {props.sentNow && <p style={{ margin: 0, fontSize: 14, fontWeight: 600, color: "#6EE7B7" }}>E-posta gönderildi.</p>}
              <h3 id="ds-title" style={{ margin: 0, fontSize: 16, fontWeight: 700, color: "#DBEAFE" }}>{props.brandName} hâlâ Aday aşamasında.</h3>
              <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: ui.infoFg }}>
                {props.sentNow
                  ? "Aşamayı İletişime geçildi yapın; değişiklik aşama geçmişine yazılır. Aşama kendiliğinden değişmez."
                  : "Mesajı gönderdiyseniz aşamayı İletişime geçildi yapın; değişiklik aşama geçmişine yazılır."}
              </p>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
                <button type="button" aria-disabled={props.stageSaving} onClick={() => !props.stageSaving && props.onAcceptStage()} style={props.stageSaving ? busyButton : primaryButton}>
                  {props.stageSaving ? "Kaydediliyor…" : "Aşamayı İletişime geçildi yap"}
                </button>
                <button type="button" onClick={() => setDismissed(true)} style={secondaryButton}>Şimdi değil</button>
              </div>
            </>
          )}
        </section>
      )}

      {confirming && (
        <div style={{ position: "fixed", inset: 0, zIndex: 10, background: "rgba(3, 6, 15, 0.72)", display: "flex", alignItems: "flex-start", justifyContent: "center", padding: "200px 24px 24px", boxSizing: "border-box" }}>
          <section ref={dialogRef} role="alertdialog" aria-modal="true" aria-labelledby="dx-title" aria-describedby="dx-desc" style={{ width: "100%", maxWidth: 480, boxSizing: "border-box", padding: 28, borderRadius: 16, background: ui.surface, border: `1px solid ${ui.inputBorder}`, display: "flex", flexDirection: "column", gap: 16 }}>
            <h2 id="dx-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Bu taslak silinsin mi?</h2>
            <p id="dx-desc" style={{ margin: 0, fontSize: 15, lineHeight: 1.55, color: "#D1D5DB" }}>Taslak kalıcı olarak silinir. Bu işlem geri alınamaz; günlük hak geri gelmez.</p>
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
              <button ref={cancelRef} type="button" onClick={closeDialog} disabled={deleting} style={secondaryButton}>Vazgeç</button>
              <button ref={confirmRef} type="button" onClick={() => !deleting && props.onDelete()} aria-disabled={deleting} style={{ ...primaryButton, background: deleting ? "#7F1D1D" : "#B91C1C" }}>
                {deleting ? "Siliniyor…" : "Taslağı sil"}
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
