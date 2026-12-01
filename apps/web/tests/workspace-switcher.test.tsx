import { dom } from "./dom-setup.ts";
import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import type { Workspace } from "@bdm/shared";

const React = await import("react");
const { render, fireEvent } = await import("@testing-library/react");
const { WorkspaceSwitcher } = await import("../src/components/workspace-switcher.tsx");
const { pickWorkspace, rememberWorkspace, rememberedWorkspace } = await import("../src/lib/workspaces-client.ts");

const ws = (id: string, name: string, role: Workspace["role"] = "editor"): Workspace => ({ id, name, kind: "creator", description: "", role });
const A = ws("a", "thedidivibe", "manager");
const B = ws("b", "Badem Kahvaltı", "viewer");

describe("Workspace switcher (spec 0010 AC-8)", () => {
  beforeEach(() => dom.window.localStorage.clear());

  it("lists only the reachable workspaces and moves the panel on a change", () => {
    const chosen: string[] = [];
    const { container, unmount } = render(
      React.createElement(WorkspaceSwitcher, { workspaces: [A, B], currentId: "a", onChange: (id: string) => chosen.push(id) })
    );
    const select = container.querySelector("select#ws-select") as HTMLSelectElement;
    assert.deepEqual([...select.options].map((o) => o.value), ["a", "b"]);
    assert.equal(container.querySelector("label[for='ws-select']")?.textContent, "Şirket");
    fireEvent.change(select, { target: { value: "b" } });
    assert.deepEqual(chosen, ["b"]);
    // the selected workspace is announced
    assert.ok(container.querySelector("[aria-live='polite']")?.textContent?.includes("thedidivibe"));
    unmount();
  });

  it("a single workspace shows its name, no choice list", () => {
    const { container, unmount } = render(React.createElement(WorkspaceSwitcher, { workspaces: [A], currentId: "a", onChange: () => {} }));
    assert.equal(container.querySelector("select"), null);
    assert.ok(container.textContent?.includes("thedidivibe"));
    assert.ok(container.querySelector("[data-testid='workspace-role']")?.textContent?.includes("Yönetici"));
    unmount();
  });

  it("remembers the last choice in this browser only", () => {
    rememberWorkspace("b");
    assert.equal(rememberedWorkspace(), "b");
    assert.equal(pickWorkspace([A, B], rememberedWorkspace())?.id, "b");
  });

  it("opens the first reachable workspace when the remembered one is no longer reachable", () => {
    rememberWorkspace("b");
    assert.equal(pickWorkspace([A], rememberedWorkspace())?.id, "a");
    assert.equal(pickWorkspace([], rememberedWorkspace()), null); // "no access"
  });

  it("another device (nothing remembered) opens the first workspace; broken storage too", () => {
    assert.equal(pickWorkspace([A, B], rememberedWorkspace())?.id, "a");
    const original = Object.getOwnPropertyDescriptor(dom.window, "localStorage");
    Object.defineProperty(dom.window, "localStorage", { configurable: true, get: () => { throw new Error("blocked"); } });
    try {
      rememberWorkspace("b");
      assert.equal(rememberedWorkspace(), null);
    } finally {
      if (original) Object.defineProperty(dom.window, "localStorage", original);
    }
  });
});
