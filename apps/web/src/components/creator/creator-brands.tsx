"use client";

import React, { useCallback, useEffect, useState } from "react";
import type { CreatorBrandRow } from "@bdm/shared";
import { creatorApi, type CreatorApi } from "../../lib/creator-client";
import { isDenied } from "../../lib/workspaces-client";
import { Alert, card, secondaryButton, ui } from "../ui";

/* Spec 0019: "Markalar ve öneriler" under the creator analysis on the Creator x Marka tab (design
   `CxmBrands`, version 1797369856-e53c). Each brand with its proposal state; a brand's proposal is
   prepared on its own page. Every role reads it. */

const DAY_TIME = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

interface CreatorBrandsProps {
  workspaceId: string;
  api?: CreatorApi;
  onDenied: () => void;
  onOpenBrand?: (brandId: string) => void;
  onAddBrand?: () => void;
}

type Load = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; rows: CreatorBrandRow[] };

const linkButton: React.CSSProperties = {
  ...secondaryButton,
  border: 0,
  padding: 0,
  minHeight: 0,
  background: "transparent",
  color: ui.link,
  textAlign: "left",
};

export function proposalState(row: CreatorBrandRow): { text: string; color: string } {
  if (row.proposalAt === null) return { text: "Öneri yok", color: ui.muted };
  if (row.basedOnPreviousAnalysis) return { text: "Öneri var · önceki analize dayanıyor", color: "#FCD34D" };
  return { text: `Öneri var · ${DAY_TIME.format(new Date(row.proposalAt))}`, color: "#A7F3D0" };
}

export function CreatorBrands({ workspaceId, api = creatorApi, onDenied, onOpenBrand, onAddBrand }: CreatorBrandsProps) {
  const [load, setLoad] = useState<Load>({ status: "loading" });

  const read = useCallback(async () => {
    const res = await api.brands(workspaceId);
    if (res.ok) setLoad({ status: "ready", rows: res.data.brands });
    else if (isDenied(res)) onDenied();
    else setLoad({ status: "error", message: res.message });
  }, [api, workspaceId, onDenied]);

  useEffect(() => {
    void read();
  }, [read]);

  return (
    <section data-testid="creator-brands" aria-labelledby="cb-title" style={{ ...card, display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <h2 id="cb-title" style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>Markalar ve öneriler</h2>
        {load.status === "ready" && load.rows.length > 0 && (
          <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>Bir markaya özel öneri, markanın sayfasında hazırlanır.</p>
        )}
      </div>
      {load.status === "loading" && <p style={{ margin: 0, color: ui.muted, fontSize: 14 }}>Markalar yükleniyor…</p>}
      {load.status === "error" && (
        <Alert tone="error" title="Markalar yüklenemedi." action={<button type="button" onClick={() => { setLoad({ status: "loading" }); void read(); }} style={secondaryButton}>Tekrar dene</button>}>
          {load.message}
        </Alert>
      )}
      {load.status === "ready" && load.rows.length === 0 && (
        <>
          <p style={{ margin: 0, fontSize: 14, color: "#D1D5DB" }}>Henüz marka yok. Öneri hazırlamak için önce bir marka ekleyin.</p>
          {onAddBrand && (
            <button type="button" onClick={onAddBrand} style={{ ...linkButton, fontSize: 14, textDecoration: "underline", alignSelf: "flex-start" }}>
              Markalar sekmesinde marka ekle
            </button>
          )}
        </>
      )}
      {load.status === "ready" && load.rows.length > 0 && (
        <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column" }}>
          {load.rows.map((row) => {
            const state = proposalState(row);
            return (
              <li key={row.id} style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "4px 16px", padding: "12px 0", borderTop: `1px solid ${ui.border}` }}>
                {onOpenBrand ? (
                  <button type="button" onClick={() => onOpenBrand(row.id)} style={{ ...linkButton, fontSize: 15, fontWeight: 600, minHeight: 44 }}>
                    {row.name}
                  </button>
                ) : (
                  <span style={{ fontSize: 15, fontWeight: 600 }}>{row.name}</span>
                )}
                <span style={{ fontSize: 13, color: state.color }}>{state.text}</span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
