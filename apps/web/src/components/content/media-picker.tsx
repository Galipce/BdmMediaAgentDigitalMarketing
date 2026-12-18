"use client";

import React from "react";
import { formatBytes, formatDuration, type MediaItem } from "@bdm/shared";
import { secondaryButton, ui } from "../ui";

/* Spec 0023 (plan L-4): choosing media from the company's library for a post — several at once, in an
   order the keyboard can change (Yukarı / Aşağı). The media name is the text alternative of each item. */

interface MediaPickerProps {
  media: MediaItem[];
  selected: string[];
  max: number;
  onChange: (ids: string[]) => void;
  disabled?: boolean;
}

const row: React.CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: 10,
  padding: "8px 10px",
  borderRadius: 8,
  border: `1px solid ${ui.border}`,
  background: ui.panel,
  fontSize: 14,
};
const small: React.CSSProperties = { ...secondaryButton, minHeight: 32, padding: "0 10px", fontSize: 12 };

function facts(m: MediaItem): string {
  const parts = [m.kind === "image" ? "Görsel" : "Video", formatBytes(m.sizeBytes)];
  if (m.kind === "video" && m.durationSeconds != null) parts.push(formatDuration(m.durationSeconds));
  return parts.join(" · ");
}

export function MediaPicker({ media, selected, max, onChange, disabled }: MediaPickerProps) {
  const byId = new Map(media.map((m) => [m.id, m]));
  const chosen = selected.map((id) => byId.get(id)).filter((m): m is MediaItem => m !== undefined);
  const toggle = (id: string) =>
    onChange(selected.includes(id) ? selected.filter((s) => s !== id) : selected.length < max ? [...selected, id] : selected);
  const move = (index: number, by: -1 | 1) => {
    const next = [...selected];
    const target = index + by;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target]!, next[index]!];
    onChange(next);
  };

  return (
    <div style={{ display: "grid", gap: 12 }} data-testid="media-picker">
      {chosen.length > 0 && (
        <ol aria-label="Seçilen medya (sıralı)" style={{ margin: 0, padding: 0, listStyle: "none", display: "grid", gap: 6 }}>
          {chosen.map((m, i) => (
            <li key={m.id} style={{ ...row, borderColor: ui.primary }}>
              <span style={{ color: ui.muted, width: 22 }}>{i + 1}.</span>
              <span style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>{m.name}</span>
              <span style={{ color: ui.muted, fontSize: 12 }}>{facts(m)}</span>
              <button type="button" style={small} disabled={disabled || i === 0} onClick={() => move(i, -1)} aria-label={`${m.name}: yukarı taşı`}>
                Yukarı
              </button>
              <button type="button" style={small} disabled={disabled || i === chosen.length - 1} onClick={() => move(i, 1)} aria-label={`${m.name}: aşağı taşı`}>
                Aşağı
              </button>
            </li>
          ))}
        </ol>
      )}
      <fieldset style={{ border: 0, margin: 0, padding: 0, display: "grid", gap: 6, maxHeight: 260, overflowY: "auto" }}>
        <legend style={{ fontSize: 13, color: ui.muted, marginBottom: 6 }}>
          Medya kütüphanesi ({selected.length} / {max} seçildi)
        </legend>
        {media.length === 0 && <p style={{ margin: 0, color: ui.muted, fontSize: 14 }}>Medya kütüphanesinde dosya yok. Önce Medya sekmesinden yükleyin.</p>}
        {media.map((m) => (
          <label key={m.id} style={{ ...row, cursor: disabled ? "default" : "pointer" }}>
            <input
              type="checkbox"
              checked={selected.includes(m.id)}
              disabled={disabled || (!selected.includes(m.id) && selected.length >= max)}
              onChange={() => toggle(m.id)}
              style={{ width: 18, height: 18 }}
            />
            <span style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>{m.name}</span>
            <span style={{ color: ui.muted, fontSize: 12 }}>{facts(m)}</span>
          </label>
        ))}
      </fieldset>
    </div>
  );
}
