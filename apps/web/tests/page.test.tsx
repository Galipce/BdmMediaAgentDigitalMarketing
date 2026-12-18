import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";

const dom = new JSDOM("<!doctype html><html><body></body></html>", { url: "http://localhost/" });
globalThis.window = dom.window as unknown as Window & typeof globalThis;
globalThis.self = dom.window as unknown as Window & typeof globalThis;
globalThis.document = dom.window.document;
Object.defineProperty(globalThis, "navigator", { value: dom.window.navigator, configurable: true, writable: true });
globalThis.HTMLElement = dom.window.HTMLElement;
(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

type Me = {
  user: { id: string; email: string; role: string; isOwner: boolean; mustChangePassword: boolean };
  organization: { name: string } | null;
  workspaces: { id: string; name: string; kind: string; description: string; role: string }[];
};
let me: Me;
const calls: string[] = [];
/** A test may answer chosen requests itself (status + body); every other request gets the defaults. */
let answer: ((url: string, init?: RequestInit) => { status: number; body: unknown } | undefined) | null = null;
globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
  const url = String(input);
  calls.push(`${init?.method ?? "GET"} ${url}`.replace(/^GET /, ""));
  const json = (body: unknown, status = 200) =>
    new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  const custom = answer?.(url, init);
  if (custom) return json(custom.body, custom.status);
  if (url.includes("/api/auth/me")) return json({ id: "u1", email: me.user.email, role: "brand" });
  if (url === "/api/me") return json(me);
  if (url.includes("/api/workspaces")) return json({ workspaces: [], members: [], candidates: [] });
  if (url.includes("/api/org/members")) {
    return json({ members: [{ id: "u4", email: "sahip@ornek.com", isOwner: true, mustChangePassword: false, workspaces: [] }] });
  }
  if (url.includes("/api/briefs")) return json({ briefs: [] });
  return json({ status: "ok", service: "web", version: "test", timestamp: new Date().toISOString() });
}) as typeof fetch;

const React = await import("react");
const { render, findByTestId, findByText, fireEvent, waitFor, configure } = await import("@testing-library/react");
// R-03: under machine load the API-driven renders can exceed the 1 s default wait.
configure({ asyncUtilTimeout: 5000 });
const { default: HomePage } = await import("../src/app/page.tsx");
const { analysisOf, discoveryState, foundBrand, igConnection } = await import("./creator-fixtures.ts");

const ws = (id: string, name: string, role: string) => ({ id, name, kind: "creator", description: "", role });

describe("Panel page (spec 0009 AC-13, B-013)", () => {
  beforeEach(() => {
    calls.length = 0;
    answer = null;
    try {
      window.localStorage.clear();
    } catch {
      /* storage may be missing */
    }
  });

  it("one navigation with Story and Editör, no Briefler tab (AC-9)", async () => {
    // spec 0010 AC-9 (plan R-2): the Briefler tab is gone until 0011; Story and Editör stay
    me = {
      user: { id: "u1", email: "ece@ornek.com", role: "brand", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [ws("a", "thedidivibe", "editor")],
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "story-studio-section");
    assert.equal(container.querySelectorAll("nav").length, 1);
    const tabs = [...container.querySelectorAll("nav button")].map((b) => b.textContent?.trim());
    // plan 0012 T-2: a creator workspace now leads with Markalar (spec 0012 AC-1); no Briefler
    // spec 0018: Creator x Marka follows Markalar; spec 0017 C-7: Medya in every company
    assert.deepEqual(tabs, ["Markalar", "Creator x Marka", "Medya", "İçerik", "Story", "Editör"]);
    for (const gone of ["Briefler", "Marka Brief Paneli", "brief-001", "Yeni Kampanya Briefi"]) {
      assert.ok(!container.innerHTML.includes(gone), gone);
    }
    assert.ok(!calls.some((u) => u.includes("/api/briefs")));
    assert.ok(calls.includes("/api/me"));
    unmount();
  });

  it("a member with no workspace role sees only 'no access' (AC-10)", async () => {
    me = {
      user: { id: "u2", email: "eski@ornek.com", role: "creator", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [],
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "no-access");
    assert.equal(container.querySelectorAll("nav button").length, 0);
    assert.equal(container.querySelector("[data-testid='story-studio-section']"), null);
    assert.ok(container.textContent?.includes("BDM Media"));
    unmount();
  });

  it("the first sign-in shows only the password step (AC-4)", async () => {
    me = {
      user: { id: "u3", email: "yeni@ornek.com", role: "creator", isOwner: false, mustChangePassword: true },
      organization: { name: "BDM Media" },
      workspaces: [],
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByText(container, "Şifreni belirle");
    assert.equal(container.querySelectorAll("nav button").length, 0);
    assert.equal(container.querySelector("[data-testid='story-studio-section']"), null);
    unmount();
  });

  it("the owner without workspaces is asked for the first one", async () => {
    me = {
      user: { id: "u4", email: "sahip@ornek.com", role: "creator", isOwner: true, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [],
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "workspaces-empty");
    assert.ok(container.textContent?.includes("İlk şirketini oluştur"));
    // review M-5: the organization's members are reachable before any workspace exists
    await findByTestId(container, "org-members-panel");
    unmount();
  });

  it("a Yönetici lowered to Editör while opening Ayarlar sees 'not found', never offline (review round 2 M-A)", async () => {
    me = {
      user: { id: "u5", email: "yonetici@ornek.com", role: "creator", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [ws("a", "thedidivibe", "manager")],
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "story-studio-section");
    const settingsTab = [...container.querySelectorAll("nav button")].find((b) => b.textContent?.trim() === "Ayarlar");
    assert.ok(settingsTab, "a Yönetici has the Ayarlar tab");

    // the owner lowers the role meanwhile: the server now says ROLE_FORBIDDEN and /api/me says editor
    me = { ...me, workspaces: [ws("a", "thedidivibe", "editor")] };
    answer = (url) =>
      url.includes("/api/workspaces/a/members")
        ? { status: 403, body: { error: { code: "ROLE_FORBIDDEN", message: "Bu işlem için bu şirkette Yönetici rolü gerekir.", details: [] } } }
        : undefined;
    fireEvent.click(settingsTab!);
    await findByTestId(container, "not-found");
    await waitFor(() => assert.equal(container.querySelector("[data-testid='settings-section']"), null));
    assert.ok(!container.textContent?.includes("Sunucuya ulaşılamıyor"));
    assert.equal(container.querySelector("[data-testid='story-studio-section']"), null);
    // the member was re-read after the refusal
    assert.ok(calls.filter((u) => u === "/api/me").length >= 2);
    unmount();
  });

  it("removing a member from the organization reloads the workspace's members (review round 2 L-E)", async () => {
    me = {
      user: { id: "u4", email: "sahip@ornek.com", role: "creator", isOwner: true, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [ws("a", "thedidivibe", "manager")],
    };
    let removed = false;
    answer = (url, init) => {
      if (url === "/api/org/members/e" && init?.method === "DELETE") {
        removed = true;
        return { status: 204, body: null };
      }
      if (url === "/api/org/members") {
        const members = [{ id: "u4", email: "sahip@ornek.com", isOwner: true, mustChangePassword: false, workspaces: [{ workspaceId: "a", role: "manager" }] }];
        if (!removed) members.push({ id: "e", email: "ece@ornek.com", isOwner: false, mustChangePassword: false, workspaces: [{ workspaceId: "a", role: "editor" }] });
        return { status: 200, body: { members } };
      }
      if (url === "/api/workspaces/a/members") {
        const members = [{ id: "u4", email: "sahip@ornek.com", role: "manager", isOwner: true }];
        if (!removed) members.push({ id: "e", email: "ece@ornek.com", role: "editor", isOwner: false });
        return { status: 200, body: { members, candidates: [] } };
      }
      if (url === "/api/workspaces") return { status: 200, body: { workspaces: me.workspaces } };
      return undefined;
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "story-studio-section");
    fireEvent.click([...container.querySelectorAll("nav button")].find((b) => b.textContent?.trim() === "Ayarlar")!);
    const workspaceMembers = await findByTestId(container, "members-panel");
    await waitFor(() => assert.ok(workspaceMembers.textContent?.includes("ece@ornek.com")));
    const before = calls.filter((u) => u === "/api/workspaces/a/members").length;

    const org = await findByTestId(container, "org-members-panel");
    await waitFor(() => assert.ok(org.querySelector("button[aria-label='ece@ornek.com üyesini organizasyondan kaldır']")));
    fireEvent.click(org.querySelector("button[aria-label='ece@ornek.com üyesini organizasyondan kaldır']")!);
    const confirm = await findByTestId(container, "org-remove-confirm");
    fireEvent.click([...confirm.querySelectorAll("button")].find((b) => b.textContent === "Evet, kaldır")!);

    await waitFor(() => assert.ok(calls.filter((u) => u === "/api/workspaces/a/members").length > before));
    await waitFor(() => {
      const panel = container.querySelector("[data-testid='members-panel']");
      assert.ok(panel && !panel.textContent?.includes("ece@ornek.com"));
    });
    assert.ok(calls.includes("DELETE /api/org/members/e"));
    unmount();
  });

  it("a role given in the workspace panel shows in the organization view (review round 3 L-2)", async () => {
    me = {
      user: { id: "u4", email: "sahip@ornek.com", role: "creator", isOwner: true, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [ws("a", "thedidivibe", "manager")],
    };
    let granted = false;
    answer = (url, init) => {
      if (url === "/api/workspaces/a/members/e" && init?.method === "PUT") {
        granted = true;
        return {
          status: 200,
          body: {
            members: [{ id: "u4", email: "sahip@ornek.com", role: "manager", isOwner: true }, { id: "e", email: "ece@ornek.com", role: "editor", isOwner: false }],
            candidates: [],
          },
        };
      }
      if (url === "/api/workspaces/a/members") {
        const members = [{ id: "u4", email: "sahip@ornek.com", role: "manager", isOwner: true }];
        if (granted) members.push({ id: "e", email: "ece@ornek.com", role: "editor", isOwner: false });
        return { status: 200, body: { members, candidates: granted ? [] : [{ id: "e", email: "ece@ornek.com" }] } };
      }
      if (url === "/api/org/members") {
        return {
          status: 200,
          body: {
            members: [
              { id: "u4", email: "sahip@ornek.com", isOwner: true, mustChangePassword: false, workspaces: [{ workspaceId: "a", role: "manager" }] },
              { id: "e", email: "ece@ornek.com", isOwner: false, mustChangePassword: false, workspaces: granted ? [{ workspaceId: "a", role: "editor" }] : [] },
            ],
          },
        };
      }
      if (url === "/api/workspaces") return { status: 200, body: { workspaces: me.workspaces } };
      return undefined;
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "story-studio-section");
    fireEvent.click([...container.querySelectorAll("nav button")].find((b) => b.textContent?.trim() === "Ayarlar")!);
    const org = await findByTestId(container, "org-members-panel");
    await waitFor(() => assert.ok(org.textContent?.includes("Hiçbir şirkette rolü yok")));

    const grant = await waitFor(() => {
      const form = container.querySelector("form[aria-labelledby='ac-title']");
      assert.ok(form);
      return form as HTMLFormElement;
    });
    fireEvent.submit(grant);
    await waitFor(() => {
      const view = container.querySelector("[data-testid='org-members-panel']");
      assert.ok(view?.textContent?.includes("thedidivibe: Editör"));
      assert.ok(!view?.textContent?.includes("Hiçbir şirkette rolü yok"));
    });
    assert.ok(calls.includes("PUT /api/workspaces/a/members/e"));
    unmount();
  });
  it("Markalar tab only for a creator workspace (spec 0012 AC-1)", async () => {
    me = {
      user: { id: "u6", email: "ece@ornek.com", role: "creator", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [
        ws("a", "thedidivibe", "editor"),
        { id: "b", name: "Badem Kahvaltı", kind: "local_business", description: "", role: "editor" },
      ],
    };
    answer = (url) => (url === "/api/workspaces/a/brands" ? { status: 200, body: { brands: [] } } : undefined);
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "story-studio-section");
    const tabs = () => [...container.querySelectorAll("nav button")].map((b) => b.textContent?.trim());
    assert.equal(tabs()[0], "Markalar");
    fireEvent.click([...container.querySelectorAll("nav button")].find((b) => b.textContent?.trim() === "Markalar")!);
    await findByTestId(container, "brands-empty");
    assert.ok(calls.includes("/api/workspaces/a/brands"));

    // the local business: no Markalar tab, and the open Markalar falls back to Story
    const select = container.querySelector("header select") as HTMLSelectElement | null;
    if (select) {
      fireEvent.change(select, { target: { value: "b" } });
    } else {
      fireEvent.click(await findByText(container, "Badem Kahvaltı"));
    }
    await findByTestId(container, "story-studio-section");
    assert.ok(!tabs().includes("Markalar"));
    assert.equal(container.querySelector("[data-testid='brands-panel']"), null);
    unmount();
  });
it("Creator x Marka: creator only; Meta's return opens Ayarlar › Bağlı hesaplar on that workspace (spec 0022 M-1; was 0018 AC-1: Creator x Marka)", async () => {
    // expected behaviour changed (spec 0022 R-11, plan M-1): the connection lives on Settings now
    me = {
      user: { id: "u7", email: "ayse@ornek.com", role: "creator", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [
        { id: "b", name: "Badem Kahvaltı", kind: "local_business", description: "", role: "manager" },
        ws("a", "thedidivibe", "manager"),
      ],
    };
    const linked = igConnection({ accessExpiresAt: "2099-02-13T11:20:00Z" });
    answer = (url) => {
      if (url === "/api/workspaces/a/instagram?counts=1") return { status: 200, body: { connection: { ...linked, followers: { instagram: 18400, page: null } } } };
      if (url === "/api/workspaces/a/instagram") return { status: 200, body: { connection: linked } };
      if (url === "/api/workspaces/a/creator/analysis") return { status: 200, body: { analysis: null, remainingToday: 3, running: false } };
      return undefined;
    };
    window.history.replaceState(null, "", "/?instagram=connected&workspace=a");
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "meta-connection");
    await findByText(container, "Meta hesabı bağlandı.");
    assert.ok(container.querySelector("[data-testid='settings-section']"));
    assert.equal(window.location.search, "");
    const tabs = [...container.querySelectorAll("nav button")].map((b) => b.textContent?.trim());
    assert.deepEqual(tabs.slice(0, 2), ["Markalar", "Creator x Marka"]);
    // review L-2: said once; leaving the tab and coming back does not say it again
    const tab = (name: string) => [...container.querySelectorAll("nav button")].find((b) => b.textContent?.trim() === name)!;
    fireEvent.click(tab("Creator x Marka"));
    await findByTestId(container, "creator-analysis");
    fireEvent.click(tab("Ayarlar"));
    await findByTestId(container, "meta-connection");
    await waitFor(() => assert.match(container.textContent!, /18.400 takipçi/));
    assert.doesNotMatch(container.textContent!, /Meta hesabı bağlandı./);
    // the local business has no Creator x Marka tab and falls back to Story
    fireEvent.click(tab("Story"));
    const select = container.querySelector("header select") as HTMLSelectElement | null;
    if (select) fireEvent.change(select, { target: { value: "b" } });
    else fireEvent.click(await findByText(container, "Badem Kahvaltı"));
    await findByTestId(container, "story-studio-section");
    assert.ok(![...container.querySelectorAll("nav button")].some((b) => b.textContent?.trim() === "Creator x Marka"));
    assert.equal(container.querySelector("[data-testid='creator-panel']"), null);
    unmount();
  });

  it("Meta's return for a member without Settings changes no tab (spec 0022 M-1)", async () => {
    me = {
      user: { id: "u9", email: "mert@ornek.com", role: "creator", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [ws("a", "thedidivibe", "editor")],
    };
    answer = (url) => {
      if (url.startsWith("/api/workspaces/a/instagram")) return { status: 200, body: { connection: igConnection() } };
      return undefined;
    };
    window.history.replaceState(null, "", "/?instagram=connected&workspace=a");
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "story-studio-section");
    assert.equal(container.querySelector("[data-testid='settings-section']"), null);
    assert.equal(container.querySelector("[data-testid='meta-connection']"), null);
    assert.equal(container.querySelector("[data-testid='not-found']"), null);
    assert.equal(window.location.search, "");
    unmount();
  });

  it("a found brand fills the add form once; after cancel or another tab the form starts empty (spec 0020 AC-7, review F-8)", async () => {
    me = {
      user: { id: "u8", email: "ayse@ornek.com", role: "creator", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [ws("a", "thedidivibe", "editor")],
    };
    answer = (url) => {
      if (url === "/api/workspaces/a/instagram") return { status: 200, body: { connection: igConnection({ accessExpiresAt: "2099-02-13T11:20:00Z" }) } };
      if (url === "/api/workspaces/a/creator/analysis") return { status: 200, body: { analysis: analysisOf(), remainingToday: 3, running: false } };
      if (url === "/api/workspaces/a/creator/discovery") {
        return {
          status: 200,
          body: discoveryState(["Kahvaltılık ürünler", "Kahve"], {
            categories: [
              { category: "Kahvaltılık ürünler", result: null, running: false },
              { category: "Kahve", result: { generatedAt: "2026-12-17T07:20:00Z", generatedBy: "ayse@ornek.com", brands: [foundBrand()] }, running: false },
            ],
          }),
        };
      }
      if (url === "/api/workspaces/a/brands") return { status: 200, body: { brands: [] } };
      return undefined;
    };
    window.history.replaceState(null, "", "/");
    const { container, unmount } = render(React.createElement(HomePage));
    const tab = (name: string) => [...container.querySelectorAll("nav button")].find((b) => b.textContent?.trim() === name)!;
    const add = async () => {
      fireEvent.click(tab("Creator x Marka"));
      const section = await findByTestId(container, "category-discovery");
      await findByText(section, "Atlas Aktif");
      fireEvent.click([...section.querySelectorAll("button")].find((b) => b.textContent?.startsWith("Marka olarak ekle"))!);
      return findByTestId(container, "brand-form");
    };
    const notice = () => container.querySelector("[data-testid='brand-form-notice']");
    const emptyForm = async () => {
      fireEvent.click(await findByText(container, "İlk markayı ekle"));
      const form = await findByTestId(container, "brand-form");
      assert.equal((form.querySelector("#bf-name") as HTMLInputElement).value, "");
      assert.equal(notice(), null);
    };
    await findByTestId(container, "story-studio-section");
    // add, then cancel: the form does not come back filled
    let form = await add();
    assert.equal((form.querySelector("#bf-name") as HTMLInputElement).value, "Atlas Aktif");
    assert.ok(notice());
    fireEvent.click([...form.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Vazgeç")!);
    await findByTestId(container, "brands-empty");
    await emptyForm();
    // add, then leave for another tab and come back: the Markalar tab opens on its start screen
    form = await add();
    assert.ok(notice());
    fireEvent.click(tab("Story"));
    await findByTestId(container, "story-studio-section");
    fireEvent.click(tab("Markalar"));
    await findByTestId(container, "brands-empty");
    assert.equal(container.querySelector("[data-testid='brand-form']"), null);
    await emptyForm();
    unmount();
  });

  it("Medya tab in every company, local business too (spec 0017 C-7, AC-1)", async () => {
    me = {
      user: { id: "u7", email: "ece@ornek.com", role: "creator", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [{ id: "b", name: "Badem Kahvaltı", kind: "local_business", description: "", role: "viewer" }],
    };
    answer = (url) =>
      url === "/api/workspaces/b/media"
        ? { status: 200, body: { items: [], usage: { usedBytes: 0, limitBytes: 20 * 1024 ** 3 } } }
        : undefined;
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "story-studio-section");
    const tabs = [...container.querySelectorAll("nav button")].map((b) => b.textContent?.trim());
    assert.deepEqual(tabs, ["Medya", "İçerik", "Story", "Editör"]);
    fireEvent.click([...container.querySelectorAll("nav button")].find((b) => b.textContent?.trim() === "Medya")!);
    await findByTestId(container, "media-empty");
    assert.ok(calls.includes("/api/workspaces/b/media"));
    assert.equal(
      [...container.querySelectorAll("nav button")].find((b) => b.textContent?.trim() === "Medya")?.getAttribute("aria-current"),
      "page",
    );
    assert.match(container.textContent!, /Dosyaları bu şirketin Editörleri ve Yöneticileri yükler./);
    unmount();
  });
});
