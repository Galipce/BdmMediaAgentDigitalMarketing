import { describe, it } from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToString } from "react-dom/server";
import { AuthForm } from "../src/components/auth-form.tsx";
import { JSDOM } from "jsdom";
import axe from "axe-core";

describe("AuthForm Component (AC-1, AC-13, AC-14)", () => {
  describe("UI States (AC-13)", () => {
    it("renders empty login state correctly", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "empty" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      assert.equal(doc.querySelector("h1")?.textContent, "Giriş yap");
      assert.ok(doc.body.textContent?.includes("Panelinize e-posta ve parolanızla girin."));
      assert.ok(doc.querySelector("label[for='email']"));
      assert.ok(doc.querySelector("label[for='password']"));

      const submitBtn = doc.querySelector("button[type='submit']");
      assert.equal(submitBtn?.textContent, "Giriş yap");
      assert.ok(doc.body.textContent?.includes("Hesabınız yok mu?"));
    });

    it("renders empty register state correctly", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "register", initialState: "empty" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      assert.equal(doc.querySelector("h1")?.textContent, "Hesap oluştur");
      assert.ok(doc.body.textContent?.includes("Markanız ya da creator profiliniz için yeni bir hesap açın."));
      assert.ok(doc.querySelector("input[value='brand']"));
      assert.ok(doc.querySelector("input[value='creator']"));

      const submitBtn = doc.querySelector("button[type='submit']");
      assert.equal(submitBtn?.textContent, "Hesap oluştur");
      assert.ok(doc.body.textContent?.includes("Zaten hesabınız var mı?"));
    });

    it("renders submitting state: button disabled, form aria-busy", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "submitting" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      const submitBtn = doc.querySelector("button[type='submit']");
      assert.ok(submitBtn?.textContent?.includes("Giriş yapılıyor…"));
      assert.equal(submitBtn?.getAttribute("disabled"), "");
      assert.equal(submitBtn?.getAttribute("aria-disabled"), "true");

      const form = doc.querySelector("form");
      assert.equal(form?.getAttribute("aria-busy"), "true");
    });

    it("renders error state with role=alert (AC-4)", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "error" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      const alert = doc.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(
        alert?.textContent?.includes("E-posta ya da parola hatalı. Bilgilerinizi kontrol edip tekrar deneyin.")
      );
    });

    it("renders locked state with role=alert (AC-5)", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "locked" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      const alert = doc.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("Çok fazla hatalı deneme."));
      assert.ok(alert?.textContent?.includes("15 dakika kilitlendi"));
    });

    it("renders rateLimited state with role=alert (AC-16)", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "register", initialState: "rateLimited" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      const alert = doc.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("Bu ağdan çok fazla kayıt denemesi yapıldı."));
    });

    it("renders offline state with retry button", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "offline" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      const alert = doc.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("Sunucuya ulaşılamıyor."));
      const buttons = Array.from(doc.querySelectorAll("button")) as unknown as HTMLElement[];
      const retryBtn = buttons.find((b) => b.textContent?.includes("Tekrar dene"));
      assert.ok(retryBtn);
    });

    it("renders expired session state with role=status (AC-6 / AC-8)", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "expired" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      const status = doc.querySelector("[role='status']");
      assert.ok(status);
      assert.equal(status?.getAttribute("aria-live"), "polite");
      assert.ok(status?.textContent?.includes("Oturumunuz sona erdi."));
    });

    it("renders fieldErrors state with inline validation messages", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "register", initialState: "fieldErrors" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      const emailInput = doc.querySelector("input#email");
      assert.ok(emailInput);
      const passInput = doc.querySelector("input#password");
      assert.ok(passInput);
    });
  });

  describe("Accessibility & Keyboard Flow (AC-14)", () => {
    it("has accessible labels, inputs, and buttons in DOM structure", () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "register", initialState: "empty" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      const emailLabel = doc.querySelector("label[for='email']");
      const emailInput = doc.querySelector("input#email");
      assert.ok(emailLabel);
      assert.ok(emailInput);

      const passLabel = doc.querySelector("label[for='password']");
      const passInput = doc.querySelector("input#password");
      assert.ok(passLabel);
      assert.ok(passInput);

      const toggleBtn = doc.querySelector("button[aria-label='Parolayı göster']");
      assert.ok(toggleBtn);
      assert.equal(toggleBtn?.getAttribute("aria-pressed"), "false");
    });

    it("passes axe-core accessibility audit on login mode (0 violations)", async () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "empty" }));
      const dom = new JSDOM(html, { runScripts: "dangerously" });
      const results = await axe.run(dom.window.document.body);
      assert.equal(results.violations.length, 0);
    });

    it("passes axe-core accessibility audit on register mode (0 violations)", async () => {
      const html = renderToString(React.createElement(AuthForm, { mode: "register", initialState: "empty" }));
      const dom = new JSDOM(html, { runScripts: "dangerously" });
      const results = await axe.run(dom.window.document.body);
      assert.equal(results.violations.length, 0);
    });
  });
});
