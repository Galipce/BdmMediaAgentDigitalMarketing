import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { Workspace, WorkspaceMembersResponse } from "@bdm/shared";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findByText, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { MembersPanel } = await import("../src/components/settings/members-panel.tsx");

const WS: Workspace = { id: "a", name: "thedidivibe", kind: "creator", description: "", role: "manager" };
const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const FULL: WorkspaceMembersResponse = {
  members: [
    { id: "o", email: "sahip@ornek.com", role: "manager", isOwner: true },
    { id: "e", email: "ece@ornek.com", role: "editor", isOwner: false },
  ],
  candidates: [{ id: "c", email: "aday@ornek.com" }],
};

function makeApi(data: WorkspaceMembersResponse, overrides: Record<string, unknown> = {}) {
  const log: string[] = [];
  const ok = (d: unknown = data) => ({ ok: true, data: d });
  const api = {
    members: async () => { log.push("members"); return ok(); },
    setRole: async (_w: string, u: string, r: string) => { log.push(`role ${u} ${r}`); return ok(); },
    removeFromWorkspace: async (_w: string, u: string) => { log.push(`out ${u}`); return ok(null); },
    addMember: async (i: { email: string }) => { log.push(`add ${i.email}`); return ok({ member: {} }); },
    removeMember: async (u: string) => { log.push(`remove ${u}`); return ok(null); },
    ...overrides,
  };
  return { api: api as never, log };
}

describe("Members settings (spec 0010 AC-5, AC-11)", () => {
  it("owner view: members, roles, add from the organization, remove with a confirmation", async () => {
    const { api, log } = makeApi(FULL);
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: true, api }));
    await findByText(container, "ece@ornek.com");
    assert.ok(container.textContent?.includes("Yönetici · Organizasyon sahibi"));
    // the owner's row has no controls
    assert.equal(container.querySelector("#role-o"), null);
    assert.deepEqual(await axeViolations(container), []);

    fireEvent.change(container.querySelector("#role-e")!, { target: { value: "viewer" } });
    await tick();
    fireEvent.submit(container.querySelector("form[aria-labelledby='ac-title']")!);
    await tick();
    assert.ok(log.includes("role e viewer"));
    assert.ok(log.includes("role c editor"));

    fireEvent.click(container.querySelector("button[aria-label='ece@ornek.com üyesini organizasyondan kaldır']")!);
    const confirm = await findByTestId(container, "remove-confirm");
    assert.equal(confirm.getAttribute("role"), "alertdialog");
    assert.ok(!log.some((l) => l.startsWith("remove")));
    fireEvent.click([...confirm.querySelectorAll("button")].find((b) => b.textContent === "Evet, kaldır")!);
    await tick();
    assert.ok(log.includes("remove e"));
    unmount();
  });

  it("Yönetici view: no account opening and no organization removal", async () => {
    const { api } = makeApi(FULL);
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: false, api }));
    await findByText(container, "ece@ornek.com");
    const labels = [...container.querySelectorAll("button")].map((b) => b.textContent);
    assert.ok(!labels.includes("Üye ekle"));
    assert.ok(!labels.includes("Organizasyondan kaldır"));
    assert.ok(labels.includes("Şirketten çıkar"));
    unmount();
  });

  it("only the owner, and loading", async () => {
    const { api } = makeApi({ members: [FULL.members[0]], candidates: [] });
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: true, api }));
    assert.ok(container.querySelector("[data-testid='members-loading']"));
    await findByTestId(container, "members-only-owner");
    unmount();
  });

  it("every successful change tells the organization view once; a rejected one does not (review round 3 L-1, L-2)", async () => {
    let changed = 0;
    let refuse = false;
    const refusal = { ok: false, status: 403, offline: false, code: "ROLE_FORBIDDEN", message: "Bu işlem için bu şirkette Yönetici rolü gerekir.", details: [] };
    const { api, log } = makeApi(FULL, {
      setRole: async (_w: string, u: string, r: string) => (refuse ? refusal : (log.push(`role ${u} ${r}`), { ok: true, data: FULL })),
    });
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: true, api, onOrgChanged: () => { changed++; } }));
    await findByText(container, "ece@ornek.com");
    const step = async (expected: number, what: string) => {
      await tick();
      await findByText(container, "ece@ornek.com");
      assert.equal(changed, expected, what);
    };

    // a role changed
    fireEvent.change(container.querySelector("#role-e")!, { target: { value: "viewer" } });
    await step(1, "role changed");
    // a role given to a candidate
    fireEvent.submit(container.querySelector("form[aria-labelledby='ac-title']")!);
    await step(2, "role given");
    // out of the workspace
    fireEvent.click(container.querySelector("button[aria-label='ece@ornek.com üyesini şirketten çıkar']")!);
    await step(3, "out of the workspace");
    // out of the organization, after the confirmation
    fireEvent.click(container.querySelector("button[aria-label='ece@ornek.com üyesini organizasyondan kaldır']")!);
    const confirm = await findByTestId(container, "remove-confirm");
    fireEvent.click([...confirm.querySelectorAll("button")].find((b) => b.textContent === "Evet, kaldır")!);
    await step(4, "out of the organization");
    // a new account
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent === "Üye ekle")!);
    const form = await findByTestId(container, "member-form");
    fireEvent.change(form.querySelector("#mf-email")!, { target: { value: "yeni@ornek.com" } });
    fireEvent.change(form.querySelector("#mf-pass")!, { target: { value: "geciciSifre123" } });
    fireEvent.submit(form);
    await step(5, "new account");
    assert.deepEqual(log.filter((l) => !l.startsWith("members")), ["role e viewer", "role c editor", "out e", "remove e", "add yeni@ornek.com"]);

    // refused: nothing changed, the organization view is not told
    refuse = true;
    fireEvent.change(container.querySelector("#role-e")!, { target: { value: "manager" } });
    await findByText(container, "İşlem reddedildi");
    assert.equal(changed, 5);
    unmount();
  });

  it("only the owner in the workspace while the organization has other members (review L-4)", async () => {
    const { api } = makeApi({ members: [FULL.members[0]], candidates: FULL.candidates });
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: true, api }));
    await findByTestId(container, "members-only-owner");
    assert.ok(container.querySelector("form[aria-labelledby='ac-title']"));
    unmount();
  });

  it("no longer reached: looks like not found, never like offline; the page re-reads the member (review M-6)", async () => {
    for (const [status, errCode] of [[403, "ROLE_FORBIDDEN"], [404, "WORKSPACE_NOT_FOUND"]] as const) {
      let denied = 0;
      const { api } = makeApi(FULL, {
        members: async () => ({ ok: false, status, offline: false, code: errCode, message: "x", details: [] }),
      });
      const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: false, api, onDenied: () => { denied++; } }));
      await findByTestId(container, "not-found");
      assert.ok(!container.textContent?.includes("Sunucuya ulaşılamıyor"), errCode);
      assert.equal(denied, 1);
      unmount();
    }
    // a dead network is still offline, with a retry
    const { api } = makeApi(FULL, {
      members: async () => ({ ok: false, status: 0, offline: true, code: "OFFLINE", message: "x", details: [] }),
    });
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: false, api }));
    await findByText(container, "Sunucuya ulaşılamıyor");
    assert.equal(container.querySelector("[data-testid='not-found']"), null);
    unmount();
  });

  it("removed from the workspace while acting: not found (review M-6)", async () => {
    let denied = 0;
    const { api } = makeApi(FULL, {
      removeFromWorkspace: async () => ({ ok: false, status: 404, offline: false, code: "WORKSPACE_NOT_FOUND", message: "Şirket bulunamadı.", details: [] }),
    });
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: false, api, onDenied: () => { denied++; } }));
    await findByText(container, "ece@ornek.com");
    fireEvent.click(container.querySelector("button[aria-label='ece@ornek.com üyesini şirketten çıkar']")!);
    await findByTestId(container, "not-found");
    assert.equal(denied, 1);
    unmount();
  });

  it("a rejected role change is shown; no second action while one is in flight", async () => {
    let release: (v: unknown) => void = () => {};
    let calls = 0;
    const { api } = makeApi(FULL, {
      setRole: () => { calls++; return new Promise((r) => { release = r; }); },
    });
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: false, api }));
    await findByText(container, "ece@ornek.com");
    fireEvent.change(container.querySelector("#role-e")!, { target: { value: "manager" } });
    fireEvent.change(container.querySelector("#role-e")!, { target: { value: "viewer" } });
    fireEvent.click(container.querySelector("button[aria-label='ece@ornek.com üyesini şirketten çıkar']")!);
    assert.equal(calls, 1);
    release({ ok: false, status: 403, offline: false, code: "ROLE_FORBIDDEN", message: "Bu işlem için bu şirkette Yönetici rolü gerekir.", details: [] });
    await findByText(container, "İşlem reddedildi");
    assert.ok(container.textContent?.includes("Yönetici rolü gerekir"));
    unmount();
  });

  it("member form: field errors, e-mail taken, submitting, keyboard order", async () => {
    let release: (v: unknown) => void = () => {};
    let calls = 0;
    const { api } = makeApi(FULL, {
      addMember: (i: { email: string }) => {
        calls++;
        if (i.email === "ece@ornek.com") {
          return Promise.resolve({ ok: false, status: 409, offline: false, code: "EMAIL_TAKEN", message: "Bu e-posta adresi zaten kullanımda.", details: [] });
        }
        return new Promise((r) => { release = r; });
      },
    });
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, isOwner: true, api }));
    await findByText(container, "ece@ornek.com");
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent === "Üye ekle")!);
    const form = await findByTestId(container, "member-form");
    assert.deepEqual([...form.querySelectorAll("input, select, button")].map((e) => e.id || e.textContent), ["mf-email", "mf-pass", "mf-role-a", "Üyeyi ekle", "Vazgeç"]);
    assert.deepEqual(await axeViolations(form), []);

    fireEvent.change(form.querySelector("#mf-email")!, { target: { value: "olmaz" } });
    fireEvent.change(form.querySelector("#mf-pass")!, { target: { value: "12345" } });
    fireEvent.submit(form);
    await tick();
    assert.ok(form.textContent?.includes("Geçerli bir e-posta adresi girin."));
    assert.ok(form.textContent?.includes("Parola en az 10 karakter olmalı (şu an 5)."));
    assert.equal(calls, 0);

    fireEvent.change(form.querySelector("#mf-email")!, { target: { value: "ece@ornek.com" } });
    fireEvent.change(form.querySelector("#mf-pass")!, { target: { value: "geciciSifre123" } });
    fireEvent.submit(form);
    await tick();
    assert.ok(form.textContent?.includes("Bu e-posta adresi zaten kullanımda."));

    fireEvent.change(form.querySelector("#mf-email")!, { target: { value: "yeni@ornek.com" } });
    fireEvent.submit(form);
    await tick();
    assert.equal(form.querySelector("button[type='submit']")?.getAttribute("aria-disabled"), "true");
    fireEvent.submit(form);
    assert.equal(calls, 2);
    release({ ok: true, data: { member: {} } });
    await tick();
    unmount();
  });

  it("summary on taken email, refusal and offline keeps the input (spec 0011 CB-1, CB-4)", async () => {
    const answers = [
      { ok: false, status: 409, offline: false, code: "EMAIL_TAKEN", message: "Bu e-posta adresi zaten kullanımda.", details: [] },
      { ok: false, status: 404, offline: false, code: "WORKSPACE_NOT_FOUND", message: "Şirket bulunamadı.", details: [] },
      { ok: false, status: 0, offline: true, code: "OFFLINE", message: "Sunucuya ulaşılamıyor. Bağlantınızı kontrol edip tekrar deneyin.", details: [] },
    ];
    const sent: unknown[] = [];
    const { api } = makeApi(FULL, { addMember: async (i: unknown) => { sent.push(i); return answers.shift(); } });
    const workspaces = [{ id: "b", name: "Badem Kahvaltı" }, { id: "a", name: "thedidivibe" }];
    const { container, unmount } = render(React.createElement(MembersPanel, { workspace: WS, workspaces, isOwner: true, api }));
    await findByText(container, "ece@ornek.com");
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent === "Üye ekle")!);
    const form = await findByTestId(container, "member-form");
    // the same list as the organization view, in the given order, nothing preselected — not even this workspace
    assert.deepEqual([...form.querySelectorAll("select")].map((s) => [s.id, (s as HTMLSelectElement).value]), [["mf-role-b", ""], ["mf-role-a", ""]]);
    assert.deepEqual(await axeViolations(form), []);

    fireEvent.change(form.querySelector("#mf-email")!, { target: { value: "ece@ornek.com" } });
    fireEvent.change(form.querySelector("#mf-pass")!, { target: { value: "geciciSifre123" } });
    fireEvent.change(form.querySelector("#mf-role-b")!, { target: { value: "manager" } });
    const summary = () => form.querySelector("[data-testid='member-form-summary']")!.textContent;
    for (const expected of [
      "Üye eklenmedi: bu e-postayla bir hesap zaten var.",
      "Üye eklenmedi: Şirket bulunamadı.",
      "Üye eklenmedi: Sunucuya ulaşılamıyor. Bağlantınızı kontrol edip tekrar deneyin.",
    ]) {
      fireEvent.submit(form);
      await tick();
      assert.equal(summary(), expected);
      assert.equal((form.querySelector("#mf-email") as HTMLInputElement).value, "ece@ornek.com");
      assert.equal((form.querySelector("#mf-role-b") as HTMLSelectElement).value, "manager");
    }
    assert.deepEqual(sent[0], { email: "ece@ornek.com", temporaryPassword: "geciciSifre123", workspaces: [{ workspaceId: "b", role: "manager" }] });
    unmount();
  });
});
