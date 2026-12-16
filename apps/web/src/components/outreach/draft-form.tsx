"use client";

import React, { useEffect, useRef, useState } from "react";
import { OUTREACH_LIMITS, type DraftGenerateInput, type OutreachChannel, type OutreachLanguage } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { busyButton, card, inputStyle, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0013: a new AI draft (design `DraftForm*`, version 1796768762-02bf). Channel, language and an
   optional instruction; the instruction goes to the AI, so the form says what is sent and what is not
   (R-3). The title takes the focus when the form opens (0012 verify G-3 pattern).
   Spec 0019 R-11 (design `DraftForm`, version 1797369856-e53c): when the brand has a proposal,
   "Öneriye dayandır" shows, checked by default; with no proposal it is not there at all. */

export type DraftFormFailure =
  | { kind: "instruction"; message: string }
  | { kind: "ai" }
  /** the request may have reached the server: the draft may exist and the slot may be used (review L-5) */
  | { kind: "offline" }
  | { kind: "limit" }
  | { kind: "message"; message: string };

interface DraftFormProps {
  submitting: boolean;
  failure: DraftFormFailure | null;
  limitReached: boolean;
  companyDescriptionEmpty: boolean;
  /** a manager gets a link to the workspace settings (G-4) */
  onOpenSettings?: () => void;
  onSubmit: (input: DraftGenerateInput) => void;
  onCancel: () => void;
  /** spec 0019: the brand's proposal time; null or absent = no proposal, no option */
  proposalAt?: string | null;
}

const warn = { padding: "14px 16px", borderRadius: 12, background: "#2A1F08", border: "1px solid #92400E", color: "#FDE68A", fontSize: 14, lineHeight: 1.55 } as const;
const errorBox = { padding: "14px 16px", borderRadius: 12, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 15, lineHeight: 1.5 } as const;

function Choice<T extends string>(props: { name: string; legend: string; value: T; options: [T, string][]; disabled: boolean; onChange: (v: T) => void }) {
  return (
    <fieldset style={{ margin: 0, padding: 0, border: 0, display: "flex", flexDirection: "column", gap: 10 }}>
      <legend style={{ padding: 0, marginBottom: 10, fontSize: 14, fontWeight: 600 }}>{props.legend}</legend>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
        {props.options.map(([v, label]) => {
          const on = v === props.value;
          return (
            <label key={v} style={{ minHeight: 44, padding: "0 16px", borderRadius: 10, border: `1px solid ${on ? "#6366F1" : ui.inputBorder}`, background: on ? "#1E1B4B" : "transparent", color: on ? "#E0E7FF" : "#D1D5DB", fontSize: 15, fontWeight: 600, display: "inline-flex", alignItems: "center", gap: 10, cursor: "pointer" }}>
              <input type="radio" name={props.name} value={v} checked={on} disabled={props.disabled} onChange={() => props.onChange(v)} style={{ margin: 0, width: 18, height: 18, accentColor: "#818CF8" }} />
              {label}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

export function DraftForm({ submitting, failure, limitReached, companyDescriptionEmpty, onOpenSettings, onSubmit, onCancel, proposalAt = null }: DraftFormProps) {
  const [channel, setChannel] = useState<OutreachChannel>("email");
  const [useProposal, setUseProposal] = useState(true);
  const [language, setLanguage] = useState<OutreachLanguage>("tr");
  const [instruction, setInstruction] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const noteRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => titleRef.current?.focus(), []);
  useEffect(() => {
    if (failure?.kind === "instruction") noteRef.current?.focus();
  }, [failure]);

  const noteError = localError ?? (failure?.kind === "instruction" ? failure.message : null);
  const locked = submitting || limitReached;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (locked) return;
    const text = instruction.trim();
    if (text.length > OUTREACH_LIMITS.instructionMax) {
      setLocalError(`Ek talimat en fazla 500 karakter olmalı (şu an ${text.length}).`);
      noteRef.current?.focus();
      return;
    }
    setLocalError(null);
    onSubmit({ channel, language, ...(text ? { instruction: text } : {}), ...(proposalAt ? { useProposal } : {}) });
  };

  return (
    <form data-testid="draft-form" aria-labelledby="df-title" aria-busy={submitting} noValidate onSubmit={submit} style={{ ...card, display: "flex", flexDirection: "column", gap: 20 }}>
      <h2 ref={titleRef} id="df-title" tabIndex={-1} style={{ margin: 0, fontSize: 20, fontWeight: 700, outline: "none" }}>Yeni taslak</h2>

      <div role="alert" data-testid="draft-form-alert" style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: -8 }}>
        {noteError && <div style={errorBox}>Taslak oluşturulmadı: 1 alanı düzeltin.</div>}
        {failure?.kind === "ai" && (
          <div style={{ ...errorBox, display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
            <span style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <strong style={{ color: "#FECACA" }}>Taslak hazırlanamadı.</strong>
              <span>Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin.</span>
            </span>
            <button type="submit" style={secondaryButton}>Tekrar dene</button>
          </div>
        )}
        {failure?.kind === "offline" && (
          <div style={{ ...errorBox, display: "flex", flexDirection: "column", gap: 4 }}>
            <strong style={{ color: "#FECACA" }}>Sonuç alınamadı.</strong>
            <span>Bağlantı koptu; taslak oluşmuş olabilir. Tekrar denemeden önce taslak listesini kontrol edin.</span>
          </div>
        )}
        {failure?.kind === "message" && <div style={errorBox}>Taslak oluşturulmadı: {failure.message}</div>}
        {(limitReached || failure?.kind === "limit") && (
          <div style={{ ...warn, color: "#FCD34D", fontSize: 15, display: "flex", flexDirection: "column", gap: 4 }}>
            <strong>Bugünkü 30 taslak hakkı doldu.</strong>
            <span style={{ color: "#FDE68A" }}>Hak gece 00:00&apos;da (Türkiye saati) yenilenir. Var olan taslakları düzenleyebilir ve onaylayabilirsiniz.</span>
          </div>
        )}
      </div>

      {companyDescriptionEmpty && (
        <div style={warn}>
          Şirket açıklaması boş; taslak genel kalır.{" "}
          {onOpenSettings ? (
            <button type="button" onClick={onOpenSettings} style={{ padding: 0, border: 0, background: "transparent", color: "#FCD34D", font: "inherit", fontWeight: 600, textDecoration: "underline", textUnderlineOffset: 3, cursor: "pointer" }}>
              Ayarlar › Şirketler&apos;den açıklama ekleyin
            </button>
          ) : (
            <span>Yönetici, Ayarlar › Şirketler&apos;den açıklama ekleyebilir.</span>
          )}
          .
        </div>
      )}

      <Choice name="df-channel" legend="Kanal" value={channel} disabled={locked} onChange={setChannel} options={[["email", "E-posta"], ["dm", "Instagram DM"]]} />
      <Choice name="df-lang" legend="Dil" value={language} disabled={locked} onChange={setLanguage} options={[["tr", "Türkçe"], ["en", "İngilizce"]]} />

      {proposalAt && (
        <div style={{ padding: "14px 16px", borderRadius: 10, border: `1px solid ${ui.inputBorder}`, display: "flex", flexDirection: "column", gap: 6 }}>
          <label htmlFor="df-proposal" style={{ display: "flex", alignItems: "center", gap: 12, minHeight: 44, fontSize: 15, fontWeight: 600, cursor: "pointer" }}>
            <input
              id="df-proposal"
              type="checkbox"
              checked={useProposal}
              disabled={locked}
              onChange={(e) => setUseProposal(e.target.checked)}
              aria-describedby="df-proposal-hint"
              style={{ margin: 0, width: 20, height: 20, accentColor: "#818CF8" }}
            />
            Öneriye dayandır
          </label>
          <p id="df-proposal-hint" style={{ margin: "0 0 0 32px", fontSize: 13, lineHeight: 1.5, color: ui.muted }}>
            {formatDateTime(proposalAt)} tarihli iş birliği önerisinin uyum özeti ve içerik fikirleri taslağa eklenir. Öneri yoksa bu seçenek görünmez.
          </p>
        </div>
      )}

      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <label htmlFor="df-note" style={{ fontSize: 14, fontWeight: 600 }}>
          Ek talimat <span style={{ fontWeight: 400, color: ui.muted }}>(isteğe bağlı)</span>
        </label>
        <textarea
          ref={noteRef}
          id="df-note"
          rows={4}
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          disabled={locked}
          aria-invalid={noteError ? true : undefined}
          aria-describedby="df-note-help"
          style={{ ...inputStyle(Boolean(noteError)), height: "auto", minHeight: 110, padding: "12px 14px", lineHeight: 1.5, resize: "vertical" }}
        />
        <p id="df-note-help" style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: noteError ? ui.errorFg : ui.muted }}>
          {noteError ?? "En fazla 500 karakter. Yazdığınız metin taslağı hazırlayan AI’ya gider; kişisel veri yazmayın."}
        </p>
      </div>

      <div style={{ padding: "12px 14px", borderRadius: 10, background: ui.infoBg, border: `1px solid ${ui.infoBd}`, color: ui.infoFg, fontSize: 14, lineHeight: 1.55 }}>
        AI&apos;ya giden bilgiler: marka adı, kategori, Instagram kullanıcı adı, web sitesi, şirketin adı ve açıklaması, ek talimat. Markanın e-postası ve notu gönderilmez.
      </div>

      {submitting && (
        <p role="status" style={{ margin: 0, fontSize: 14, color: "#C7D2FE" }}>Taslak hazırlanıyor. Bu birkaç saniye sürebilir.</p>
      )}

      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
        <button type="button" onClick={onCancel} disabled={submitting} style={secondaryButton}>Vazgeç</button>
        <button type="submit" aria-disabled={locked} style={submitting ? busyButton : limitReached ? { ...primaryButton, background: "#1F2937", color: ui.muted, cursor: "not-allowed" } : primaryButton}>
          {submitting ? "Hazırlanıyor…" : "Taslağı oluştur"}
        </button>
      </div>
    </form>
  );
}
