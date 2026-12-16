"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { PROPOSAL_DAILY_LIMIT, type BrandProposalResponse } from "@bdm/shared";
import { formatDate, formatDateTime } from "../../lib/brands-client";
import { proposalApi, type ProposalApi } from "../../lib/creator-client";
import { isDenied } from "../../lib/workspaces-client";
import { Alert, busyButton, card, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0019: the "İş birliği önerisi" section of a brand page (design `Main` and the nine states of
   `ProposalStates`, version 1797369856-e53c). Editors and managers prepare it, every role reads it; the
   server decides every rule (analysis needed, 10 a day, one at a time, 60 seconds) and the card only
   shows its answers. "Hazırlanıyor" and the result are announced in one status region. */

const warn = { bg: "#2A1F0A", bd: "#92400E", fg: "#FCD34D" } as const;
const PREPARING = "Öneri hazırlanıyor. Bu bir dakikaya kadar sürebilir.";

type Failure = { code: string; message: string };
type Load = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; value: BrandProposalResponse };

interface ProposalCardProps {
  workspaceId: string;
  brandId: string;
  /** an editor or a manager: may prepare (AC-10) */
  writer: boolean;
  api?: ProposalApi;
  onDenied: () => void;
  /** state 1: go to the Creator x Marka tab to start the analysis */
  onOpenCreator?: () => void;
  /** the brand's proposal time after a load or a new proposal (the drafts' "Öneriye dayandır") */
  onProposal?: (at: string | null) => void;
}

const sr: React.CSSProperties = { position: "absolute", width: 1, height: 1, padding: 0, margin: -1, overflow: "hidden", clip: "rect(0,0,0,0)", whiteSpace: "nowrap", border: 0 };

export function ProposalCard({ workspaceId, brandId, writer, api = proposalApi, onDenied, onOpenCreator, onProposal }: ProposalCardProps) {
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [preparing, setPreparing] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [announce, setAnnounce] = useState("");
  const busy = useRef(false);

  const accept = useCallback(
    (value: BrandProposalResponse) => {
      setLoad({ status: "ready", value });
      onProposal?.(value.proposal?.generatedAt ?? null);
    },
    [onProposal],
  );

  const read = useCallback(async () => {
    const res = await api.get(workspaceId, brandId);
    if (res.ok) accept(res.data);
    else if (isDenied(res)) onDenied();
    else setLoad({ status: "error", message: res.message });
    return res;
  }, [api, workspaceId, brandId, accept, onDenied]);

  useEffect(() => {
    void read();
  }, [read]);

  const prepare = async () => {
    if (busy.current) return;
    busy.current = true;
    setPreparing(true);
    setFailure(null);
    setAnnounce(PREPARING);
    const before = load.status === "ready" ? (load.value.proposal?.generatedAt ?? null) : null;
    const res = await api.prepare(workspaceId, brandId);
    busy.current = false;
    setPreparing(false);
    if (res.ok) {
      accept(res.data);
      setAnnounce("Öneri hazırlandı.");
      return;
    }
    if (isDenied(res)) {
      setAnnounce("");
      onDenied();
      return;
    }
    if (res.code === "OFFLINE" || res.code === "BAD_RESPONSE") {
      // the answer was lost, not necessarily the proposal: what the server holds now decides
      const now = await read();
      if (now.ok && now.data.proposal && now.data.proposal.generatedAt !== before) {
        setAnnounce("Öneri hazırlandı.");
        return;
      }
    } else if (["PROPOSAL_LIMIT", "PROPOSAL_RUNNING", "ANALYSIS_MISSING", "PROPOSAL_DISCARDED"].includes(res.code)) {
      void read();
    }
    setAnnounce("");
    setFailure({ code: res.code, message: res.message });
  };

  const data = load.status === "ready" ? load.value : null;
  const proposal = data?.proposal ?? null;
  const remaining = data?.remainingToday ?? 0;
  const noAnalysis = data !== null && data.analysisGeneratedAt === null;
  const limitReached = data !== null && remaining === 0;
  const runningElsewhere = !preparing && (data?.running === true || failure?.code === "PROPOSAL_RUNNING");
  const canPrepare = writer && data !== null && !noAnalysis && !limitReached && !runningElsewhere;
  const modelFailed = failure !== null && failure.code.startsWith("AI_");
  const otherFailure = failure !== null && !modelFailed && !["PROPOSAL_LIMIT", "PROPOSAL_RUNNING", "ANALYSIS_MISSING"].includes(failure.code);

  const remainingLine = writer && data !== null && !noAnalysis && (
    <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>
      {proposal ? "Bugün kalan öneri hakkı" : "Bugün kalan"}: {remaining} / {PROPOSAL_DAILY_LIMIT}
    </p>
  );

  return (
    <section data-testid="proposal-card" aria-labelledby="pr-title" style={{ ...card, display: "flex", flexDirection: "column", gap: 14 }}>
      <p role="status" style={announce === PREPARING ? { margin: 0, fontSize: 14, color: "#C7D2FE" } : sr}>
        {announce}
      </p>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
          <h2 id="pr-title" style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>İş birliği önerisi</h2>
          {proposal && (
            <p data-testid="proposal-meta" style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>
              {proposal.generatedBy ?? ""} hazırladı · {formatDateTime(proposal.generatedAt)} · {formatDate(proposal.analysisGeneratedAt)} tarihli creator analizine dayanır
            </p>
          )}
        </div>
        {proposal && canPrepare && (
          <button type="button" onClick={() => void prepare()} aria-disabled={preparing} style={preparing ? { ...busyButton, minHeight: 44 } : { ...secondaryButton, minHeight: 44 }}>
            {preparing ? "Hazırlanıyor…" : "Öneriyi yenile"}
          </button>
        )}
      </div>

      {load.status === "loading" && <p style={{ margin: 0, color: ui.muted, fontSize: 14 }}>Öneri yükleniyor…</p>}
      {load.status === "error" && (
        <Alert tone="error" title="Öneri yüklenemedi." action={<button type="button" onClick={() => { setLoad({ status: "loading" }); void read(); }} style={secondaryButton}>Tekrar dene</button>}>
          {load.message}
        </Alert>
      )}

      {/* 1 · no analysis */}
      {noAnalysis && !proposal && (
        <>
          <div style={{ padding: "12px 14px", borderRadius: 10, background: ui.infoBg, border: `1px solid ${ui.infoBd}`, color: ui.infoFg, fontSize: 14, lineHeight: 1.5 }}>
            Önce creator analizini başlatın. Öneri, creator analizindeki sayılara dayanır.
          </div>
          {onOpenCreator && (
            <button type="button" onClick={onOpenCreator} style={{ ...secondaryButton, border: 0, padding: 0, minHeight: 0, alignSelf: "flex-start", color: ui.link, textDecoration: "underline", fontSize: 14 }}>
              Creator x Marka sekmesine git
            </button>
          )}
        </>
      )}

      {/* 5 · the analysis is older than 30 days: a warning, never a block */}
      {data?.analysisOld && !noAnalysis && (
        <div data-testid="proposal-old" style={{ padding: "12px 14px", borderRadius: 10, background: warn.bg, border: `1px solid ${warn.bd}`, color: warn.fg, fontSize: 14, lineHeight: 1.5 }}>
          Analiz 30 günden eski; önce yenilemeyi düşünün.
        </div>
      )}

      {/* 6 · the analysis was refreshed since this proposal */}
      {proposal?.basedOnPreviousAnalysis && (
        <div style={{ padding: "12px 14px", borderRadius: 10, background: ui.infoBg, border: `1px solid ${ui.infoBd}`, color: ui.infoFg, fontSize: 14, lineHeight: 1.5 }}>
          Öneri önceki analize dayanıyor. Güncel analizle yeniden hazırlayabilirsiniz.
        </div>
      )}

      {/* 7 · the day's 10 are used */}
      {limitReached && writer && !noAnalysis && (
        <Alert tone="error" title="Bugünkü 10 öneri hakkı doldu.">Yarın (Türkiye saatiyle 00:00&apos;dan sonra) yeniden hazırlayabilirsiniz.</Alert>
      )}

      {/* 8 · another member is preparing this brand's proposal */}
      {runningElsewhere && !noAnalysis && <Alert tone="info" title="Bu marka için öneri hazırlanıyor.">Bitince sayfayı yenileyin.</Alert>}

      {/* 9 · the model failed: the previous proposal stays below */}
      {modelFailed && (
        <Alert tone="error" title="Öneri hazırlanamadı." action={canPrepare ? <button type="button" onClick={() => void prepare()} style={{ ...secondaryButton, minHeight: 44, border: `1px solid ${ui.errorBd}`, color: "#FECACA" }}>Tekrar dene</button> : undefined}>
          Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin.
        </Alert>
      )}
      {otherFailure && failure && <Alert tone="error" title={failure.message} />}

      {/* 2, 3 · no proposal yet */}
      {data !== null && !proposal && !noAnalysis && (
        writer ? (
          <>
            <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: "#D1D5DB" }}>
              Creator analizine ve markanın bilgilerine dayanan, bu markaya özel bir öneri hazırlayın.
            </p>
            <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              {(canPrepare || preparing) && (
                <button type="button" onClick={() => void prepare()} aria-disabled={preparing} style={preparing ? busyButton : primaryButton}>
                  {preparing ? "Hazırlanıyor…" : "Öneri hazırla"}
                </button>
              )}
              {remainingLine}
            </div>
          </>
        ) : (
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: "#D1D5DB" }}>Bu marka için henüz öneri yok. Editör ya da Yönetici hazırlayabilir.</p>
        )
      )}

      {/* the proposal: four sections (R-5) */}
      {proposal && (
        <>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>Uyum özeti</h3>
            <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: "#D1D5DB" }}>{proposal.fit}</p>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>İçerik fikirleri</h3>
            <ol style={{ margin: 0, paddingLeft: 20, display: "flex", flexDirection: "column", gap: 8, fontSize: 14, lineHeight: 1.5, color: "#D1D5DB" }}>
              {proposal.ideas.map((idea, i) => (
                <li key={i}>
                  <strong style={{ color: ui.text }}>{idea.title}</strong> — {idea.detail}
                </li>
              ))}
            </ol>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 240px), 1fr))", gap: 16 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>Format ve sıklık</h3>
              <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: "#D1D5DB" }}>{proposal.format}</p>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>Takip edilecek ölçütler</h3>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14, lineHeight: 1.5, color: "#D1D5DB" }}>
                {proposal.metrics.map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
            </div>
          </div>
          {remainingLine}
        </>
      )}
    </section>
  );
}
