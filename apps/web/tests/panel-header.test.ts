import { describe, it } from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToString } from "react-dom/server";
import { PanelHeader } from "../src/components/panel-header.tsx";
import { JSDOM } from "jsdom";

describe("PanelHeader Component (AC-11, AC-12, AC-17)", () => {
  it("renders three tabs, email, role, and logout button", () => {
    const html = renderToString(
      React.createElement(PanelHeader, {
        activeTab: "briefler",
        user: { email: "marka@ornek.com", role: "brand" },
      })
    );
    const dom = new JSDOM(html);
    const doc = dom.window.document;

    // Three panel tabs (AC-12, AC-17)
    const buttons = Array.from(doc.querySelectorAll("button")) as unknown as HTMLElement[];
    const buttonTexts = buttons.map((b) => b.textContent?.trim());
    assert.ok(buttonTexts.some((t) => t?.includes("Briefler")));
    assert.ok(buttonTexts.some((t) => t?.includes("Story")));
    assert.ok(buttonTexts.some((t) => t?.includes("Editör")));

    // Active tab has aria-current="page"
    const brieflerBtn = buttons.find((b) => b.textContent?.trim() === "Briefler");
    assert.equal(brieflerBtn?.getAttribute("aria-current"), "page");

    const storyBtn = buttons.find((b) => b.textContent?.trim() === "Story");
    assert.equal(storyBtn?.getAttribute("aria-current"), null);

    // User email and role badge
    assert.ok(doc.body.textContent?.includes("marka@ornek.com"));
    assert.ok(doc.body.textContent?.includes("Marka"));

    // Logout button
    assert.ok(buttonTexts.some((t) => t?.includes("Çıkış yap")));
  });

  it("displays correct badge for admin role (AC-11)", () => {
    const html = renderToString(
      React.createElement(PanelHeader, {
        activeTab: "story",
        user: { email: "admin@ornek.com", role: "admin" },
      })
    );
    const dom = new JSDOM(html);
    const doc = dom.window.document;

    assert.ok(doc.body.textContent?.includes("admin@ornek.com"));
    assert.ok(doc.body.textContent?.includes("Admin"));

    const buttons = Array.from(doc.querySelectorAll("button")) as unknown as HTMLElement[];
    const storyBtn = buttons.find((b) => b.textContent?.trim() === "Story");
    assert.equal(storyBtn?.getAttribute("aria-current"), "page");
  });

  it("displays correct badge for creator role", () => {
    const html = renderToString(
      React.createElement(PanelHeader, {
        activeTab: "editor",
        user: { email: "creator@ornek.com", role: "creator" },
      })
    );
    const dom = new JSDOM(html);
    const doc = dom.window.document;

    assert.ok(doc.body.textContent?.includes("creator@ornek.com"));
    assert.ok(doc.body.textContent?.includes("Creator"));

    const buttons = Array.from(doc.querySelectorAll("button")) as unknown as HTMLElement[];
    const editorBtn = buttons.find((b) => b.textContent?.trim() === "Editör");
    assert.equal(editorBtn?.getAttribute("aria-current"), "page");
  });
});
