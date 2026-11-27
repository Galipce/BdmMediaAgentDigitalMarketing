import React, { useState } from "react";
import { BRIEF_LIMITS, type BriefCategory, type BriefCreateInput, type BriefView } from "@bdm/shared";
import { CATEGORY_LABELS, isoToLocalInput, localToOffsetIso, tlToCents } from "../../lib/briefs-client";
import { Alert, busyButton, card, inputStyle, primaryButton, secondaryButton, ui } from "./status-badge";

export type FieldErrors = Partial<Record<"title" | "description" | "category" | "budgetCents" | "deadline" | "guidelines", string>>;

export interface BriefFormValues {
  title: string;
  description: string;
  category: BriefCategory;
  budget: string;
  deadline: string;
  guidelines: string[];
}

export interface BriefFormProps {
  mode: "create" | "edit";
  initial?: BriefView;
  submitting?: false | "draft" | "publish";
  fieldErrors?: FieldErrors;
  offline?: boolean;
  formError?: string;
  onSubmit?: (input: BriefCreateInput, publish: boolean) => void;
  onCancel?: () => void;
}

const FIELD_LABELS: Record<keyof FieldErrors, string> = {
  title: "Başlık",
  description: "Açıklama",
  category: "Kategori",
  budgetCents: "Bütçe",
  deadline: "Son teslim tarihi",
  guidelines: "Yönergeler",
};
const FIELD_IDS: Record<keyof FieldErrors, string> = {
  title: "f-title",
  description: "f-desc",
  category: "f-cat",
  budgetCents: "f-budget",
  deadline: "f-deadline",
  guidelines: "f-guide",
};

function initialValues(b?: BriefView): BriefFormValues {
  if (!b) return { title: "", description: "", category: "tech", budget: "", deadline: "", guidelines: [""] };
  return {
    title: b.title,
    description: b.description,
    category: b.category,
    budget: (b.budgetCents / 100).toLocaleString("tr-TR", { maximumFractionDigits: 2 }),
    deadline: isoToLocalInput(b.deadline),
    guidelines: b.guidelines.length ? [...b.guidelines] : [""],
  };
}

/** Client-side checks mirror the server rules; the server stays the authority. */
export function checkBriefForm(v: BriefFormValues, now = new Date()): { input?: BriefCreateInput; errors: FieldErrors } {
  const errors: FieldErrors = {};
  const title = v.title.trim();
  if (title.length < BRIEF_LIMITS.titleMin || title.length > BRIEF_LIMITS.titleMax) {
    errors.title = `Başlık ${BRIEF_LIMITS.titleMin}–${BRIEF_LIMITS.titleMax} karakter olmalı (şu an ${title.length}).`;
  }
  const description = v.description.trim();
  if (description.length < BRIEF_LIMITS.descriptionMin || description.length > BRIEF_LIMITS.descriptionMax) {
    errors.description = `Açıklama ${BRIEF_LIMITS.descriptionMin}–${BRIEF_LIMITS.descriptionMax} karakter olmalı.`;
  }
  const cents = tlToCents(v.budget);
  if (Number.isNaN(cents)) {
    errors.budgetCents = "Bütçeyi TL olarak girin (ör. 18.000 ya da 18.000,50).";
  } else if (cents < BRIEF_LIMITS.budgetMinCents || cents > BRIEF_LIMITS.budgetMaxCents) {
    errors.budgetCents = "Bütçe 1 TL ile 10.000.000 TL arasında olmalı.";
  }
  const deadline = localToOffsetIso(v.deadline);
  if (!deadline) {
    errors.deadline = "Son teslim tarihini ve saatini seçin.";
  } else {
    const t = new Date(deadline).getTime();
    const min = now.getTime() + BRIEF_LIMITS.deadlineMinHours * 3600_000;
    const max = now.getTime() + BRIEF_LIMITS.deadlineMaxDays * 86400_000;
    if (t < min || t > max) errors.deadline = "Son teslim tarihi en erken 24 saat, en geç 365 gün sonrası olabilir.";
  }
  const guidelines = v.guidelines.map((g) => g.trim()).filter((g) => g.length > 0);
  if (guidelines.length > BRIEF_LIMITS.guidelinesMax) errors.guidelines = "En fazla 10 yönerge eklenebilir.";
  else if (guidelines.some((g) => g.length > BRIEF_LIMITS.guidelineMax)) errors.guidelines = "Her yönerge en fazla 300 karakter olabilir.";
  if (Object.keys(errors).length) return { errors };
  return {
    errors,
    input: { title, description, category: v.category, budgetCents: cents, deadline: deadline as string, guidelines },
  };
}

export function BriefForm({ mode, initial, submitting = false, fieldErrors, offline, formError, onSubmit, onCancel }: BriefFormProps) {
  const [values, setValues] = useState<BriefFormValues>(() => initialValues(initial));
  const [localErrors, setLocalErrors] = useState<FieldErrors>({});
  const errors: FieldErrors = { ...localErrors, ...(fieldErrors ?? {}) };
  const errorKeys = Object.keys(errors) as (keyof FieldErrors)[];
  const busy = submitting !== false;

  const set = <K extends keyof BriefFormValues>(key: K, value: BriefFormValues[K]) =>
    setValues((prev) => ({ ...prev, [key]: value }));

  const submit = (publish: boolean) => {
    if (busy) return;
    const { input, errors: found } = checkBriefForm(values);
    setLocalErrors(found);
    if (input) onSubmit?.(input, publish);
  };

  const describedBy = (key: keyof FieldErrors, hint?: string) =>
    [errors[key] ? `${FIELD_IDS[key]}-error` : null, hint].filter(Boolean).join(" ") || undefined;
  const errorText = (key: keyof FieldErrors) =>
    errors[key] ? (
      <p id={`${FIELD_IDS[key]}-error`} style={{ margin: 0, fontSize: 13, color: "#FCA5A5" }}>
        {errors[key]}
      </p>
    ) : null;
  const label = (htmlFor: string, text: string) => (
    <label htmlFor={htmlFor} style={{ fontSize: 14, fontWeight: 500, color: "#E5E7EB" }}>
      {text}
    </label>
  );

  return (
    <div data-testid="brief-form" style={{ display: "flex", flexDirection: "column", gap: 24, maxWidth: 760, width: "100%", margin: "0 auto" }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <h1 style={{ margin: 0, fontSize: 28, fontWeight: 700 }}>{mode === "edit" ? "Taslağı düzenle" : "Yeni brief"}</h1>
        <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: ui.muted }}>
          Taslak olarak kaydedip sonra yayınlayabilirsiniz. Yayınlandıktan sonra içerik değiştirilemez.
        </p>
      </div>

      {errorKeys.length > 0 ? (
        <Alert tone="error" title={`Brief kaydedilmedi. ${errorKeys.length} alanı düzeltin:`}>
          <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
            {errorKeys.map((k) => (
              <li key={k}>
                <a href={`#${FIELD_IDS[k]}`} style={{ color: "#FCA5A5" }}>
                  {FIELD_LABELS[k]}
                </a>
              </li>
            ))}
          </ul>
        </Alert>
      ) : null}
      {offline ? (
        <Alert
          tone="error"
          title="Sunucuya ulaşılamıyor."
          action={
            <button type="button" onClick={() => submit(submitting === "publish")} style={{ ...secondaryButton, minHeight: 44 }}>
              Tekrar dene
            </button>
          }
        >
          Girdiğiniz bilgiler korunuyor.
        </Alert>
      ) : null}
      {formError ? <Alert tone="error" title="İşlem reddedildi.">{formError}</Alert> : null}

      <form
        noValidate
        aria-busy={busy}
        onSubmit={(e) => {
          e.preventDefault();
          submit(mode === "create");
        }}
        style={{ ...card, display: "flex", flexDirection: "column", gap: 22, padding: 28 }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
            {label("f-title", "Başlık")}
            <span id="f-title-count" style={{ fontSize: 13, color: ui.muted }}>
              {values.title.trim().length} / {BRIEF_LIMITS.titleMax}
            </span>
          </div>
          <input id="f-title" type="text" value={values.title} onChange={(e) => set("title", e.target.value)} aria-invalid={!!errors.title} aria-describedby={describedBy("title", "f-title-count")} style={inputStyle(!!errors.title)} />
          {errorText("title")}
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {label("f-desc", "Açıklama")}
          <textarea id="f-desc" rows={5} value={values.description} onChange={(e) => set("description", e.target.value)} aria-invalid={!!errors.description} aria-describedby={describedBy("description", "f-desc-hint")} style={{ ...inputStyle(!!errors.description), height: "auto", padding: "12px 14px", lineHeight: 1.5, resize: "vertical" }} />
          {errorText("description")}
          <p id="f-desc-hint" style={{ margin: 0, fontSize: 13, color: ui.muted }}>10–5000 karakter. Hedef kitle, mesaj ve kanca beklentinizi yazın.</p>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 18 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 6, flex: "1 1 240px", minWidth: 0 }}>
            {label("f-cat", "Kategori")}
            <select id="f-cat" value={values.category} onChange={(e) => set("category", e.target.value as BriefCategory)} aria-invalid={!!errors.category} aria-describedby={describedBy("category")} style={inputStyle(!!errors.category)}>
              {Object.entries(CATEGORY_LABELS).map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
            {errorText("category")}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 6, flex: "1 1 240px", minWidth: 0 }}>
            {label("f-budget", "Bütçe (TL)")}
            <input id="f-budget" type="text" inputMode="decimal" value={values.budget} onChange={(e) => set("budget", e.target.value)} aria-invalid={!!errors.budgetCents} aria-describedby={describedBy("budgetCents", "f-budget-hint")} style={{ ...inputStyle(!!errors.budgetCents), fontVariantNumeric: "tabular-nums" }} />
            {errorText("budgetCents")}
            <p id="f-budget-hint" style={{ margin: 0, fontSize: 13, color: ui.muted }}>1 TL – 10.000.000 TL, kuruş dahil.</p>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {label("f-deadline", "Son teslim tarihi ve saati")}
          <input id="f-deadline" type="datetime-local" value={values.deadline} onChange={(e) => set("deadline", e.target.value)} aria-invalid={!!errors.deadline} aria-describedby={describedBy("deadline", "f-deadline-hint")} style={{ ...inputStyle(!!errors.deadline), colorScheme: "dark", maxWidth: 320 }} />
          {errorText("deadline")}
          <p id="f-deadline-hint" style={{ margin: 0, fontSize: 13, color: ui.muted }}>Yerel saatinizle. En erken 24 saat, en geç 365 gün sonrası.</p>
        </div>

        <fieldset id="f-guide" tabIndex={-1} aria-describedby={describedBy("guidelines")} style={{ margin: 0, padding: 0, border: 0, display: "flex", flexDirection: "column", gap: 10 }}>
          <legend style={{ padding: 0, marginBottom: 8, fontSize: 14, fontWeight: 500, color: "#E5E7EB" }}>
            Yönergeler <span style={{ color: ui.muted, fontWeight: 400 }}>(isteğe bağlı, {values.guidelines.length} / {BRIEF_LIMITS.guidelinesMax})</span>
          </legend>
          {values.guidelines.map((g, i) => (
            <div key={i} style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <label htmlFor={`f-guide-${i}`} className="bdm-sr">
                Yönerge {i + 1}
              </label>
              <input id={`f-guide-${i}`} type="text" value={g} onChange={(e) => set("guidelines", values.guidelines.map((x, j) => (j === i ? e.target.value : x)))} aria-invalid={!!errors.guidelines} aria-describedby={describedBy("guidelines")} style={{ ...inputStyle(!!errors.guidelines), flex: "1 1 auto", minWidth: 0, height: 44 }} />
              <button type="button" aria-label={`Yönerge ${i + 1}’i kaldır`} onClick={() => set("guidelines", values.guidelines.filter((_, j) => j !== i))} style={{ ...secondaryButton, width: 44, minHeight: 44, padding: 0 }}>
                ×
              </button>
            </div>
          ))}
          {errorText("guidelines")}
          <button type="button" disabled={values.guidelines.length >= BRIEF_LIMITS.guidelinesMax} onClick={() => set("guidelines", [...values.guidelines, ""])} style={{ ...secondaryButton, alignSelf: "flex-start", minHeight: 44, border: "1px dashed #4B5563", color: "#C7D2FE" }}>
            + Yönerge ekle
          </button>
        </fieldset>

        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12, paddingTop: 6, borderTop: `1px solid ${ui.border}` }}>
          <button type="button" onClick={onCancel} style={{ ...secondaryButton, border: 0, color: "#D1D5DB" }}>
            Vazgeç
          </button>
          <button type="button" disabled={busy} aria-disabled={busy} onClick={() => submit(false)} style={busy ? { ...secondaryButton, color: "#6B7280", cursor: "not-allowed" } : secondaryButton}>
            {submitting === "draft" ? "Kaydediliyor…" : "Taslak kaydet"}
          </button>
          {mode === "create" ? (
            <button type="submit" disabled={busy} aria-disabled={busy} style={busy ? busyButton : primaryButton}>
              {submitting === "publish" ? "Yayınlanıyor…" : "Yayınla"}
            </button>
          ) : null}
        </div>
      </form>
    </div>
  );
}
