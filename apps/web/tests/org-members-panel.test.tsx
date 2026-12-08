import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { OrgMember } from "@bdm/shared";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findByText, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { OrgMembersPanel } = await import("../src/components/settings/org-members-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const WORKSPACES = [{ id: "a", name: "thedidivibe" }, { id: "b", name: "Badem Kahvaltı" }];
const MEMBERS: OrgMember[] = [
  { id: "o", email: "sahip@ornek.com", isOwner: true, mustChangePassword: false, workspaces: [] },
  { id: "e", email: "ece@ornek.com", isOwner: false, mustChangePassword: false, workspaces: [{ workspaceId: "a", role: "editor" }, { workspaceId: "b", role: "viewer" }] },
  { id: "m", email: "eski.marka@ornek.com", isOwner: false, mustChangePassword: false, workspaces: [] },
  { id: "y", email: "yeni@ornek.com", isOwner: false, mustChangePassword: true, workspaces: [] },
];

function makeApi(members: OrgMember[], overrides: Record<string, unknown> = {}) {
  const log: string[] = [];
  const api = {
    orgMembers: async () => { log.push("list"); return { ok: true, data: { members } }; },
    addMember: async (i: { email: string; workspaces?: unknown }) => { log.push(`add ${i.email} ${JSON.stringify(i.workspaces ?? null)}`); return { ok: true, data: { member: {} } }; },
    removeMember: async (u: string) => { log.push(`remove ${u}`); return { ok: true, data: null }; },
    ...overrides,
  };
  return { api: api as never, log };
}

describe("Organization members (spec 0010 R-4, review M-5)", () => {
  it("lists every member with each workspace role, the roleless ones too", async () => {
    const { api } = makeApi(MEMBERS);
    const { container, unmount } = render(React.createElement(OrgMembersPanel, { workspaces: WORKSPACES, api }));
    assert.ok(container.querySelector("[data-testid='org-members-loading']"));
    await findByText(container, "eski.marka@ornek.com");
    const rows = [...container.querySelectorAll("[data-testid='org-member']")].map((r) => r.textContent ?? "");
    assert.equal(rows.length, 4);
    assert.ok(rows[0].includes("Organizasyon sahibi · Her şirkette Yönetici"));
    assert.ok(rows[1].includes("thedidivibe: Editör · Badem Kahvaltı: İzleyici"));
    assert.ok(rows[2].includes("Hiçbir şirkette rolü yok"));
    assert.ok(rows[3].includes("İlk girişini bekliyor"));
    // the owner cannot be removed; everyone else can
    assert.equal(container.querySelector("button[aria-label='sahip@ornek.com üyesini organizasyondan kaldır']"), null);
    assert.ok(container.querySelector("button[aria-label='eski.marka@ornek.com üyesini organizasyondan kaldır']"));
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("removes a roleless member only after the confirmation", async () => {
    let changed = 0;
    const { api, log } = makeApi(MEMBERS);
    const { container, unmount } = render(React.createElement(OrgMembersPanel, { workspaces: WORKSPACES, api, onChanged: () => { changed++; } }));
    await findByText(container, "eski.marka@ornek.com");
    fireEvent.click(container.querySelector("button[aria-label='eski.marka@ornek.com üyesini organizasyondan kaldır']")!);
    const confirm = await findByTestId(container, "org-remove-confirm");
    assert.equal(confirm.getAttribute("role"), "alertdialog");
    assert.ok(!log.some((l) => l.startsWith("remove")));
    fireEvent.click([...confirm.querySelectorAll("button")].find((b) => b.textContent === "Vazgeç")!);
    assert.equal(container.querySelector("[data-testid='org-remove-confirm']"), null);

    fireEvent.click(container.querySelector("button[aria-label='eski.marka@ornek.com üyesini organizasyondan kaldır']")!);
    const again = await findByTestId(container, "org-remove-confirm");
    fireEvent.click([...again.querySelectorAll("button")].find((b) => b.textContent === "Evet, kaldır")!);
    await tick();
    assert.ok(log.includes("remove m"));
    assert.equal(changed, 1);
    assert.equal(container.querySelector("[data-testid='org-remove-confirm']"), null);
    unmount();
  });

  it("a rejected removal is shown and the confirmation stays", async () => {
    const { api } = makeApi(MEMBERS, {
      removeMember: async () => ({ ok: false, status: 403, offline: false, code: "OWNER_PROTECTED", message: "Organizasyon sahibi kaldırılamaz.", details: [] }),
    });
    const { container, unmount } = render(React.createElement(OrgMembersPanel, { workspaces: WORKSPACES, api }));
    await findByText(container, "ece@ornek.com");
    fireEvent.click(container.querySelector("button[aria-label='ece@ornek.com üyesini organizasyondan kaldır']")!);
    const confirm = await findByTestId(container, "org-remove-confirm");
    fireEvent.click([...confirm.querySelectorAll("button")].find((b) => b.textContent === "Evet, kaldır")!);
    // OWNER_PROTECTED is a 403 but not "you do not reach this": a rejected action, not "not found"
    await findByText(container, "İşlem reddedildi");
    assert.ok(container.textContent?.includes("Organizasyon sahibi kaldırılamaz."));
    assert.equal(container.querySelector("[data-testid='not-found']"), null);
    assert.ok(container.querySelector("[data-testid='org-remove-confirm']"));
    unmount();
  });

  it("adds a member without a workspace role from the organization view", async () => {
    const { api, log } = makeApi(MEMBERS);
    const { container, unmount } = render(React.createElement(OrgMembersPanel, { workspaces: WORKSPACES, api }));
    await findByText(container, "ece@ornek.com");
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent === "Üye ekle")!);
    const form = await findByTestId(container, "member-form");
    assert.deepEqual([...form.querySelectorAll("input, select, button")].map((e) => e.id || e.textContent), ["mf-email", "mf-pass", "mf-role-a", "mf-role-b", "Üyeyi ekle", "Vazgeç"]);
    assert.deepEqual(await axeViolations(form), []);
    fireEvent.change(form.querySelector("#mf-email")!, { target: { value: "Yeni.Uye@Ornek.com " } });
    fireEvent.change(form.querySelector("#mf-pass")!, { target: { value: "geciciSifre123" } });
    fireEvent.submit(form);
    await tick();
    assert.ok(log.includes("add yeni.uye@ornek.com null"));
    await findByTestId(container, "org-members-panel");
    unmount();
  });

  it("adding when no longer the owner looks like not found (review round 2 I-B)", async () => {
    let denied = 0;
    const { api } = makeApi(MEMBERS, {
      addMember: async () => ({ ok: false, status: 403, offline: false, code: "OWNER_ONLY", message: "x", details: [] }),
    });
    const { container, unmount } = render(React.createElement(OrgMembersPanel, { workspaces: WORKSPACES, api, onDenied: () => { denied++; } }));
    await findByText(container, "ece@ornek.com");
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent === "Üye ekle")!);
    const form = await findByTestId(container, "member-form");
    fireEvent.change(form.querySelector("#mf-email")!, { target: { value: "yeni@ornek.com" } });
    fireEvent.change(form.querySelector("#mf-pass")!, { target: { value: "geciciSifre123" } });
    fireEvent.submit(form);
    await findByTestId(container, "not-found");
    assert.equal(container.querySelector("[data-testid='member-form']"), null);
    assert.equal(denied, 1);
    unmount();
  });

  it("only the owner, offline with retry, and not reached looks like not found", async () => {
    const solo = makeApi([MEMBERS[0]]);
    const one = render(React.createElement(OrgMembersPanel, { workspaces: [], api: solo.api }));
    await findByTestId(one.container, "org-members-only-owner");
    one.unmount();

    let fail = true;
    const offline = makeApi(MEMBERS, {
      orgMembers: async () => (fail ? { ok: false, status: 0, offline: true, code: "OFFLINE", message: "x", details: [] } : { ok: true, data: { members: MEMBERS } }),
    });
    const two = render(React.createElement(OrgMembersPanel, { workspaces: WORKSPACES, api: offline.api }));
    await findByText(two.container, "Sunucuya ulaşılamıyor");
    fail = false;
    fireEvent.click([...two.container.querySelectorAll("button")].find((b) => b.textContent === "Tekrar dene")!);
    await findByText(two.container, "ece@ornek.com");
    two.unmount();

    let denied = 0;
    const gone = makeApi(MEMBERS, {
      orgMembers: async () => ({ ok: false, status: 403, offline: false, code: "OWNER_ONLY", message: "x", details: [] }),
    });
    const three = render(React.createElement(OrgMembersPanel, { workspaces: WORKSPACES, api: gone.api, onDenied: () => { denied++; } }));
    await findByTestId(three.container, "not-found");
    assert.ok(!three.container.textContent?.includes("Sunucuya ulaşılamıyor"));
    assert.equal(denied, 1);
    three.unmount();
  });

  it("adds a member with roles in two workspaces and shows them (spec 0011 CB-2)", async () => {
    const members = [...MEMBERS];
    let changed = 0;
    const { api, log } = makeApi(members, {
      orgMembers: async () => { log.push("list"); return { ok: true, data: { members: [...members] } }; },
      addMember: async (i: { email: string; workspaces?: { workspaceId: string; role: "manager" | "editor" | "viewer" }[] }) => {
        log.push(`add ${i.email} ${JSON.stringify(i.workspaces ?? null)}`);
        members.push({ id: "n", email: i.email, isOwner: false, mustChangePassword: true, workspaces: i.workspaces ?? [] });
        return { ok: true, data: { member: {} } };
      },
    });
    const { container, unmount } = render(React.createElement(OrgMembersPanel, { workspaces: WORKSPACES, api, onChanged: () => { changed++; } }));
    await findByText(container, "ece@ornek.com");
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent === "Üye ekle")!);
    const form = await findByTestId(container, "member-form");
    // opened from the organization view: none preselected
    assert.deepEqual([...form.querySelectorAll("select")].map((s) => (s as HTMLSelectElement).value), ["", ""]);
    fireEvent.change(form.querySelector("#mf-email")!, { target: { value: "iki.rol@ornek.com" } });
    fireEvent.change(form.querySelector("#mf-pass")!, { target: { value: "geciciSifre123" } });
    fireEvent.change(form.querySelector("#mf-role-a")!, { target: { value: "manager" } });
    fireEvent.change(form.querySelector("#mf-role-b")!, { target: { value: "viewer" } });
    fireEvent.submit(form);
    await findByText(container, "iki.rol@ornek.com");
    assert.ok(log.includes('add iki.rol@ornek.com [{"workspaceId":"a","role":"manager"},{"workspaceId":"b","role":"viewer"}]'));
    // the organization view shows the new roles without a page reload
    const row = [...container.querySelectorAll("[data-testid='org-member']")].find((r) => r.textContent?.includes("iki.rol@ornek.com"));
    assert.ok(row?.textContent?.includes("thedidivibe: Yönetici · Badem Kahvaltı: İzleyici"));
    assert.equal(changed, 1);
    unmount();
  });

  it("a refused or failed add ends in the form's summary (spec 0011 CB-4)", async () => {
    const answers = [
      { ok: false, status: 409, offline: false, code: "EMAIL_TAKEN", message: "Bu e-posta adresi zaten kullanımda.", details: [] },
      { ok: false, status: 404, offline: false, code: "WORKSPACE_NOT_FOUND", message: "Şirket bulunamadı.", details: [] },
      { ok: false, status: 0, offline: true, code: "OFFLINE", message: "Sunucuya ulaşılamıyor. Bağlantınızı kontrol edip tekrar deneyin.", details: [] },
    ];
    const { api } = makeApi(MEMBERS, { addMember: async () => answers.shift() });
    const { container, unmount } = render(React.createElement(OrgMembersPanel, { workspaces: WORKSPACES, api }));
    await findByText(container, "ece@ornek.com");
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent === "Üye ekle")!);
    const form = await findByTestId(container, "member-form");
    fireEvent.change(form.querySelector("#mf-email")!, { target: { value: "ece@ornek.com" } });
    fireEvent.change(form.querySelector("#mf-pass")!, { target: { value: "geciciSifre123" } });
    fireEvent.change(form.querySelector("#mf-role-b")!, { target: { value: "editor" } });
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
      assert.equal((form.querySelector("#mf-role-b") as HTMLSelectElement).value, "editor");
      assert.equal(container.querySelector("[data-testid='not-found']"), null);
    }
    unmount();
  });
});
