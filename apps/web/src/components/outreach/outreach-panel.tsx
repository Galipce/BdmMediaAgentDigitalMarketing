"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  DRAFT_STATUS_LABELS,
  type Brand,
  type BrandDetailResponse,
  type BrandStage,
  type Contact,
  type Draft,
  type DraftGenerateInput,
  type DraftListResponse,
  type GmailConnection,
  type ReplyDraftInput,
  type Workspace,
  replyDraftBlocker,
} from "@bdm/shared";
import { brandsApi, formatDateTime, type BrandDetailItem, type BrandsApi } from "../../lib/brands-client";
import { AI_FAILURES, outreachApi, type OutreachApi, type SendRecipients } from "../../lib/outreach-client";
import { isDenied, type ApiFailure } from "../../lib/workspaces-client";
import { Alert, primaryButton, secondaryButton, ui } from "../ui";
import { DraftForm, type DraftFormFailure } from "./draft-form";
import { DraftView } from "./draft-view";
import { SendSection, sendTone, sentParts, type SendFailure } from "./send-section";
import { ReplyDraftStart, ReplySection, type ReplyDraftFailure } from "./reply-section";
import type { GmailApi } from "../../lib/gmail-client";

/* Spec 0013: "İletişim taslakları" of one brand (design `OutreachView`): the list on the left, the
   chosen draft or the new-draft form on the right; stacked on a phone. Roles come from the member's
   workspace record (the server decides): editors and managers write, managers approve, viewers read. */

type View = { name: "pick" } | { name: "form" } | { name: "draft"; id: string };
type ListState = { status: "loading" } | { status: "error"; message: string } | ({ status: "ready" } & DraftListResponse);

interface OutreachPanelProps {
  workspace: Workspace;
  brand: Brand;
  /** spec 0015: the brand's contacts, the recipients a send is chosen from (none: no send, CB-5) */
  contacts?: Contact[];
  onBack: () => void;
  /** the brand changed here (stage suggestion): the brand page shows the new detail */
  onBrandChanged: (detail: BrandDetailResponse) => void;
  onDenied: () => void;
  onOpenSettings?: () => void;
  api?: OutreachApi;
  brands?: BrandsApi;
  /** spec 0014: the company's Gmail; without it the draft has no send section (0013 behaviour) */
  gmail?: GmailApi;
  onOpenGmail?: () => void;
}

const NO_CONTACTS: Contact[] = [];

const chip = (tone: { bg: string; bd: string; fg: string }) => ({
  padding: "2px 9px",
  borderRadius: 999,
  background: tone.bg,
  border: `1px solid ${tone.bd}`,
  color: tone.fg,
  fontSize: 12,
  fontWeight: 700,
  whiteSpace: "nowrap" as const,
});

export function OutreachPanel({ workspace, brand, contacts = NO_CONTACTS, onBack, onBrandChanged, onDenied, onOpenSettings, api = outreachApi, brands = brandsApi, gmail, onOpenGmail }: OutreachPanelProps) {
  const ws = workspace.id;
  const canWrite = workspace.role === "manager" || workspace.role === "editor";
  const canApprove = workspace.role === "manager";

  const [list, setList] = useState<ListState>({ status: "loading" });
  const [view, setView] = useState<View>({ name: "pick" });
  const [draft, setDraft] = useState<Draft | null>(null);
  const [draftState, setDraftState] = useState<"loading" | "ready" | "gone">("loading");
  const [generating, setGenerating] = useState(false);
  const [formFailure, setFormFailure] = useState<DraftFormFailure | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [approveConflict, setApproveConflict] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stage, setStage] = useState<BrandStage>(brand.stage);
  const [stageSaving, setStageSaving] = useState(false);
  const [stageConflict, setStageConflict] = useState<BrandStage | null>(null);
  const [gmailConn, setGmailConn] = useState<GmailConnection | null>(null);
  const [gmailFailed, setGmailFailed] = useState(false);
  const [sendBusy, setSendBusy] = useState<"send" | "mark" | null>(null);
  const [sendFailure, setSendFailure] = useState<SendFailure>(null);
  const [sentNow, setSentNow] = useState(false);
  // spec 0017: a reply draft in preparation, why it failed, and the one just prepared (with its cut note)
  const [replyBusy, setReplyBusy] = useState(false);
  const [replyFailure, setReplyFailure] = useState<ReplyDraftFailure>(null);
  const [replyReady, setReplyReady] = useState<{ id: string; truncated: boolean } | null>(null);

  const fail = useCallback(
    (f: ApiFailure): boolean => {
      if (f.status === 404 && f.code === "DRAFT_NOT_FOUND") {
        setDraftState("gone");
        return true;
      }
      if (isDenied(f)) {
        onDenied();
        return true;
      }
      return false;
    },
    [onDenied],
  );

  const loadList = useCallback(async () => {
    const res = await api.list(ws, brand.id);
    if (res.ok) setList({ status: "ready", ...res.data });
    else if (!fail(res)) setList({ status: "error", message: res.message });
  }, [api, ws, brand.id, fail]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  const loadGmail = useCallback(async () => {
    if (!gmail) return;
    const res = await gmail.get(ws);
    const conn = res.ok ? res.data?.connection : undefined;
    setGmailConn(conn ?? null);
    setGmailFailed(!conn);
  }, [gmail, ws]);

  useEffect(() => {
    void loadGmail();
  }, [loadGmail]);

  const showDraft = (d: Draft) => {
    setDraft(d);
    setDraftState("ready");
    setView({ name: "draft", id: d.id });
  };

  const resetDraftFlags = () => {
    setApproveConflict(false);
    setError(null);
    setStageConflict(null);
    setSendFailure(null);
    setSentNow(false);
    setReplyFailure(null);
    setReplyReady(null);
  };

  /** spec 0014: send (or, from the unknown state, send again) the approved e-mail (R-4…R-7a).
   * Spec 0015: to the chosen To and CC; null with force: the unknown attempt's own recipients (G-4). */
  const sendDraft = async (recipients: SendRecipients | null, force: boolean) => {
    if (!draft || sendBusy) return;
    const id = draft.id;
    setSendBusy("send");
    setSendFailure(null);
    setSentNow(false);
    const res = await api.send(ws, brand.id, id, recipients, force);
    if (res.ok) {
      setSendBusy(null);
      setDraft(res.data.draft);
      setSentNow(true);
      void loadList();
      return;
    }
    if (fail(res)) {
      setSendBusy(null);
      return;
    }
    // the server may have moved the draft (unknown, sent by someone else) or the link (broken)
    const fresh = await api.get(ws, brand.id, id);
    if (fresh.ok) setDraft(fresh.data.draft);
    if (res.code === "GMAIL_BROKEN" || res.code === "GMAIL_NOT_LINKED") await loadGmail();
    if (res.code === "RECIPIENTS_CHANGED" || res.code === "BRAND_NO_CONTACTS") {
      // CB-6: the choice reopens with the brand's current contacts
      const detail = await brands.get(ws, brand.id);
      if (detail.ok) onBrandChanged(detail.data);
    }
    setSendBusy(null);
    setSendFailure({ code: res.code, message: res.message });
    void loadList();
  };

  /** spec 0017 (ADR 0007): read the latest reply now and draft an answer; nothing is kept of the text */
  const prepareReply = async (input: ReplyDraftInput) => {
    if (!draft || replyBusy) return;
    setReplyBusy(true);
    setReplyFailure(null);
    const res = await api.replyDraft(ws, brand.id, draft.id, input);
    setReplyBusy(false);
    if (res.ok) {
      resetDraftFlags();
      showDraft(res.data.draft);
      setReplyReady({ id: res.data.draft.id, truncated: res.data.truncated });
      void loadList();
      return;
    }
    // REPLY_NOT_FOUND answers 404: it is about the reply, not the brand or the role
    if (res.code.startsWith("REPLY_") || res.code.startsWith("GMAIL_") || res.code === "DAILY_LIMIT_REACHED" || AI_FAILURES.includes(res.code) || res.offline) {
      if (res.code.startsWith("GMAIL_")) void loadGmail();
      if (res.code === "DAILY_LIMIT_REACHED") void loadList();
      setReplyFailure({ code: res.code, message: res.message });
      return;
    }
    if (!fail(res)) setReplyFailure({ code: res.code, message: res.message });
  };

  const markSent = async () => {
    if (!draft || sendBusy) return;
    setSendBusy("mark");
    setSendFailure(null);
    const res = await api.markSent(ws, brand.id, draft.id);
    setSendBusy(null);
    if (res.ok) {
      setDraft(res.data.draft);
      void loadList();
    } else if (!fail(res)) {
      setSendFailure({ code: res.code, message: res.message });
    }
  };

  /** `notice` is shown once the draft is open (resetDraftFlags would otherwise clear it, review L-1) */
  const openDraft = async (id: string, notice?: string) => {
    resetDraftFlags();
    setView({ name: "draft", id });
    setDraftState("loading");
    const res = await api.get(ws, brand.id, id);
    if (res.ok) {
      showDraft(res.data.draft);
      if (notice) setError(notice);
    } else if (!fail(res)) {
      setError(res.message);
      setDraftState("ready");
    }
  };

  const generate = async (input: DraftGenerateInput) => {
    if (generating) return;
    setGenerating(true);
    setFormFailure(null);
    const res = await api.generate(ws, brand.id, input);
    setGenerating(false);
    if (res.ok) {
      resetDraftFlags();
      showDraft(res.data.draft);
      void loadList();
      return;
    }
    if (res.code === "VALIDATION_FAILED") {
      const d = res.details.find((x) => x.field === "instruction");
      setFormFailure(d ? { kind: "instruction", message: d.message } : { kind: "message", message: res.message });
    } else if (res.code === "DAILY_LIMIT_REACHED") {
      setFormFailure({ kind: "limit" });
      void loadList();
    } else if (res.offline) {
      setFormFailure({ kind: "offline" });
      void loadList();
    } else if (AI_FAILURES.includes(res.code)) {
      setFormFailure({ kind: "ai" });
    } else if (!fail(res)) {
      setFormFailure({ kind: "message", message: res.message });
    }
  };

  const save = async (input: { subject?: string; body?: string }) => {
    if (!draft || saving) return;
    setSaving(true);
    resetDraftFlags();
    const res = await api.edit(ws, brand.id, draft.id, input);
    setSaving(false);
    if (res.ok) {
      setDraft(res.data.draft);
      void loadList();
    } else if (res.code === "DRAFT_APPROVED") {
      void openDraft(draft.id, "Taslak kaydedilmedi: bu taslak bu arada onaylandı.");
    } else if (!fail(res)) {
      setError(`Taslak kaydedilmedi: ${res.details[0]?.message ?? res.message}`);
    }
  };

  const approve = async () => {
    if (!draft || saving) return;
    setSaving(true);
    resetDraftFlags();
    const res = await api.approve(ws, brand.id, draft.id, draft.version);
    setSaving(false);
    if (res.ok) {
      setDraft(res.data.draft);
      void loadList();
    } else if (res.code === "DRAFT_CHANGED") {
      const current = (res.details[0] as { draft?: Draft } | undefined)?.draft;
      if (current) setDraft(current);
      setApproveConflict(true);
    } else if (!fail(res)) {
      setError(`Onaylanmadı: ${res.message}`);
    }
  };

  const duplicate = async () => {
    if (!draft) return;
    const res = await api.duplicate(ws, brand.id, draft.id);
    if (res.ok) {
      resetDraftFlags();
      showDraft(res.data.draft);
      void loadList();
    } else if (!fail(res)) setError(`Çoğaltılamadı: ${res.message}`);
  };

  const remove = async () => {
    if (!draft || deleting) return;
    setDeleting(true);
    const res = await api.remove(ws, brand.id, draft.id);
    setDeleting(false);
    if (res.ok || res.code === "DRAFT_NOT_FOUND") {
      setDraft(null);
      setView({ name: "pick" });
      void loadList();
    } else if (!fail(res)) setError(`Taslak silinmedi: ${res.message}`);
  };

  // 0014 R-8: İletişime geçildi after a send; spec 0016 R-6: Görüşülüyor after a reply
  const acceptStage = async (to: BrandStage = "contacted") => {
    if (stageSaving) return;
    setStageSaving(true);
    setStageConflict(null);
    const res = await brands.stage(ws, brand.id, to, stage);
    setStageSaving(false);
    if (res.ok) {
      setStage(res.data.brand.stage);
      onBrandChanged(res.data);
    } else if (res.code === "BRAND_STAGE_CHANGED") {
      const current = (res.details[0] as BrandDetailItem | undefined)?.currentStage ?? stage;
      setStage(current);
      setStageConflict(current);
    } else if (!fail(res)) setError(`Aşama değişmedi: ${res.message}`);
  };

  const ready = list.status === "ready" ? list : null;
  const drafts = ready?.drafts ?? [];
  const showSplit = ready !== null && (drafts.length > 0 || view.name === "form");

  return (
    <section data-testid="outreach-panel" aria-labelledby="op-title" style={{ display: "flex", flexDirection: "column", gap: 24, textAlign: "left" }}>
      <button type="button" onClick={onBack} style={{ ...secondaryButton, border: 0, alignSelf: "flex-start", paddingLeft: 0, color: "#C7D2FE" }}>‹ {brand.name}</button>

      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", justifyContent: "space-between", gap: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0, flex: "1 1 320px" }}>
          <h1 id="op-title" style={{ margin: 0, fontSize: 28, fontWeight: 700 }}>İletişim taslakları</h1>
          <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: ui.muted }}>{brand.name} için AI ile hazırlanan e-posta ve DM taslakları. Yalnızca onaylanan metin kopyalanabilir.</p>
        </div>
        {ready && canWrite && (
          <p role="status" data-testid="outreach-quota" style={{ margin: 0, padding: "8px 14px", borderRadius: 999, background: ready.quota.remaining === 0 ? "#2A1F08" : ui.surface, border: `1px solid ${ready.quota.remaining === 0 ? "#92400E" : ui.inputBorder}`, color: ready.quota.remaining === 0 ? "#FCD34D" : "#D1D5DB", fontSize: 13, fontWeight: 600 }}>
            Bugün kalan taslak hakkı: {ready.quota.remaining} / {ready.quota.limit}
          </p>
        )}
      </div>

      {list.status === "loading" && (
        <div aria-busy="true" data-testid="outreach-loading" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <p role="status" className="bdm-sr">Taslaklar yükleniyor</p>
          {[0, 1, 2].map((i) => (
            <div key={i} aria-hidden="true" style={{ height: 76, borderRadius: 12, background: ui.surface, border: `1px solid ${ui.border}` }} />
          ))}
        </div>
      )}

      {list.status === "error" && (
        <Alert tone="error" title="Taslaklar yüklenemedi." action={<button type="button" onClick={() => { setList({ status: "loading" }); void loadList(); }} style={secondaryButton}>Tekrar dene</button>}>
          {list.message}
        </Alert>
      )}

      {ready && !showSplit && (
        <section data-testid="outreach-empty" aria-labelledby="oe-title" style={{ padding: "48px 24px", borderRadius: 16, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 12 }}>
          <h2 id="oe-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Henüz taslak yok</h2>
          <p style={{ margin: 0, maxWidth: 520, fontSize: 15, lineHeight: 1.6, color: ui.muted }}>
            {canWrite
              ? "Bu marka için AI ile e-posta ya da Instagram DM taslağı hazırlayın. Taslak, Yönetici onaylayınca kopyalanabilir."
              : "Taslakları bu şirketteki Editör ve Yöneticiler hazırlar. Hazırlandığında burada görürsünüz."}
          </p>
          {canWrite && <button type="button" onClick={() => { setFormFailure(null); setView({ name: "form" }); }} style={primaryButton}>İlk taslağı oluştur</button>}
        </section>
      )}

      {ready && showSplit && (
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-start", gap: 20 }}>
          <section aria-labelledby="ol-title" style={{ flex: "1 1 320px", maxWidth: 360, minWidth: 0, display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
              <h2 id="ol-title" style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Taslaklar</h2>
              {canWrite && (
                <button type="button" onClick={() => { setFormFailure(null); setView({ name: "form" }); }} style={{ ...primaryButton, minHeight: 44, fontSize: 14 }}>Taslak oluştur</button>
              )}
            </div>
            <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
              {drafts.map((d) => {
                const current = view.name === "draft" && view.id === d.id;
                return (
                  <li key={d.id}>
                    <button type="button" data-testid="draft-row" aria-current={current ? "true" : undefined} onClick={() => void openDraft(d.id)} style={{ width: "100%", minHeight: 44, boxSizing: "border-box", padding: "14px 16px", borderRadius: 12, background: current ? "#1E1B4B" : ui.surface, border: `1px solid ${current ? "#6366F1" : ui.border}`, color: ui.text, font: "inherit", textAlign: "left", cursor: "pointer", display: "flex", flexDirection: "column", gap: 6 }}>
                      <span style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                        <span style={{ fontSize: 12, fontWeight: 700, color: "#C7D2FE", letterSpacing: "0.02em" }}>{d.channel === "email" ? "E-POSTA" : "INSTAGRAM DM"} · {d.language.toUpperCase()}</span>
                        <span style={chip(sendTone(d))}>{d.sendState ? sendTone(d).label : DRAFT_STATUS_LABELS[d.status]}</span>
                      </span>
                      <span style={{ fontSize: 15, fontWeight: 600, lineHeight: 1.4, overflowWrap: "anywhere" }}>{d.preview}</span>
                      <span style={{ fontSize: 13, color: ui.muted }}>
                        {sentParts(d)?.who ?? (d.status === "approved" && d.approvedBy && d.approvedAt ? `Onaylayan ${d.approvedBy} · ${formatDateTime(d.approvedAt)}` : `${d.createdBy} · ${formatDateTime(d.createdAt)}`)}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>

          <div style={{ flex: "999 1 520px", minWidth: 0, display: "flex", flexDirection: "column", gap: 16 }}>
            {view.name === "pick" && (
              <section style={{ padding: "48px 24px", borderRadius: 16, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 8 }}>
                <p style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>Bir taslak seçin</p>
                <p style={{ margin: 0, maxWidth: 420, fontSize: 15, lineHeight: 1.6, color: ui.muted }}>
                  {canWrite ? "Soldaki listeden bir taslağı açın ya da \"Taslak oluştur\" ile yenisini hazırlayın." : "Soldaki listeden bir taslağı açın."}
                </p>
              </section>
            )}
            {view.name === "form" && (
              <DraftForm
                submitting={generating}
                failure={formFailure}
                limitReached={ready.quota.remaining === 0}
                companyDescriptionEmpty={ready.companyDescriptionEmpty}
                proposalAt={ready.proposalAt}
                onOpenSettings={canApprove ? onOpenSettings : undefined}
                onSubmit={generate}
                onCancel={() => setView({ name: "pick" })}
              />
            )}
            {view.name === "draft" && draftState === "loading" && <p role="status" style={{ color: ui.muted }}>Taslak yükleniyor…</p>}
            {view.name === "draft" && draftState === "gone" && (
              <section data-testid="draft-gone" aria-labelledby="dg-title" style={{ padding: "48px 24px", borderRadius: 16, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 12 }}>
                <h2 id="dg-title" style={{ margin: 0, fontSize: 22, fontWeight: 700 }}>Taslak bulunamadı</h2>
                <p style={{ margin: 0, maxWidth: 440, fontSize: 15, lineHeight: 1.6, color: ui.muted }}>Bu taslak silinmiş ya da seçili markaya ait değil.</p>
                <button type="button" onClick={() => { setView({ name: "pick" }); void loadList(); }} style={primaryButton}>Taslaklara dön</button>
              </section>
            )}
            {view.name === "draft" && draftState === "ready" && draft && (
              <DraftView
                draft={draft}
                brandName={brand.name}
                brandStage={stage}
                canWrite={canWrite}
                canApprove={canApprove}
                saving={saving}
                deleting={deleting}
                approveConflict={approveConflict}
                error={error}
                stageSaving={stageSaving}
                stageConflict={stageConflict}
                onSave={save}
                onApprove={approve}
                onDuplicate={duplicate}
                onDelete={remove}
                onAcceptStage={() => void acceptStage()}
                sentNow={sentNow}
                replyReady={replyReady && replyReady.id === draft.id ? { truncated: replyReady.truncated } : null}
                replierIsContact={Boolean(
                  draft.replyOf?.from && contacts.some((c) => c.email.trim().toLowerCase() === draft.replyOf?.from?.trim().toLowerCase()),
                )}
                sendSlot={
                  gmail ? (
                    <SendSection
                      draft={draft}
                      brandName={brand.name}
                      contacts={contacts}
                      gmail={gmailConn}
                      gmailFailed={gmailFailed}
                      manager={canApprove}
                      busy={sendBusy}
                      failure={sendFailure}
                      justSent={sentNow}
                      onSend={(recipients, force) => void sendDraft(recipients, force)}
                      onMarkSent={() => void markSent()}
                      onOpenGmail={onOpenGmail}
                      onAddContact={canWrite ? onBack : undefined}
                    />
                  ) : undefined
                }
                replySlot={
                  draft.reply ? (
                    <>
                      <ReplySection
                        key={draft.id}
                        reply={draft.reply}
                        checkedAt={gmailConn?.repliesCheckedAt ?? null}
                        brandName={brand.name}
                        stage={stage}
                        canWrite={canWrite}
                        stageSaving={stageSaving}
                        onAcceptStage={() => void acceptStage("negotiating")}
                      />
                      {gmail && (
                        <ReplyDraftStart
                          key={`rd-${draft.id}`}
                          blocker={replyDraftBlocker({
                            draft,
                            canWrite,
                            gmail: gmailConn ? { status: gmailConn.status, textReadGranted: gmailConn.textReadGranted } : null,
                          })}
                          lastFrom={draft.reply.lastFrom}
                          lastAt={draft.reply.lastAt}
                          manager={canApprove}
                          busy={replyBusy}
                          failure={replyFailure}
                          remaining={ready.quota.remaining}
                          onPrepare={(input) => void prepareReply(input)}
                          onReconnect={onOpenGmail}
                        />
                      )}
                    </>
                  ) : undefined
                }
              />
            )}
          </div>
        </div>
      )}
    </section>
  );
}
