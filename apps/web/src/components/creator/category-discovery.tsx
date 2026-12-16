"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { DISCOVERY_DAILY_LIMIT, type CategoryDiscovery as Category, type DiscoveredBrand, type DiscoveryResponse } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { discoveryApi, type DiscoveryApi } from "../../lib/creator-client";
import { isDenied } from "../../lib/workspaces-client";
import { Alert, busyButton, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0020: "İş birliğine uygun marka kategorileri" with brand discovery (designs `CxdDiscovery`,
   `CxdDiscoveryStates`, `CxdPhone`, version 1797461281-3c91). Every role reads the results; editors and
   managers search one category at a time and add a found brand through a filled-in brand form (taslak +
   onay). The server decides every rule (10 a day, one search per category, 90 seconds); this list only
   shows its answers. "Aranıyor" and the result are announced in one status region that is always there. */

/** what the brand form opens with (R-10): name, Instagram handle, website and category only */
export type BrandDraft = { name: string; instagram: string; website: string; category: string };

const SEARCHING = "Markalar aranıyor. Bu bir buçuk dakikaya kadar sürebilir.";
const RELOAD_CODES = new Set(["DISCOVERY_LIMIT", "DISCOVERY_RUNNING", "ANALYSIS_MISSING", "CATEGORY_NOT_FOUND", "DISCOVERY_DISCARDED"]);

type Failure = { code: string; message: string };
type Load = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; value: DiscoveryResponse };

interface CategoryDiscoveryProps {
  workspaceId: string;
  /** an editor or a manager: may search and add (R-9) */
  writer: boolean;
  api?: DiscoveryApi;
  onDenied: () => void;
  /** "Markaya git": the brand's page on the Markalar tab (R-8) */
  onOpenBrand?: (brandId: string) => void;
  /** "Marka olarak ekle": the brand form, filled in (R-10) */
  onAddBrand?: (draft: BrandDraft) => void;
}

const sr: React.CSSProperties = { position: "absolute", width: 1, height: 1, padding: 0, margin: -1, overflow: "hidden", clip: "rect(0,0,0,0)", whiteSpace: "nowrap", border: 0 };
const box: React.CSSProperties = {
  padding: "18px 20px",
  borderRadius: 14,
  background: ui.surface,
  border: `1px solid ${ui.border}`,
  display: "flex",
  flexDirection: "column",
  gap: 14,
  minWidth: 0,
};
const row: React.CSSProperties = { borderTop: `1px solid ${ui.border}`, paddingTop: 14, display: "flex", flexDirection: "column", gap: 10 };
const head: React.CSSProperties = { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" };
const small: React.CSSProperties = { margin: 0, fontSize: 13, color: ui.muted };
const info = { background: "#0F1D3A", border: "1px solid #1E40AF", color: "#BFDBFE" } as const;
const smallButton = (style: React.CSSProperties): React.CSSProperties => ({ ...style, minHeight: 44, fontSize: 14 });

/** "atlasaktif.example/hakkimizda" for "https://atlasaktif.example/hakkimizda" */
function shown(url: string): string {
  return url.replace(/^https:\/\//, "").replace(/\/$/, "");
}

function External({ href }: { href: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" style={{ color: ui.link, overflowWrap: "anywhere" }}>
      {shown(href)}
      <span style={sr}> (yeni sekmede açılır)</span>
    </a>
  );
}

function BrandCard({ brand, category, writer, onOpenBrand, onAddBrand }: { brand: DiscoveredBrand; category: string; writer: boolean; onOpenBrand?: (id: string) => void; onAddBrand?: (d: BrandDraft) => void }) {
  return (
    <li style={{ background: ui.bg, border: `1px solid ${ui.border}`, borderRadius: 12, padding: "14px 16px", display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
          <strong style={{ fontSize: 15 }}>{brand.name}</strong>
          <span style={{ fontSize: 13, color: ui.muted }}>
            {brand.instagram ? `@${brand.instagram}` : "Instagram adı bulunamadı"} · <External href={brand.website} />
          </span>
        </div>
        {brand.existingBrandId ? (
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span style={{ fontSize: 13, fontWeight: 600, color: "#A7F3D0", padding: "4px 10px", borderRadius: 999, border: "1px solid #065F46" }}>Markalarda var</span>
            {onOpenBrand && (
              <button type="button" onClick={() => onOpenBrand(brand.existingBrandId!)} style={{ ...smallButton(secondaryButton), border: 0, padding: 0, background: "transparent", color: ui.link, textDecoration: "underline" }}>
                Markaya git<span style={sr}> ({brand.name})</span>
              </button>
            )}
          </div>
        ) : (
          writer &&
          onAddBrand && (
            <button
              type="button"
              onClick={() => onAddBrand({ name: brand.name, instagram: brand.instagram ?? "", website: brand.website, category })}
              style={smallButton(primaryButton)}
            >
              Marka olarak ekle<span style={sr}> ({brand.name})</span>
            </button>
          )
        )}
      </div>
      <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: "#D1D5DB" }}>{brand.why}</p>
      <span style={{ fontSize: 13, color: ui.muted }}>
        Kaynaklar:{" "}
        {brand.sources.map((s, i) => (
          <React.Fragment key={s}>
            {i > 0 && " · "}
            <External href={s} />
          </React.Fragment>
        ))}
      </span>
    </li>
  );
}

export function CategoryDiscovery({ workspaceId, writer, api = discoveryApi, onDenied, onOpenBrand, onAddBrand }: CategoryDiscoveryProps) {
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [searching, setSearching] = useState<string | null>(null);
  const [failures, setFailures] = useState<Record<string, Failure>>({});
  const [announce, setAnnounce] = useState("");
  const busy = useRef(false);

  const read = useCallback(async () => {
    const res = await api.get(workspaceId);
    if (res.ok) setLoad({ status: "ready", value: res.data });
    else if (isDenied(res)) onDenied();
    else setLoad({ status: "error", message: res.message });
    return res;
  }, [api, workspaceId, onDenied]);

  useEffect(() => {
    void read();
  }, [read]);

  const search = async (category: string) => {
    if (busy.current) return;
    busy.current = true;
    setSearching(category);
    setFailures(({ [category]: _gone, ...rest }) => rest);
    setAnnounce(SEARCHING);
    const before = load.status === "ready" ? (load.value.categories.find((c) => c.category === category)?.result?.generatedAt ?? null) : null;
    const res = await api.search(workspaceId, category);
    busy.current = false;
    setSearching(null);
    const found = (data: DiscoveryResponse) => data.categories.find((c) => c.category === category)?.result ?? null;
    if (res.ok) {
      setLoad({ status: "ready", value: res.data });
      const result = found(res.data);
      setAnnounce(`${category}: ${result?.brands.length ?? 0} marka bulundu.`);
      return;
    }
    if (isDenied(res) && res.code !== "CATEGORY_NOT_FOUND") {
      setAnnounce("");
      onDenied();
      return;
    }
    if (res.code === "OFFLINE" || res.code === "BAD_RESPONSE") {
      // the answer was lost, not necessarily the search: what the server holds now decides
      const now = await read();
      const result = now.ok ? found(now.data) : null;
      if (result && result.generatedAt !== before) {
        setAnnounce(`${category}: ${result.brands.length} marka bulundu.`);
        return;
      }
    } else if (RELOAD_CODES.has(res.code)) {
      void read();
    }
    setAnnounce("");
    setFailures((f) => ({ ...f, [category]: { code: res.code, message: res.message } }));
  };

  const data = load.status === "ready" ? load.value : null;
  const remaining = data?.remainingToday ?? 0;
  const limitReached = data !== null && remaining === 0;

  const renderCategory = (c: Category) => {
    const failure = failures[c.category] ?? null;
    const mine = searching === c.category;
    const elsewhere = !mine && (c.running || failure?.code === "DISCOVERY_RUNNING");
    const canSearch = writer && !limitReached && !elsewhere && (searching === null || mine);
    const modelFailed = failure !== null && failure.code.startsWith("AI_");
    const result = c.result;
    return (
      <div key={c.category} style={row} data-testid="discovery-category">
        <div style={head}>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>{c.category}</h3>
          {mine ? (
            <button type="button" aria-disabled="true" style={smallButton(busyButton)}>Aranıyor…</button>
          ) : (
            canSearch && (
              <button type="button" onClick={() => void search(c.category)} style={smallButton(result ? secondaryButton : primaryButton)}>
                {result ? "Yeniden ara" : "Marka bul"}
                <span style={sr}> ({c.category})</span>
              </button>
            )
          )}
        </div>
        {mine && <p aria-hidden="true" style={{ margin: 0, fontSize: 14, color: "#C7D2FE" }}>{SEARCHING}</p>}
        {elsewhere && (
          <div role="alert" style={{ padding: "12px 14px", borderRadius: 10, ...info, fontSize: 14, lineHeight: 1.5 }}>
            Bu kategoride marka araması sürüyor. Bitince sayfayı yenileyin.
          </div>
        )}
        {failure && modelFailed && (
          <Alert tone="error" title="Marka araması yapılamadı." action={canSearch ? <button type="button" onClick={() => void search(c.category)} style={smallButton(secondaryButton)}>Tekrar dene</button> : undefined}>
            Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin.
          </Alert>
        )}
        {failure && failure.code === "DISCOVERY_NO_RESULTS" && (
          <div role="alert" style={{ padding: "12px 14px", borderRadius: 10, ...info, fontSize: 14, lineHeight: 1.5 }}>{failure.message}</div>
        )}
        {failure && !modelFailed && !["DISCOVERY_NO_RESULTS", "DISCOVERY_RUNNING", "DISCOVERY_LIMIT"].includes(failure.code) && (
          <Alert tone="error" title={failure.message} />
        )}
        {result && (
          <>
            <p style={small}>
              {result.generatedBy} aradı · {formatDateTime(result.generatedAt)} · {result.brands.length} marka
            </p>
            <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}>
              {result.brands.map((b) => (
                <BrandCard key={b.name} brand={b} category={c.category} writer={writer} onOpenBrand={onOpenBrand} onAddBrand={onAddBrand} />
              ))}
            </ul>
          </>
        )}
      </div>
    );
  };

  return (
    <section data-testid="category-discovery" aria-labelledby="cd-title" style={box}>
      <p role="status" style={sr}>{announce}</p>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 16, flexWrap: "wrap" }}>
        <h3 id="cd-title" style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>İş birliğine uygun marka kategorileri</h3>
        {writer && data !== null && (
          <span style={{ fontSize: 13, color: ui.muted }}>Bugün kalan arama: {remaining} / {DISCOVERY_DAILY_LIMIT}</span>
        )}
      </div>
      {writer && (
        <p style={small}>Bir kategoride "Marka bul" deyin; AI web'de bu kategoride Türkiye'de satış yapan markaları kaynaklarıyla bulur.</p>
      )}
      {load.status === "loading" && <p style={{ margin: 0, color: ui.muted, fontSize: 14 }}>Kategoriler yükleniyor…</p>}
      {load.status === "error" && (
        <Alert tone="error" title="Kategoriler yüklenemedi." action={<button type="button" onClick={() => { setLoad({ status: "loading" }); void read(); }} style={secondaryButton}>Tekrar dene</button>}>
          {load.message}
        </Alert>
      )}
      {writer && limitReached && (
        <div role="alert" style={{ padding: "12px 14px", borderRadius: 10, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 14, lineHeight: 1.5 }}>
          <strong>Bugünkü 10 arama hakkı doldu.</strong> Yarın (Türkiye saatiyle 00:00'dan sonra) yeniden arayabilirsiniz.
        </div>
      )}
      {data?.categories.map(renderCategory)}
      {!writer && data !== null && <p style={small}>Marka aramasını ve eklemeyi Editör ya da Yönetici yapabilir.</p>}
    </section>
  );
}
