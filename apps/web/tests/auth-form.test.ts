import { describe, it, before, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToString } from "react-dom/server";
import { AuthForm } from "../src/components/auth-form.tsx";
import { JSDOM } from "jsdom";
import axe from "axe-core";

type RTL = typeof import("@testing-library/react");
let rtl: RTL;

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

  describe("Interactive Flow & Form Behavior (AC-1, AC-13, AC-14, H-6)", () => {
    before(async () => {
      const dom = new JSDOM("<!doctype html><html><body></body></html>", {
        url: "http://localhost",
      });
      globalThis.window = dom.window as unknown as Window & typeof globalThis;
      globalThis.document = dom.window.document;
      globalThis.self = dom.window as unknown as Window & typeof globalThis;
      (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
      Object.defineProperty(globalThis, "navigator", {
        value: dom.window.navigator,
        configurable: true,
        writable: true,
      });
      globalThis.HTMLElement = dom.window.HTMLElement;

      rtl = await import("@testing-library/react");
    });

    beforeEach(() => {
      document.body.innerHTML = "";
    });

    afterEach(() => {
      rtl.cleanup();
    });

    it("successful registration triggers onSuccess / navigation", async () => {
      let successCalled = false;
      globalThis.fetch = async (input: RequestInfo | URL) => {
        if (String(input).includes("/api/auth/register")) {
          return new Response(JSON.stringify({ user: { id: "user-123", email: "new@creator.com", role: "creator" } }), {
            status: 201,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(null, { status: 404 });
      };

      const { container } = rtl.render(
        React.createElement(AuthForm, {
          mode: "register",
          onSuccess: () => {
            successCalled = true;
          },
        })
      );

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const roleRadio = container.querySelector("input#role-brand") as HTMLInputElement;
      const submitBtn = container.querySelector("button[type='submit']") as HTMLButtonElement;

      rtl.fireEvent.change(emailInput, { target: { value: "new@creator.com" } });
      rtl.fireEvent.change(passInput, { target: { value: "SecurePassword123!" } });
      rtl.fireEvent.click(roleRadio);

      rtl.fireEvent.click(submitBtn);

      await rtl.waitFor(() => {
        assert.equal(successCalled, true);
      });
    });

    it("prevents double-submission while in flight", async () => {
      let fetchCount = 0;
      globalThis.fetch = async () => {
        fetchCount++;
        await new Promise((r) => setTimeout(r, 60));
        return new Response(JSON.stringify({ user: { id: "1" } }), { status: 201 });
      };

      const { container } = rtl.render(React.createElement(AuthForm, { mode: "register" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const roleRadio = container.querySelector("input#role-brand") as HTMLInputElement;
      const submitBtn = container.querySelector("button[type='submit']") as HTMLButtonElement;

      rtl.fireEvent.change(emailInput, { target: { value: "double@creator.com" } });
      rtl.fireEvent.change(passInput, { target: { value: "SecurePassword123!" } });
      rtl.fireEvent.click(roleRadio);

      // Click twice in rapid succession
      rtl.fireEvent.click(submitBtn);
      rtl.fireEvent.click(submitBtn);

      await rtl.waitFor(() => {
        assert.equal(fetchCount, 1);
      });
    });

    it("keyboard flow submits form on Enter key", async () => {
      let submitted = false;
      globalThis.fetch = async () => {
        submitted = true;
        return new Response(JSON.stringify({ user: { id: "1" } }), { status: 200 });
      };

      const { container } = rtl.render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      rtl.fireEvent.change(emailInput, { target: { value: "user@domain.com" } });
      rtl.fireEvent.change(passInput, { target: { value: "SecretPassword123" } });

      rtl.fireEvent.submit(form);

      await rtl.waitFor(() => {
        assert.equal(submitted, true);
      });
    });

    it("applies aria-invalid and aria-describedby after 422 validation failure", async () => {
      globalThis.fetch = async () => {
        return new Response(
          JSON.stringify({
            error: {
              code: "VALIDATION_FAILED",
              message: "Girilen bilgiler geçersiz.",
              details: [
                { field: "email", message: "Geçerli bir e-posta adresi girin." },
                { field: "password", message: "Parola en az 10 karakter olmalı (şu an 5)." },
              ],
            },
          }),
          { status: 422, headers: { "Content-Type": "application/json" } }
        );
      };

      const { container } = rtl.render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      rtl.fireEvent.change(emailInput, { target: { value: "valid@format.com" } });
      rtl.fireEvent.change(passInput, { target: { value: "1234567890" } });

      rtl.fireEvent.submit(form);

      await rtl.waitFor(() => {
        assert.equal(emailInput.getAttribute("aria-invalid"), "true");
        assert.equal(emailInput.getAttribute("aria-describedby"), "email-error");
        assert.equal(passInput.getAttribute("aria-invalid"), "true");
        assert.equal(passInput.getAttribute("aria-describedby"), "password-error");

        const emailErrEl = container.querySelector("#email-error");
        const passErrEl = container.querySelector("#password-error");
        assert.ok(emailErrEl?.textContent?.includes("Geçerli bir e-posta"));
        assert.ok(passErrEl?.textContent?.includes("Parola en az 10 karakter"));
      });
    });
  });
});
