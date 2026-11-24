"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import type { Applicant, BriefCreateInput, BriefStatus, BriefView, MyApplication } from "@bdm/shared";
import { briefsApi, type ApiFailure, type ApiResult } from "../../lib/briefs-client";
import { BriefList, type CreatorView, type ListState, type StatusFilter } from "./brief-list";
import { BriefDetail, type DetailAction, type DetailNotice } from "./brief-detail";
import { BriefForm, type FieldErrors } from "./brief-form";
import { BriefsStyles, ui } from "./status-badge";

export type BriefsApi = typeof briefsApi;
type Role = "brand" | "creator" | "admin";
type Screen = { kind: "list" } | { kind: "detail"; id: string } | { kind: "form"; mode: "create" | "edit"; brief?: BriefView };

const FORM_FIELDS = new Set(["title", "description", "category", "budgetCents", "deadline", "guidelines"]);

export interface BriefsPanelProps {
  user: { email: string; role: Role };
  api?: BriefsApi;
}

export function BriefsPanel({ user, api = briefsApi }: BriefsPanelProps) {
  const role = user.role;
  const [screen, setScreen] = useState<Screen>({ kind: "list" });

  // list
  const [listState, setListState] = useState<ListState>("loading");
  const [briefs, setBriefs] = useState<BriefView[]>([]);
  const [applications, setApplications] = useState<MyApplication[]>([]);
  const [view, setView] = useState<CreatorView>("open");
  const [filter, setFilter] = useState<StatusFilter>("all");

  // detail
  const [brief, setBrief] = useState<BriefView | undefined>();
  const [notFound, setNotFound] = useState(false);
  const [applicants, setApplicants] = useState<Applicant[]>([]);
  const [busy, setBusy] = useState<DetailAction | false>(false);
  const [notice, setNotice] = useState<DetailNotice | undefined>();
  const [urlError, setUrlError] = useState<string | undefined>();

  // form
  const [submitting, setSubmitting] = useState<false | "draft" | "publish">(false);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [formOffline, setFormOffline] = useState(false);
  const [formError, setFormError] = useState<string | undefined>();
  const inFlight = useRef(false);
  // The detail action that last went out; "Tekrar dene" after an offline action re-sends it
  // instead of only reloading the brief (review round 2 Low-2).
  const lastAction = useRef<{ action: DetailAction; arg?: string } | undefined>(undefined);

  // Screen changes move focus to the new screen's heading (review round 1 I-2). A detail
  // that is still loading has no heading yet; the effect runs again once it renders.
  const rootRef = useRef<HTMLDivElement>(null);
  const focusedScreen = useRef("list");
  const screenKey = screen.kind === "detail" ? `detail:${screen.id}` : screen.kind === "form" ? `form:${screen.mode}` : "list";
  useEffect(() => {
    if (focusedScreen.current === screenKey) return;
    const heading = rootRef.current?.querySelector("h1");
    if (!heading) return;
    focusedScreen.current = screenKey;
    heading.tabIndex = -1;
    heading.focus();
  });

  const loadList = useCallback(
    async (nextView: CreatorView = view) => {
      setListState("loading");
      if (role === "creator" && nextView === "mine") {
        const r = await api.myApplications();
        if (!r.ok) return setListState("offline");
        setApplications(r.data.applications);
      } else {
        const r = await api.list(role === "creator" ? "open" : undefined);
        if (!r.ok) return setListState("offline");
        setBriefs(r.data.briefs);
      }
      setListState("loaded");
    },
    [api, role, view]
  );

  useEffect(() => {
    void loadList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadApplicants = async (b: BriefView) => {
    if (role === "creator" || b.status !== "published") return setApplicants([]);
    const r = await api.applicants(b.id);
    setApplicants(r.ok ? r.data.applicants : []);
  };

  const showBrief = async (b: BriefView) => {
    setBrief(b);
    await loadApplicants(b);
  };

  const openDetail = async (id: string) => {
    setScreen({ kind: "detail", id });
    lastAction.current = undefined;
    setBrief(undefined);
    setNotFound(false);
    setNotice(undefined);
    setUrlError(undefined);
    const r = await api.get(id);
    if (r.ok) return showBrief(r.data.brief);
    if (r.status === 404) return setNotFound(true);
    setNotice(r.offline ? { kind: "offline" } : { kind: "rejected", message: r.message });
  };

  const backToList = () => {
    setScreen({ kind: "list" });
    void loadList();
  };

  const handleFailure = async (r: ApiFailure, action: DetailAction) => {
    if (r.offline) return setNotice({ kind: "offline" });
    if (r.code === "BRIEF_CHANGED" && r.brief) {
      setNotice({ kind: "changed" });
      return showBrief(r.brief);
    }
    if (r.status === 404) return setNotFound(true);
    if (action === "submit" && r.code === "DELIVERABLE_INVALID_URL") return setUrlError(r.message);
    const message = r.details[0]?.message ?? r.message;
    setNotice({ kind: "rejected", message });
    if (brief && (r.code === "NOT_AN_APPLICANT" || r.code === "ALREADY_APPLIED")) {
      const fresh = await api.get(brief.id);
      if (fresh.ok) await showBrief(fresh.data.brief);
    }
  };

  const onAction = async (action: DetailAction, arg?: string) => {
    if (!brief || inFlight.current) return;
    if (action === "edit") {
      setFieldErrors({});
      setFormError(undefined);
      setFormOffline(false);
      return setScreen({ kind: "form", mode: "edit", brief });
    }
    inFlight.current = true;
    lastAction.current = { action, arg };
    setBusy(action);
    setNotice(undefined);
    setUrlError(undefined);
    const from: BriefStatus = brief.status;
    const t = (to: BriefStatus, payload?: { assignedCreatorId?: string; deliverableUrl?: string }) =>
      api.transition(brief.id, to, from, payload);
    let result: ApiResult<{ brief: BriefView }>;
    try {
      switch (action) {
        case "publish": result = await t("published"); break;
        case "cancel": result = await t("cancelled"); break;
        case "assign": result = await t("assigned", { assignedCreatorId: arg }); break;
        case "approve": result = await t("approved"); break;
        case "revision": result = await t("assigned"); break;
        case "complete": result = await t("completed"); break;
        case "submit": result = await t("submitted", { deliverableUrl: arg ?? "" }); break;
        case "apply":
        case "withdraw": {
          const r = action === "apply" ? await api.apply(brief.id) : await api.withdraw(brief.id);
          result = r.ok ? await api.get(brief.id) : r;
          // The apply/withdraw itself went through; a retry after a failed reload must only
          // reload, not send it again (review round 3 L-1).
          if (r.ok && !result.ok) lastAction.current = undefined;
          break;
        }
      }
      if (result.ok) await showBrief(result.data.brief);
      else await handleFailure(result, action);
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };

  const onSubmitForm = async (input: BriefCreateInput, publish: boolean) => {
    if (inFlight.current || screen.kind !== "form") return;
    inFlight.current = true;
    setSubmitting(publish ? "publish" : "draft");
    setFieldErrors({});
    setFormError(undefined);
    setFormOffline(false);
    try {
      const editing = screen.mode === "edit" && screen.brief;
      const r = editing ? await api.edit(screen.brief!.id, input) : await api.create({ ...input, publish });
      if (r.ok) {
        if (editing) return void (await openDetail(r.data.brief.id));
        return backToList();
      }
      if (r.offline) return setFormOffline(true);
      if (r.code === "VALIDATION_FAILED") {
        const errs: FieldErrors = {};
        for (const d of r.details) if (FORM_FIELDS.has(d.field)) errs[d.field as keyof FieldErrors] ??= d.message;
        if (Object.keys(errs).length) return setFieldErrors(errs);
      }
      setFormError(r.details[0]?.message ?? r.message);
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  };

  return (
    <div ref={rootRef} className="bdm-briefs" style={{ width: "100%", maxWidth: 1120, margin: "0 auto", color: ui.text, textAlign: "left" }}>
      <BriefsStyles />
      {screen.kind === "list" ? (
        <BriefList
          role={role}
          state={listState}
          briefs={briefs}
          applications={applications}
          view={view}
          filter={filter}
          onFilter={setFilter}
          onViewChange={(v) => {
            setView(v);
            void loadList(v);
          }}
          onOpen={(id) => void openDetail(id)}
          onCreate={() => {
            setFieldErrors({});
            setFormError(undefined);
            setFormOffline(false);
            setScreen({ kind: "form", mode: "create" });
          }}
          onRetry={() => void loadList()}
        />
      ) : null}
      {screen.kind === "detail" ? (
        <BriefDetail
          role={role}
          userEmail={user.email}
          brief={brief}
          notFound={notFound}
          loading={!brief && !notFound && !notice}
          applicants={applicants}
          busy={busy}
          notice={notice}
          urlError={urlError}
          onAction={(a, arg) => void onAction(a, arg)}
          onBack={backToList}
          onRetry={() => {
            // The retry button disappears while the brief reloads; without a reset the
            // screenKey is unchanged and focus would fall to <body> (review round 2 Low-1).
            focusedScreen.current = "";
            const last = lastAction.current;
            if (brief && last) return void onAction(last.action, last.arg);
            void openDetail(screen.id);
          }}
        />
      ) : null}
      {screen.kind === "form" ? (
        <BriefForm
          key={screen.brief?.id ?? "new"}
          mode={screen.mode}
          initial={screen.brief}
          submitting={submitting}
          fieldErrors={fieldErrors}
          offline={formOffline}
          formError={formError}
          onSubmit={(input, publish) => void onSubmitForm(input, publish)}
          onCancel={() => (screen.mode === "edit" && screen.brief ? void openDetail(screen.brief.id) : backToList())}
        />
      ) : null}
    </div>
  );
}
