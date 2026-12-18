"use client";

import React, { useEffect, useState } from "react";
import {
  BRAND_VOICE_AVOID_MAX,
  BRAND_VOICE_EXAMPLES_MAX,
  BRAND_VOICE_TONE_MAX,
  type BrandVoice as Voice,
  type Workspace,
} from "@bdm/shared";
import { contentApi, type ContentApi } from "../../lib/content-client";
import { Alert, inputStyle, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0023 R-1, AC-1 (design `States`, left): the brand voice. Only a manager edits; editors and
   viewers read it. An empty voice is fine — the AI then writes warm, plain Turkish. */

interface BrandVoiceProps {
  workspace: Workspace;
  api?: ContentApi;
  onBack: () => void;
}

export function BrandVoice({ workspace, api = contentApi, onBack }: BrandVoiceProps) {
  const [voice, setVoice] = useState<Voice | null>(null);
  const [tone, setTone] = useState("");
  const [avoid, setAvoid] = useState("");
  const [examples, setExamples] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void api.voice(workspace.id).then((res) => {
      if (!res.ok) return setError(res.message);
      setVoice(res.data.brandVoice);
      setTone(res.data.brandVoice.tone);
      setAvoid(res.data.brandVoice.avoid);
      setExamples(res.data.brandVoice.examples);
    });
  }, [api, workspace.id]);

  const save = async () => {
    setBusy(true);
    setError(null);
    setSaved("");
    const res = await api.saveVoice(workspace.id, { tone, avoid, examples: examples.filter((e) => e.trim()) });
    setBusy(false);
    if (!res.ok) return setError(res.message);
    setVoice(res.data.brandVoice);
    setExamples(res.data.brandVoice.examples);
    setSaved("Marka sesi kaydedildi.");
  };

  const canEdit = voice?.canEdit === true;
  const area = (id: string, label: string, value: string, set: (v: string) => void, max: number, rows: number) => (
    <label htmlFor={id} style={{ display: "grid", gap: 6, fontSize: 13, color: "#D1D5DB" }}>
      {label}
      <textarea id={id} rows={rows} value={value} maxLength={max} readOnly={!canEdit} onChange={(e) => set(e.target.value)}
        style={{ ...inputStyle(false), resize: "vertical", fontSize: 14, lineHeight: 1.5 }} />
    </label>
  );

  return (
    <section aria-labelledby="bv-title" data-testid="brand-voice" style={{ display: "grid", gap: 14, maxWidth: 640 }}>
      <button type="button" onClick={onBack} style={{ ...secondaryButton, justifySelf: "start", minHeight: 36 }}>
        ← İçerik
      </button>
      <h2 id="bv-title" style={{ margin: 0, fontSize: 20 }}>Marka sesi</h2>
      <p style={{ margin: 0, color: ui.muted, fontSize: 13 }}>
        AI her taslakta bunu kullanır. Boş bırakılırsa sıcak ve sade bir Türkçe yazar. {canEdit ? "" : "Yalnızca Yönetici düzenler."}
      </p>
      <div role="status" data-testid="bv-live" style={{ fontSize: 13, color: "#6EE7B7", minHeight: 18 }}>{saved}</div>
      {error && <Alert tone="error" title="Marka sesi">{error}</Alert>}
      {voice && (
        <>
          {area("bv-tone", "Ton", tone, setTone, BRAND_VOICE_TONE_MAX, 3)}
          {area("bv-avoid", "Kaçınılacaklar", avoid, setAvoid, BRAND_VOICE_AVOID_MAX, 2)}
          <fieldset style={{ border: 0, margin: 0, padding: 0, display: "grid", gap: 8 }}>
            <legend style={{ fontSize: 13, color: "#D1D5DB", marginBottom: 6 }}>Örnek gönderiler (en fazla {BRAND_VOICE_EXAMPLES_MAX})</legend>
            {examples.map((ex, i) => (
              <div key={i} style={{ display: "flex", gap: 8 }}>
                <textarea aria-label={`Örnek gönderi ${i + 1}`} rows={2} value={ex} readOnly={!canEdit}
                  onChange={(e) => setExamples(examples.map((x, j) => (j === i ? e.target.value : x)))}
                  style={{ ...inputStyle(false), flex: 1, resize: "vertical", fontSize: 13 }} />
                {canEdit && (
                  <button type="button" style={{ ...secondaryButton, minHeight: 36 }} aria-label={`Örnek gönderi ${i + 1}: kaldır`}
                    onClick={() => setExamples(examples.filter((_, j) => j !== i))}>
                    Kaldır
                  </button>
                )}
              </div>
            ))}
            {canEdit && examples.length < BRAND_VOICE_EXAMPLES_MAX && (
              <button type="button" style={{ ...secondaryButton, justifySelf: "start" }} onClick={() => setExamples([...examples, ""])}>
                + Örnek ekle
              </button>
            )}
            {!canEdit && examples.length === 0 && <p style={{ margin: 0, color: ui.muted, fontSize: 13 }}>Örnek gönderi yok.</p>}
          </fieldset>
          {canEdit && (
            <button type="button" style={{ ...primaryButton, justifySelf: "start" }} disabled={busy} onClick={() => void save()}>
              {busy ? "Kaydediliyor…" : "Kaydet"}
            </button>
          )}
        </>
      )}
    </section>
  );
}
