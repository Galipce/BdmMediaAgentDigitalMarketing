"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import type { CreatorAnalysisResponse, InstagramConnection, InstagramReturn, Workspace } from "@bdm/shared";
import {
  creatorApi,
  discoveryApi,
  goToInstagram,
  instagramApi,
  isInstagramConsentUrl,
  type CreatorApi,
  type InstagramApi,
  type DiscoveryApi,
} from "../../lib/creator-client";
import { isDenied } from "../../lib/workspaces-client";
import { Alert, secondaryButton, ui } from "../ui";
import { AnalysisView, type AnalysisError } from "./analysis-view";
import { CategoryDiscovery, type BrandDraft } from "./category-discovery";
import { CreatorBrands } from "./creator-brands";
import { DisconnectDialog } from "./disconnect-dialog";
import { InstagramConnectionCard } from "./instagram-connection";

/* Spec 0018: the "Creator x Marka" tab of a creator workspace. The Instagram connection on top, the
   creator analysis under it; spec 0019 adds "Markalar ve öneriler" below (design `CxmBrands`). The
   server decides every rule; the screen only shows its answers. */

interface CreatorPanelProps {
  workspace: Workspace;
  /** what the Instagram callback said when the panel was opened by it (AC-1) */
  returned?: InstagramReturn | null;
  /** the panel has taken `returned`; it is said once, not again on the next visit (review L-2) */
  onReturnShown?: () => void;
  onDenied: () => void;
  igApi?: InstagramApi;
  analysisApi?: CreatorApi;
  navigate?: (url: string) => void;
  now?: () => Date;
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
  returned = null,
  onReturnShown,
  onDenied,
  igApi = instagramApi,
  analysisApi = creatorApi,
  navigate = goToInstagram,
  now = () => new Date(),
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
  const [notice, setNotice] = useState<InstagramReturn | null>(returned);
  const [connecting, setConnecting] = useState(false);
  const [connError, setConnError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [removed, setRemoved] = useState(false);
  const [starting, setStarting] = useState(false);
  const [analysisError, setAnalysisError] = useState<AnalysisError | null>(null);
  const removeRef = useRef<HTMLButtonElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const startingRef = useRef(false);
  const removingRef = useRef(false);
  const [refocus, setRefocus] = useState(0);
  useEffect(() => {
    if (returned) onReturnShown?.();
  }, [returned, onReturnShown]);
  // after the new screen is drawn: the opener if it is still there, else the page title
  useEffect(() => {
    if (refocus > 0) (removeRef.current ?? titleRef.current)?.focus();
  }, [refocus]);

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

  const connect = async () => {
    if (connecting) return;
    setConnecting(true);
    setNotice(null);
    setRemoved(false);
    setConnError(null);
    const res = await igApi.connect(ws);
    if (res.ok && isInstagramConsentUrl(res.data.authorizationUrl)) {
      navigate(res.data.authorizationUrl);
      return; // the page leaves for Instagram; "Yönlendiriliyor…" stays until then
    }
    setConnecting(false);
    if (res.ok) setConnError("Instagram giriş ekranı açılamadı. Lütfen tekrar deneyin.");
    else if (isDenied(res)) onDenied();
    else setConnError(res.message);
  };

  const remove = async () => {
    if (removingRef.current) return;
    removingRef.current = true;
    setRemoving(true);
    setConnError(null);
    const res = await igApi.remove(ws);
    removingRef.current = false;
    setRemoving(false);
    setConfirming(false);
    if (res.ok) {
      setConn({ status: "ready", value: res.data.connection });
      setNotice(null);
      setRemoved(true);
      setAnalysisError(null);
      void loadAnalysis();
    } else if (isDenied(res)) onDenied();
    else setConnError(res.message);
    // the dialog is gone, and so may be the button that opened it
    setRefocus((n) => n + 1);
  };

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
        <h1 ref={titleRef} id="cxm-title" tabIndex={-1} style={{ margin: 0, fontSize: 28, fontWeight: 700 }}>Creator x Marka</h1>
        <p style={{ margin: 0, fontSize: 14, color: ui.muted }}>{workspace.name} · Instagram analizi ve markalarla iş birliği</p>
      </div>

      {conn.status === "loading" && <p role="status" style={{ color: ui.muted, margin: 0 }}>Instagram bağlantısı yükleniyor…</p>}
      {conn.status === "error" && (
        <Alert tone="error" title="Instagram bağlantısı yüklenemedi." action={<button type="button" onClick={() => { setConn({ status: "loading" }); void loadConnection(); }} style={secondaryButton}>Tekrar dene</button>}>
          {conn.message}
        </Alert>
      )}
      {removed && (
        <p role="status" style={{ margin: 0, padding: "12px 14px", borderRadius: 10, background: "#062A1E", border: "1px solid #047857", color: "#A7F3D0", fontSize: 14 }}>
          Instagram bağlantısı ve creator analizi silindi.
        </p>
      )}
      {connection && (
        <InstagramConnectionCard
          connection={connection}
          manager={manager}
          returned={notice}
          connecting={connecting}
          error={connError}
          now={now()}
          onConnect={() => void connect()}
          onRemove={() => setConfirming(true)}
          removeRef={removeRef}
        />
      )}

      {connection && connection.status !== "not_linked" && (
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

      {confirming && connection?.username && (
        <DisconnectDialog
          username={connection.username}
          removing={removing}
          onCancel={() => {
            setConfirming(false);
            setRefocus((n) => n + 1);
          }}
          onConfirm={() => void remove()}
        />
      )}
    </section>
  );
}
