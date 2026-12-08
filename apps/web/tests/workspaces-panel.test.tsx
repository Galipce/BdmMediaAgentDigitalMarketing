import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { Workspace } from "@bdm/shared";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findByText, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { WorkspacesPanel } = await import("../src/components/settings/workspaces-panel.tsx");

type Fail = { ok: false; status: number; offline: boolean; code: string; message: string; details: { field: string; code: string; message: string }[] };
const OFFLINE: Fail = { ok: false, status: 0, offline: true, code: "OFFLINE", message: "Sunucuya ulaşılamıyor.", details: [] };
const W = (id: string, name: string): Workspace => ({ id, name, kind: "creator", description: "", role: "manager", memberCount: 2 });
const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });

function apiWith(list: () => Promise<{ ok: true; data: { workspaces: Workspace[] } } | Fail>, create?: (i: unknown) => Promise<unknown>) {
  const sent: unknown[] = [];
  return {
    sent,
    api: {
      list,
      create: async (input: unknown) => { sent.push(input); return (create ? create(input) : { ok: true, data: { workspace: W("n", "Yeni") } }) as never; },
      edit: async (_id: string, input: unknown) => { sent.push(input); return { ok: true, data: { workspace: W("a", "thedidivibe") } } as never; },
    },
  };
}

describe("Workspaces settings (spec 0010 AC-3, AC-11)", () => {
  it("list: name, kind and member count; edit opens the form with the values", async () => {
    const { api } = apiWith(async () => ({ ok: true, data: { workspaces: [W("a", "thedidivibe"), W("b", "Badem Kahvaltı")] } }));
    const { container, unmount } = render(React.createElement(WorkspacesPanel, { api }));
    await findByText(container, "Badem Kahvaltı");
    assert.ok(container.textContent?.includes("Creator hesabı · 2 üye"));
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.click(container.querySelector("button[aria-label='thedidivibe şirketini düzenle']")!);
    assert.equal((container.querySelector("#wf-name") as HTMLInputElement).value, "thedidivibe");
    unmount();
  });

  it("empty: the first workspace call to action", async () => {
    const { api } = apiWith(async () => ({ ok: true, data: { workspaces: [] } }));
    const { container, unmount } = render(React.createElement(WorkspacesPanel, { api }));
    await findByTestId(container, "workspaces-empty");
    assert.ok(container.textContent?.includes("İlk şirketini oluştur"));
    unmount();
  });

  it("loading, then the server cannot be reached with a retry", async () => {
    let first = true;
    const { api } = apiWith(async () => {
      if (first) { first = false; return OFFLINE; }
      return { ok: true, data: { workspaces: [W("a", "thedidivibe")] } };
    });
    const { container, unmount } = render(React.createElement(WorkspacesPanel, { api }));
    assert.ok(container.querySelector("[data-testid='workspaces-loading']"));
    await findByText(container, "Sunucuya ulaşılamıyor");
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent === "Tekrar dene")!);
    await findByText(container, "thedidivibe");
    unmount();
  });

  it("form: field errors, name taken, and no second send while submitting", async () => {
    let release: (v: unknown) => void = () => {};
    let calls = 0;
    const { api, sent } = apiWith(async () => ({ ok: true, data: { workspaces: [] } }), (input) => {
      calls++;
      if ((input as { name: string }).name === "Badem") {
        return Promise.resolve({ ok: false, status: 409, offline: false, code: "WORKSPACE_NAME_TAKEN", message: "Bu adla bir şirket zaten var.", details: [] });
      }
      return new Promise((r) => { release = r; });
    });
    const { container, unmount } = render(React.createElement(WorkspacesPanel, { api }));
    await findByTestId(container, "workspaces-empty");
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent === "İlk şirketini oluştur")!);
    const form = await findByTestId(container, "workspace-form");

    // empty name, no kind, a 501-character description: three errors, nothing sent, focus on the name
    fireEvent.change(container.querySelector("#wf-desc")!, { target: { value: "d".repeat(501) } });
    fireEvent.submit(form);
    await tick();
    assert.ok(container.textContent?.includes("Şirket adı 1 ile 80 karakter arasında olmalı (şu an 0)."));
    assert.ok(container.textContent?.includes("Şirket türünü seçin."));
    assert.ok(container.textContent?.includes("Açıklama en fazla 500 karakter olmalı (şu an 501)."));
    assert.equal(document.activeElement?.id, "wf-name");
    assert.equal(sent.length, 0);

    // the name already exists
    fireEvent.change(container.querySelector("#wf-name")!, { target: { value: "Badem" } });
    fireEvent.click(container.querySelector("#wf-kind-local_business")!);
    fireEvent.change(container.querySelector("#wf-desc")!, { target: { value: "" } });
    fireEvent.submit(form);
    await tick();
    assert.ok(container.textContent?.includes("Bu adla bir şirket zaten var."));
    assert.equal(container.querySelector("#wf-name")?.getAttribute("aria-invalid"), "true");

    // submitting: one send only
    fireEvent.change(container.querySelector("#wf-name")!, { target: { value: "Badem Kahvaltı" } });
    fireEvent.submit(form);
    await tick();
    const button = container.querySelector("button[type='submit']")!;
    assert.equal(button.getAttribute("aria-disabled"), "true");
    fireEvent.submit(form);
    fireEvent.submit(form);
    assert.equal(calls, 2);
    release({ ok: true, data: { workspace: W("n", "Badem Kahvaltı") } });
    await tick();
    unmount();
  });

  it("no longer the owner: 'not found', never offline; the page re-reads the member (review round 2 M-A)", async () => {
    const ownerOnly: Fail = { ok: false, status: 403, offline: false, code: "OWNER_ONLY", message: "Bu işlemi yalnızca organizasyon sahibi yapabilir.", details: [] };

    // the list is refused
    let denied = 0;
    const listed = apiWith(async () => ownerOnly);
    const one = render(React.createElement(WorkspacesPanel, { api: listed.api, onDenied: () => { denied++; } }));
    await findByTestId(one.container, "not-found");
    assert.ok(!one.container.textContent?.includes("Sunucuya ulaşılamıyor"));
    assert.equal(denied, 1);
    one.unmount();

    // saving is refused
    denied = 0;
    const saving = apiWith(async () => ({ ok: true, data: { workspaces: [W("a", "thedidivibe")] } }), async () => ownerOnly);
    const two = render(React.createElement(WorkspacesPanel, { api: saving.api, onDenied: () => { denied++; } }));
    await findByText(two.container, "thedidivibe");
    fireEvent.click([...two.container.querySelectorAll("button")].find((b) => b.textContent === "Yeni şirket")!);
    const form = await findByTestId(two.container, "workspace-form");
    fireEvent.change(two.container.querySelector("#wf-name")!, { target: { value: "Badem Kahvaltı" } });
    fireEvent.click(two.container.querySelector("#wf-kind-local_business")!);
    fireEvent.submit(form);
    await findByTestId(two.container, "not-found");
    assert.equal(two.container.querySelector("[data-testid='workspace-form']"), null);
    assert.equal(denied, 1);
    assert.equal(saving.sent.length, 1);
    two.unmount();

    // a dead network stays offline
    const three = render(React.createElement(WorkspacesPanel, { api: apiWith(async () => OFFLINE).api }));
    await findByText(three.container, "Sunucuya ulaşılamıyor");
    assert.equal(three.container.querySelector("[data-testid='not-found']"), null);
    three.unmount();
  });
});
