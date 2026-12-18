"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import type { CreatorAnalysisResponse, InstagramConnection, Workspace } from "@bdm/shared";
import { creatorApi, discoveryApi, instagramApi, type CreatorApi, type InstagramApi, type DiscoveryApi } from "../../lib/creator-client";
import { isDenied } from "../../lib/workspaces-client";
import { Alert, secondaryButton, ui } from "../ui";
import { AnalysisView, type AnalysisError } from "./analysis-view";
import { CategoryDiscovery, type BrandDraft } from "./category-discovery";
import { CreatorBrands } from "./creator-brands";
import { InstagramStatus, hasInstagram } from "./instagram-connection";

/* Spec 0018: the "Creator x Marka" tab of a creator workspace. The Instagram connection on top, the
   creator analysis under it; spec 0019 adds "Markalar ve öneriler" below (design `CxmBrands`). The
   server decides every rule; the screen only shows its answers.
   Spec 0022 R-11: the connection is made and removed on Ayarlar › Bağlı hesaplar; here only its state. */

interface CreatorPanelProps {
  workspace: Workspace;
  onDenied: () => void;
  igApi?: InstagramApi;
  analysisApi?: CreatorApi;
  now?: () => Date;
  /** spec 0022: the manager's way to Ayarlar › Bağlı hesaplar */
  onOpenSettings?: () => void;
  /** spec 0019: a brand's page on the Markalar tab; adding a brand there */
  onOpenBrand?: (brandId: string) => void;
  onAddBrand?: () => void;
  /** spec 0020: a found brand opens the brand form filled in */
  onAddDiscovered?: (draft: BrandDraft) => void;
  discoveryApi?: DiscoveryApi;
}

type Load<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; value: T };

export function CreatorPanel({
  workspace,
  onDenied,
  igApi = instagramApi,
  analysisApi = creatorApi,
  now = () => new Date(),
  onOpenSettings,
  onOpenBrand,
  onAddBrand,
  onAddDiscovered,
  discoveryApi: discovery = discoveryApi,
}: CreatorPanelProps) {
  const ws = workspace.id;
  const manager = workspace.role === "manager";
  const writer = manager || workspace.role === "editor";
  const [conn, setConn] = useState<Load<InstagramConnection>>({ status: "loading" });
  const [analysis, setAnalysis] = useState<Load<CreatorAnalysisResponse>>({ status: "loading" });
  const [starting, setStarting] = useState(false);
  const [analysisError, setAnalysisError] = useState<AnalysisError | null>(null);
  const startingRef = useRef(false);

  const loadConnection = useCallback(async () => {
    const res = await igApi.get(ws);
    if (res.ok) setConn({ status: "ready", value: res.data.connection });
    else if (isDenied(res)) onDenied();
    else setConn({ status: "error", message: res.message });
  }, [igApi, ws, onDenied]);

  const loadAnalysis = useCallback(async () => {
    const res = await analysisApi.get(ws);
    if (res.ok) setAnalysis({ status: "ready", value: res.data });
    else if (isDenied(res)) onDenied();
    else setAnalysis({ status: "error", message: res.message });
  }, [analysisApi, ws, onDenied]);

  useEffect(() => {
    void loadConnection();
    void loadAnalysis();
  }, [loadConnection, loadAnalysis]);

  const start = async () => {
    if (startingRef.current) return;
    startingRef.current = true;
    setStarting(true);
    setAnalysisError(null);
    const before = analysis.status === "ready" ? (analysis.value.analysis?.generatedAt ?? null) : null;
    const res = await analysisApi.start(ws);
    startingRef.current = false;
    setStarting(false);
    if (res.ok) {
      setAnalysis({ status: "ready", value: res.data });
      return;
    }
    if (isDenied(res)) {
      onDenied();
      return;
    }
    if (res.code === "OFFLINE" || res.code === "BAD_RESPONSE") {
      // A-5: the answer was lost, not necessarily the analysis; what the server holds now decides
      const now = await analysisApi.get(ws);
      if (now.ok) {
        setAnalysis({ status: "ready", value: now.data });
        const after = now.data.analysis?.generatedAt ?? null;
        if (after !== null && after !== before) return; // it was made after all
      } else if (isDenied(now)) {
        onDenied(); // review 2 L-1: the role or session went away meanwhile
        return;
      }
      setAnalysisError({ code: res.code, message: res.message, unknown: true });
      return;
    }
    setAnalysisError({ code: res.code, message: res.message });
    if (res.code === "ANALYSIS_LIMIT" || res.code === "ANALYSIS_RUNNING") void loadAnalysis();
    if (res.code === "INSTAGRAM_BROKEN" || res.code === "INSTAGRAM_NOT_LINKED") void loadConnection();
  };

  const connection = conn.status === "ready" ? conn.value : null;
  const data = analysis.status === "ready" ? analysis.value : null;

  return (
    <section data-testid="creator-panel" aria-labelledby="cxm-title" style={{ display: "flex", flexDirection: "column", gap: 16, maxWidth: 720, width: "100%", margin: "0 auto", textAlign: "left" }}>
      <style>{`.cxm-tiles{grid-template-columns:repeat(4,minmax(0,1fr))}
@media (max-width: 640px){.cxm-tiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
[data-testid="creator-panel"] button:focus-visible,[data-testid="creator-panel"] a:focus-visible{outline:3px solid #A5B4FC;outline-offset:2px}`}</style>
      <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <h1 id="cxm-title" tabIndex={-1} style={{ margin: 0, fontSize: 28, fontWeight: 700 }}>Creator x Marka</h1>
        <p style={{ margin: 0, fontSize: 14, color: ui.muted }}>{workspace.name} · Instagram analizi ve markalarla iş birliği</p>
      </div>

      {conn.status === "loading" && <p role="status" style={{ color: ui.muted, margin: 0 }}>Instagram bağlantısı yükleniyor…</p>}
      {conn.status === "error" && (
        <Alert tone="error" title="Instagram bağlantısı yüklenemedi." action={<button type="button" onClick={() => { setConn({ status: "loading" }); void loadConnection(); }} style={secondaryButton}>Tekrar dene</button>}>
          {conn.message}
        </Alert>
      )}
      {connection && <InstagramStatus connection={connection} manager={manager} now={now()} onOpenSettings={onOpenSettings} />}

      {connection && hasInstagram(connection) && (
        <>
          {analysis.status === "loading" && <p role="status" style={{ color: ui.muted, margin: 0 }}>Creator analizi yükleniyor…</p>}
          {analysis.status === "error" && (
            <Alert tone="error" title="Creator analizi yüklenemedi." action={<button type="button" onClick={() => { setAnalysis({ status: "loading" }); void loadAnalysis(); }} style={secondaryButton}>Tekrar dene</button>}>
              {analysis.message}
            </Alert>
          )}
          {data && (
            <AnalysisView
              analysis={data.analysis}
              remaining={data.remainingToday}
              running={data.running}
              writer={writer && connection.status === "linked"}
              starting={starting}
              error={analysisError}
              onStart={() => void start()}
              categoriesSlot={
                data.analysis ? (
                  <CategoryDiscovery
                    key={data.analysis.generatedAt}
                    workspaceId={ws}
                    writer={writer}
                    api={discovery}
                    onDenied={onDenied}
                    onOpenBrand={onOpenBrand}
                    onAddBrand={onAddDiscovered}
                  />
                ) : undefined
              }
            />
          )}
        </>
      )}

      {connection && <CreatorBrands workspaceId={ws} api={analysisApi} onDenied={onDenied} onOpenBrand={onOpenBrand} onAddBrand={onAddBrand} />}

    </section>
  );
}
