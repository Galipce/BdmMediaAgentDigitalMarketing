import { describe, it } from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToString } from "react-dom/server";
import { PanelHeader } from "../src/components/panel-header.tsx";
import { JSDOM } from "jsdom";
import type { Workspace } from "@bdm/shared";

// 0008/0009 header tests, converted by spec 0010 (plan R-2): the Briefler tab and the brand/creator/admin
// badge are gone; the organization name, the workspace switcher and the workspace role take their place.
const ws = (id: string, name: string, role: Workspace["role"]): Workspace => ({ id, name, kind: "creator", description: "", role });

describe("PanelHeader Component (AC-11, AC-12, AC-17)", () => {
  it("renders three tabs, email, role, and logout button", () => {
    const html = renderToString(
      React.createElement(PanelHeader, {
        activeTab: "story",
        user: { email: "sahip@ornek.com" },
        organization: "BDM Media",
        workspaces: [ws("a", "thedidivibe", "manager")],
        currentWorkspaceId: "a",
        canSettings: true,
      })
    );
    const doc = new JSDOM(html).window.document;

    // Three panel tabs: Story, Editör, Ayarlar; no Briefler (spec 0010 AC-9)
    const tabs = Array.from(doc.querySelectorAll("nav button")).map((b) => b.textContent?.trim());
    // spec 0017 C-7: every company has Medya
    assert.deepEqual(tabs, ["Medya", "İçerik", "Story", "Editör", "Ayarlar"]);

    // Active tab has aria-current="page"
    const buttons = Array.from(doc.querySelectorAll("button")) as unknown as HTMLElement[];
    assert.equal(buttons.find((b) => b.textContent?.trim() === "Story")?.getAttribute("aria-current"), "page");
    assert.equal(buttons.find((b) => b.textContent?.trim() === "Editör")?.getAttribute("aria-current"), null);

    // Organization name heads the panel (AC-2), the email and the workspace role badge
    assert.equal(doc.querySelector("[data-testid='org-name']")?.textContent, "BDM Media");
    assert.ok(doc.body.textContent?.includes("sahip@ornek.com"));
    assert.ok(doc.querySelector("[data-testid='workspace-role']")?.textContent?.includes("Yönetici"));

    // Logout button
    assert.ok(buttons.some((b) => b.textContent?.includes("Çıkış yap")));
  });

  it("shows the workspace role badge and the switcher, no admin badge (AC-11)", () => {
    // spec 0010 R-5a: no platform admin badge; the role shown is the member's role in the workspace
    const html = renderToString(
      React.createElement(PanelHeader, {
        activeTab: "story",
        user: { email: "ece@ornek.com" },
        organization: "BDM Media",
        workspaces: [ws("a", "thedidivibe", "viewer"), ws("b", "Badem Kahvaltı", "editor")],
        currentWorkspaceId: "b",
      })
    );
    const doc = new JSDOM(html).window.document;
    assert.ok(!doc.body.textContent?.includes("Admin"));
    assert.ok(doc.querySelector("[data-testid='workspace-role']")?.textContent?.includes("Editör"));
    // the switcher is a labelled choice list holding only the reachable workspaces
    const select = doc.querySelector("select#ws-select") as unknown as HTMLSelectElement;
    assert.ok(select);
    assert.ok(doc.querySelector("label[for='ws-select']"));
    assert.deepEqual(Array.from(select.querySelectorAll("option")).map((o) => o.textContent), ["thedidivibe", "Badem Kahvaltı"]);
    // no Ayarlar for an Editör
    const tabs = Array.from(doc.querySelectorAll("nav button")).map((b) => b.textContent?.trim());
    assert.deepEqual(tabs, ["Medya", "İçerik", "Story", "Editör"]);
    // review L-1: the active tab is still marked
    const storyBtn = Array.from(doc.querySelectorAll("nav button")).find((b) => b.textContent?.trim() === "Story");
    assert.equal(storyBtn?.getAttribute("aria-current"), "page");
  });

  it("marks the Editör tab as current when it is active (review L-1)", () => {
    const html = renderToString(
      React.createElement(PanelHeader, {
        activeTab: "editor",
        user: { email: "ece@ornek.com" },
        organization: "BDM Media",
        workspaces: [ws("a", "thedidivibe", "editor")],
        currentWorkspaceId: "a",
      })
    );
    const doc = new JSDOM(html).window.document;
    const buttons = Array.from(doc.querySelectorAll("nav button"));
    assert.equal(buttons.find((b) => b.textContent?.trim() === "Editör")?.getAttribute("aria-current"), "page");
    assert.equal(buttons.find((b) => b.textContent?.trim() === "Story")?.getAttribute("aria-current"), null);
  });

  it("a creator workspace leads with Markalar (plan 0012 T-1, spec 0012 AC-1)", () => {
    const html = renderToString(
      React.createElement(PanelHeader, {
        activeTab: "markalar",
        user: { email: "sahip@ornek.com" },
        organization: "BDM Media",
        workspaces: [ws("a", "thedidivibe", "manager")],
        currentWorkspaceId: "a",
        canSettings: true,
        showBrands: true,
      })
    );
    const doc = new JSDOM(html).window.document;
    const tabs = Array.from(doc.querySelectorAll("nav button")).map((b) => b.textContent?.trim());
    // spec 0018: Creator x Marka follows Markalar in a creator workspace; spec 0017: Medya in every company
    assert.deepEqual(tabs, ["Markalar", "Creator x Marka", "Medya", "İçerik", "Story", "Editör", "Ayarlar"]);
    assert.ok(!tabs.includes("Briefler"));
    const markalar = Array.from(doc.querySelectorAll("nav button")).find((b) => b.textContent?.trim() === "Markalar");
    assert.equal(markalar?.getAttribute("aria-current"), "page");
  });

  it("a member with no workspace sees no tabs and no brand/creator badge", () => {
    // spec 0010 R-9: brand/creator no longer mean anything; a member with no workspace sees no tab
    const html = renderToString(
      React.createElement(PanelHeader, {
        activeTab: "editor",
        user: { email: "creator@ornek.com" },
        organization: "BDM Media",
        showTabs: false,
      })
    );
    const doc = new JSDOM(html).window.document;
    assert.ok(doc.body.textContent?.includes("creator@ornek.com"));
    assert.ok(!doc.body.textContent?.includes("Creator"));
    assert.equal(doc.querySelectorAll("nav button").length, 0);
    assert.equal(doc.querySelector("[data-testid='workspace-switcher']"), null);
  });
});
