"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  BRAND_STAGES,
  BRAND_STAGE_LABELS,
  type BrandDetailResponse,
  type BrandInput,
  type BrandStage,
  type BrandSummary,
  type GmailConnection,
  type GmailReturn,
  type Workspace,
} from "@bdm/shared";
import { brandsApi, formatDate, searchKey, type BrandDetailItem, type BrandsApi } from "../../lib/brands-client";
import { fieldErrors, isDenied, type ApiFailure } from "../../lib/workspaces-client";
import { Alert, primaryButton, secondaryButton, ui } from "../ui";
import { BrandContacts } from "./brand-contacts";
import { BrandDetail } from "./brand-detail";
import { ProposalCard } from "../creator/proposal-card";
import { proposalApi, type ProposalApi } from "../../lib/creator-client";
import { contactsApi, type ContactsApi } from "../../lib/contacts-client";
import { BrandForm, EMPTY_VALUES, valuesOf, type BrandFieldErrors, type BrandFormFailure } from "./brand-form";
import type { BrandDraft } from "../creator/category-discovery";
import { StageBadge } from "./stage-badge";
import { OutreachPanel } from "../outreach/outreach-panel";
import type { OutreachApi } from "../../lib/outreach-client";
import { gmailApi, type GmailApi } from "../../lib/gmail-client";
import { GmailConnectionView, MailIcon, StatusPill } from "../gmail/gmail-connection";
import { RepliesBar, ReplyBadge, type RepliesCheckState } from "../outreach/reply-section";

/* Spec 0012: the Markalar tab of a creator workspace — the list with its stage filter and search
   (R-8), the add/edit form and a brand's page. The role comes from the member's workspace record:
   editors and managers write, only managers delete, viewers only read (R-6; the server decides). */

type View =
  | { name: "list" }
  | { name: "add" }
  | { name: "detail"; id: string }
  | { name: "edit"; id: string }
  | { name: "outreach"; id: string }
  | { name: "gmail" };
type ListState = { status: "loading" } | { status: "ready"; brands: BrandSummary[] } | { status: "error"; message: string };
type Filter = BrandStage | "all";

interface BrandsPanelProps {
  workspace: Workspace;
  /** the workspace is gone or the role was taken away meanwhile: the page re-reads the member */
  onDenied?: () => void;
  /** spec 0013 G-4: a manager can jump to the settings when the company description is empty */
  onOpenSettings?: () => void;
  api?: BrandsApi;
  /** spec 0015: a brand's contacts */
  contacts?: ContactsApi;
  outreach?: OutreachApi;
  /** spec 0014: the company's Gmail connection (header entry, its screen, sending) */
  gmail?: GmailApi;
  /** the page was opened by Google's return: the connection screen opens with its result */
  gmailReturn?: GmailReturn | null;
  /** spec 0019: the brand's collaboration proposal */
  proposals?: ProposalApi;
  /** spec 0019: open this brand's page first (from the Creator x Marka tab's list) */
  initialBrandId?: string | null;
  /** spec 0019: "Creator x Marka sekmesine git" (no analysis yet) */
  onOpenCreator?: () => void;
  /** spec 0020 R-10: open the add form filled in from brand discovery */
  initialDraft?: BrandDraft | null;
}

function formFailure(f: ApiFailure): BrandFormFailure {
  if (f.code === "BRAND_TAKEN") {
    const d = f.details[0] as BrandDetailItem | undefined;
    if (d?.brandId && (d.field === "name" || d.field === "instagram")) {
      return { taken: { field: d.field, message: f.message, brandId: d.brandId, brandName: d.brandName ?? "" } };
    }
  }
  if (f.code === "VALIDATION_FAILED") {
    const fields = fieldErrors(f) as BrandFieldErrors;
    if (Object.keys(fields).length > 0) return { fields };
  }
  return { message: f.message };
}

export function BrandsPanel({ workspace, onDenied, onOpenSettings, api = brandsApi, contacts = contactsApi, outreach, gmail = gmailApi, gmailReturn = null, proposals = proposalApi, initialBrandId = null, onOpenCreator, initialDraft = null }: BrandsPanelProps) {
  const wsId = workspace.id;
  const canWrite = workspace.role === "manager" || workspace.role === "editor";
  const canDelete = workspace.role === "manager";

  const [view, setView] = useState<View>(gmailReturn ? { name: "gmail" } : initialDraft && canWrite ? { name: "add" } : { name: "list" });
  // spec 0020: the discovery draft fills the first add form only; "Marka ekle" later starts empty
  const [draft, setDraft] = useState<BrandDraft | null>(initialDraft && canWrite && !gmailReturn ? initialDraft : null);
  const [gmailConn, setGmailConn] = useState<GmailConnection | null>(null);
  const [list, setList] = useState<ListState>({ status: "loading" });
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [denied, setDenied] = useState(false);
  // spec 0016: the company's reply check (R-4); a viewer never starts one (R-10)
  const [replies, setReplies] = useState<RepliesCheckState>({ kind: "idle" });

  const [detail, setDetail] = useState<BrandDetailResponse | null>(null);
  const [detailState, setDetailState] = useState<"loading" | "ready" | "gone" | "error">("loading");
  const [detailError, setDetailError] = useState<string | null>(null);
  const [savingStage, setSavingStage] = useState(false);
  const [stageConflict, setStageConflict] = useState<BrandStage | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [failure, setFailure] = useState<BrandFormFailure | null>(null);

  const deny = useCallback(() => {
    setDenied(true);
    onDenied?.();
  }, [onDenied]);

  const loadList = useCallback(async () => {
    setList({ status: "loading" });
    const res = await api.list(wsId);
    if (res.ok) setList({ status: "ready", brands: res.data.brands });
    else if (isDenied(res)) deny();
    else setList({ status: "error", message: res.message });
  }, [api, wsId, deny]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  /** the list again without the loading state: a finished reply check brings new badges */
  const refreshList = useCallback(async () => {
    const res = await api.list(wsId);
    if (res.ok) setList({ status: "ready", brands: res.data.brands });
  }, [api, wsId]);

  const checkReplies = useCallback(async () => {
    setReplies({ kind: "checking" });
    const res = await gmail.checkReplies(wsId);
    if (res.ok) {
      setReplies({ kind: "idle" });
      setGmailConn((c) => (c ? { ...c, repliesCheckedAt: res.data.repliesCheckedAt } : c));
      if (!res.data.throttled) void refreshList();
      return;
    }
    if (res.code === "GMAIL_READ_NOT_GRANTED") return setReplies({ kind: "no_read" });
    if (res.code === "GMAIL_BROKEN") return setReplies({ kind: "broken" });
    if (res.code === "GMAIL_NOT_LINKED" || res.code === "GMAIL_UNAVAILABLE") return setReplies({ kind: "not_linked" });
    if (isDenied(res)) return deny();
    setReplies({ kind: "failed", message: res.message });
  }, [gmail, wsId, refreshList, deny]);

  // spec 0014: the header shows the connection's state to every role (R-10); spec 0016: an editor or
  // manager opening the panel starts a reply check (C-3), at most one a minute reaches Gmail (G-6)
  useEffect(() => {
    let alive = true;
    void gmail.get(wsId).then((res) => {
      if (!alive) return;
      const conn = res.ok ? res.data?.connection ?? null : null;
      setGmailConn(conn);
      if (!conn || conn.status === "not_linked") setReplies({ kind: "not_linked" });
      else if (conn.status === "broken") setReplies({ kind: "broken" });
      else if (!conn.readGranted) setReplies({ kind: "no_read" });
      else if (canWrite) void checkReplies();
    });
    return () => {
      alive = false;
    };
    // the check runs once per opening, not on every new callback
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gmail, wsId]);

  const openDetail = useCallback(
    async (id: string) => {
      setView({ name: "detail", id });
      setDetailState("loading");
      setDetailError(null);
      setStageConflict(null);
      const res = await api.get(wsId, id);
      if (res.ok) {
        setDetail(res.data);
        setDetailState("ready");
      } else if (res.status === 404 && res.code === "BRAND_NOT_FOUND") {
        setDetailState("gone");
      } else if (isDenied(res)) {
        deny();
      } else {
        setDetailError(res.message);
        setDetailState("error");
      }
    },
    [api, wsId, deny],
  );

  // spec 0019: opened from the Creator x Marka tab's brand list: that brand's page first
  useEffect(() => {
    if (initialBrandId && !gmailReturn) void openDetail(initialBrandId);
    // once per opening
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const backToList = () => {
    setView({ name: "list" });
    setFailure(null);
    void loadList();
  };

  const submitForm = async (input: BrandInput) => {
    if (submitting) return;
    setSubmitting(true);
    setFailure(null);
    const res = view.name === "edit" ? await api.edit(wsId, view.id, input) : await api.create(wsId, input);
    setSubmitting(false);
    if (res.ok) {
      setDraft(null);
      setDetail(res.data);
      setDetailState("ready");
      setStageConflict(null);
      setView({ name: "detail", id: res.data.brand.id });
      return;
    }
    if (res.status === 404 && res.code === "BRAND_NOT_FOUND") {
      setDetailState("gone");
      setView({ name: "detail", id: view.name === "edit" ? view.id : "" });
      return;
    }
    if (isDenied(res) && res.code !== "BRAND_TAKEN") return deny();
    setFailure(formFailure(res));
  };

  const changeStage = async (to: BrandStage) => {
    if (!detail || savingStage) return;
    setSavingStage(true);
    setStageConflict(null);
    setDetailError(null);
    const res = await api.stage(wsId, detail.brand.id, to, detail.brand.stage);
    setSavingStage(false);
    if (res.ok) {
      setDetail(res.data);
      return;
    }
    if (res.code === "BRAND_STAGE_CHANGED") {
      const current = (res.details[0] as BrandDetailItem | undefined)?.currentStage;
      const fresh = await api.get(wsId, detail.brand.id);
      if (fresh.ok) setDetail(fresh.data);
      setStageConflict(fresh.ok ? fresh.data.brand.stage : current ?? detail.brand.stage);
      return;
    }
    if (res.status === 404 && res.code === "BRAND_NOT_FOUND") return setDetailState("gone");
    if (isDenied(res)) return deny();
    setDetailError(`Aşama değişmedi: ${res.message}`);
  };

  const deleteBrand = async () => {
    if (!detail || deleting) return;
    setDeleting(true);
    const res = await api.remove(wsId, detail.brand.id);
    setDeleting(false);
    if (res.ok || (res.status === 404 && res.code === "BRAND_NOT_FOUND")) return backToList();
    if (isDenied(res)) return deny();
    setDetailError(`Marka silinmedi: ${res.message}`);
  };

  const brands = list.status === "ready" ? list.brands : [];
  const counts = useMemo(() => {
    const c: Record<Filter, number> = { all: brands.length, candidate: 0, contacted: 0, negotiating: 0, agreed: 0, completed: 0, declined: 0 };
    for (const b of brands) c[b.stage] += 1;
    return c;
  }, [brands]);
  const shown = useMemo(() => {
    const q = searchKey(query);
    return brands.filter(
      (b) => (filter === "all" || b.stage === filter) && (!q || searchKey(b.name).includes(q) || searchKey(b.instagram).includes(q)),
    );
  }, [brands, filter, query]);

  if (denied) {
    return (
      <section data-testid="brands-denied" style={{ textAlign: "center", padding: "48px 24px" }}>
        <h2 style={{ margin: 0, fontSize: 22 }}>Bulunamadı</h2>
        <p style={{ color: ui.muted }}>Bu şirkete artık erişiminiz yok ya da şirket markaları desteklemiyor.</p>
      </section>
    );
  }

  if (view.name === "add" || view.name === "edit") {
    const editing = view.name === "edit" && detail ? detail.brand : null;
    return (
      <BrandForm
        key={view.name === "edit" ? `edit-${view.id}` : draft ? "add-draft" : "add"}
        mode={view.name}
        initial={editing ? valuesOf(editing) : draft ? { ...EMPTY_VALUES, name: draft.name, instagram: draft.instagram, website: draft.website, category: draft.category } : undefined}
        notice={!editing && draft ? `Bilgiler marka keşfinden geldi (${draft.category}). Kaydetmeden önce kontrol edin.` : undefined}
        brandName={editing?.name}
        submitting={submitting}
        failure={failure}
        onSubmit={submitForm}
        onCancel={() => {
          setDraft(null);
          if (editing) setView({ name: "detail", id: editing.id });
          else backToList();
        }}
        onOpenBrand={(id) => {
          setDraft(null);
          setFailure(null);
          void openDetail(id);
        }}
      />
    );
  }

  if (view.name === "gmail") {
    return (
      <GmailConnectionView
        workspace={workspace}
        returned={gmailReturn}
        onBack={backToList}
        onDenied={deny}
        onChanged={setGmailConn}
        api={gmail}
      />
    );
  }

  if (view.name === "outreach" && detail) {
    return (
      <OutreachPanel
        workspace={workspace}
        brand={detail.brand}
        contacts={detail.contacts}
        onBack={() => setView({ name: "detail", id: detail.brand.id })}
        onBrandChanged={(d) => setDetail(d)}
        onDenied={deny}
        onOpenSettings={onOpenSettings}
        api={outreach}
        brands={api}
        gmail={gmail}
        onOpenGmail={() => setView({ name: "gmail" })}
      />
    );
  }

  if (view.name === "detail") {
    if (detailState === "loading") return <p role="status" style={{ color: ui.muted }}>Marka yükleniyor…</p>;
    if (detailState === "gone" || !detail) {
      return (
        <section data-testid="brand-gone" aria-labelledby="bg-title" style={{ padding: "48px 24px", borderRadius: 16, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 12 }}>
          <h2 id="bg-title" style={{ margin: 0, fontSize: 24, fontWeight: 700 }}>Marka bulunamadı</h2>
          <p style={{ margin: 0, maxWidth: 460, fontSize: 15, lineHeight: 1.6, color: ui.muted }}>
            {detailState === "error" ? detailError : "Bu marka silinmiş ya da seçili şirkete ait değil."}
          </p>
          <button type="button" onClick={backToList} style={primaryButton}>Markalara dön</button>
        </section>
      );
    }
    return (
      <BrandDetail
        brand={detail.brand}
        history={detail.history}
        canWrite={canWrite}
        canDelete={canDelete}
        savingStage={savingStage}
        stageConflict={stageConflict}
        deleting={deleting}
        error={detailError}
        onBack={backToList}
        onOutreach={() => setView({ name: "outreach", id: detail.brand.id })}
        onEdit={() => {
          setFailure(null);
          setView({ name: "edit", id: detail.brand.id });
        }}
        onStage={changeStage}
        onDelete={deleteBrand}
        contactsSlot={
          <BrandContacts
            workspaceId={wsId}
            brandId={detail.brand.id}
            contacts={detail.contacts}
            canWrite={canWrite}
            api={contacts}
            onChange={(next) => setDetail((d) => (d ? { ...d, contacts: next } : d))}
            onGone={() => setDetailState("gone")}
          />
        }
        proposalSlot={
          <ProposalCard
            key={detail.brand.id}
            workspaceId={wsId}
            brandId={detail.brand.id}
            writer={canWrite}
            api={proposals}
            onDenied={deny}
            onOpenCreator={onOpenCreator}
          />
        }
      />
    );
  }

  const filtering = filter !== "all" || searchKey(query) !== "";
  const noMatchText = () => {
    const q = query.trim();
    const stage = filter === "all" ? null : BRAND_STAGE_LABELS[filter];
    if (q && stage) return `"${q}" araması, ${stage} aşamasında hiçbir markayla eşleşmedi.`;
    if (q) return `"${q}" araması hiçbir markayla eşleşmedi.`;
    return `${stage} aşamasında marka yok.`;
  };
  const chip = (id: Filter, label: string) => {
    const on = filter === id;
    return (
      <button
        key={id}
        type="button"
        aria-pressed={on}
        onClick={() => setFilter(id)}
        style={{ minHeight: 44, padding: "0 14px", borderRadius: 999, border: `1px solid ${on ? "#6366F1" : ui.inputBorder}`, background: on ? "#1E1B4B" : "transparent", color: on ? "#E0E7FF" : "#D1D5DB", font: "inherit", fontSize: 14, fontWeight: 600, display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer" }}
      >
        {label}
        <span style={{ padding: "1px 8px", borderRadius: 999, background: ui.bg, color: "#D1D5DB", fontSize: 12, fontWeight: 700 }}>{counts[id]}</span>
      </button>
    );
  };
  const replied = brands.filter((b) => b.lastReplyAt).length;
  const nameButton = (b: BrandSummary) => (
    <button type="button" onClick={() => void openDetail(b.id)} style={{ minHeight: 44, padding: 0, border: 0, background: "transparent", color: ui.text, font: "inherit", textAlign: "left", cursor: "pointer", display: "inline-flex", flexDirection: "column", justifyContent: "center", gap: 2 }}>
      <span style={{ fontSize: 15, fontWeight: 600, textDecoration: "underline", textDecorationColor: "#4B5563", textUnderlineOffset: 3 }}>{b.name}</span>
      <span style={{ fontSize: 13, color: ui.muted }}>{b.instagram ? `@${b.instagram}` : "Instagram yok"}</span>
    </button>
  );

  return (
    <section data-testid="brands-panel" aria-labelledby="br-title" style={{ display: "flex", flexDirection: "column", gap: 20, textAlign: "left" }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", justifyContent: "space-between", gap: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 0, flex: "1 1 320px" }}>
          <h2 id="br-title" style={{ margin: 0, fontSize: 28, fontWeight: 700 }}>Markalar</h2>
          <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: ui.muted }}>
            Bu şirketin iş birliği hattı: her markanın hangi aşamada olduğu. Yalnızca bu şirkette rolü olan üyeler görür.
          </p>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12 }}>
        <button type="button" data-testid="gmail-entry" onClick={() => setView({ name: "gmail" })} style={{ ...secondaryButton, background: ui.surface, display: "inline-flex", alignItems: "center", gap: 10 }}>
          <MailIcon />
          Gmail bağlantısı
          {gmailConn && <StatusPill status={gmailConn.status} />}
        </button>
        {canWrite && (
          <button type="button" onClick={() => { setFailure(null); setView({ name: "add" }); }} style={{ ...primaryButton, display: "inline-flex", alignItems: "center", gap: 8 }}>
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
            Marka ekle
          </button>
        )}
        </div>
      </div>

      {list.status === "error" && (
        <Alert tone="error" title="Markalar yüklenemedi." action={<button type="button" onClick={() => void loadList()} style={secondaryButton}>Tekrar dene</button>}>
          {list.message}
        </Alert>
      )}

      {list.status === "loading" && (
        <div aria-busy="true" data-testid="brands-loading" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <p role="status" className="bdm-sr">Markalar yükleniyor</p>
          {[0, 1, 2, 3, 4].map((i) => (
            <div key={i} aria-hidden="true" style={{ height: 64, borderRadius: 12, background: ui.surface, border: `1px solid ${ui.border}` }} />
          ))}
        </div>
      )}

      {list.status === "ready" && brands.length === 0 && (
        <section data-testid="brands-empty" aria-labelledby="br-empty-title" style={{ padding: "48px 24px", borderRadius: 16, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 12 }}>
          <h3 id="br-empty-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Henüz marka yok</h3>
          <p style={{ margin: 0, maxWidth: 480, fontSize: 15, lineHeight: 1.6, color: ui.muted }}>
            {canWrite
              ? "İş birliği yapmak istediğiniz markaları ekleyin; her birinin aşamasını buradan takip edersiniz."
              : "Markaları bu şirketteki Editör ve Yöneticiler ekler. Eklendiğinde burada görürsünüz."}
          </p>
          {canWrite && <button type="button" onClick={() => setView({ name: "add" })} style={primaryButton}>İlk markayı ekle</button>}
        </section>
      )}

      {list.status === "ready" && brands.length > 0 && (
        <>
          <RepliesBar
            state={replies}
            checkedAt={gmailConn?.repliesCheckedAt ?? null}
            canCheck={canWrite}
            manager={canDelete}
            replied={replied}
            onCheck={() => void checkReplies()}
            onOpenGmail={() => setView({ name: "gmail" })}
          />
          <div role="search" style={{ display: "flex", flexDirection: "column", gap: 14, padding: 16, borderRadius: 14, background: ui.surface, border: `1px solid ${ui.border}` }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <label htmlFor="br-search" style={{ fontSize: 14, fontWeight: 600 }}>Marka ara</label>
              <input id="br-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Ad ya da Instagram kullanıcı adı" style={{ height: 46, boxSizing: "border-box", padding: "0 14px", borderRadius: 10, border: `1px solid ${ui.inputBorder}`, background: ui.bg, color: ui.text, font: "inherit", fontSize: 15 }} />
            </div>
            <div role="group" aria-label="Aşamaya göre filtrele" style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {chip("all", "Tümü")}
              {BRAND_STAGES.map((s) => chip(s, BRAND_STAGE_LABELS[s]))}
            </div>
          </div>

          <p role="status" data-testid="brands-result" style={{ margin: 0, fontSize: 14, color: ui.muted }}>
            {brands.length} markadan {shown.length} tanesi gösteriliyor
          </p>

          {shown.length === 0 ? (
            <section data-testid="brands-no-match" style={{ padding: "40px 24px", borderRadius: 16, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 12 }}>
              <h3 style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Bu aramayla eşleşen marka yok</h3>
              <p style={{ margin: 0, maxWidth: 460, fontSize: 15, lineHeight: 1.6, color: ui.muted }}>{noMatchText()}</p>
              {filtering && (
                <button type="button" onClick={() => { setFilter("all"); setQuery(""); }} style={secondaryButton}>Filtreleri temizle</button>
              )}
            </section>
          ) : (
            <>
              <div className="bdm-brand-table" style={{ overflowX: "auto", borderRadius: 14, border: `1px solid ${ui.border}`, background: ui.surface }}>
                <table style={{ width: "100%", minWidth: 760, borderCollapse: "collapse", fontSize: 14 }}>
                  <caption className="bdm-sr">{workspace.name} markaları</caption>
                  <thead>
                    <tr style={{ textAlign: "left", color: ui.muted, fontSize: 13 }}>
                      <th scope="col" style={{ padding: "14px 20px", fontWeight: 600 }}>Marka</th>
                      <th scope="col" style={{ padding: "14px 16px", fontWeight: 600 }}>Kategori</th>
                      <th scope="col" style={{ padding: "14px 16px", fontWeight: 600 }}>Aşama</th>
                      <th scope="col" style={{ padding: "14px 20px", fontWeight: 600 }}>Son değişiklik</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.map((b) => (
                      <tr key={b.id} data-testid="brand-row" style={{ borderTop: `1px solid ${ui.border}` }}>
                        <th scope="row" style={{ padding: "12px 20px", textAlign: "left", fontWeight: 500 }}>
                          <span style={{ display: "inline-flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
                            {nameButton(b)}
                            {b.lastReplyAt && <ReplyBadge at={b.lastReplyAt} />}
                          </span>
                        </th>
                        <td style={{ padding: "12px 16px", color: "#D1D5DB" }}>{b.category || "—"}</td>
                        <td style={{ padding: "12px 16px" }}><StageBadge stage={b.stage} /></td>
                        <td style={{ padding: "12px 20px", color: ui.muted }}><time dateTime={b.updatedAt}>{formatDate(b.updatedAt)}</time></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <ul className="bdm-brand-cards" aria-label={`${workspace.name} markaları`} style={{ listStyle: "none", margin: 0, padding: 0, flexDirection: "column", gap: 10 }}>
                {shown.map((b) => (
                  <li key={b.id} style={{ borderRadius: 14, background: ui.surface, border: `1px solid ${ui.border}`, padding: "14px 16px", display: "flex", flexDirection: "column", gap: 8 }}>
                    <span style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10 }}>
                      {nameButton(b)}
                      <StageBadge stage={b.stage} />
                    </span>
                    {b.lastReplyAt && <ReplyBadge at={b.lastReplyAt} />}
                    <span style={{ fontSize: 13, color: ui.muted }}>{b.category || "Kategori yok"} · {formatDate(b.updatedAt)}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </section>
  );
}
