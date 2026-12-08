import { describe, it, before, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import axe from "axe-core";

// JSDOM setup executed synchronously before dynamic imports
const dom = new JSDOM("<!doctype html><html><body><div id='root'></div></body></html>", {
  url: "http://localhost",
});
globalThis.window = dom.window as unknown as Window & typeof globalThis;
globalThis.self = dom.window as unknown as Window & typeof globalThis;
globalThis.document = dom.window.document;
Object.defineProperty(globalThis, "navigator", {
  value: dom.window.navigator,
  configurable: true,
  writable: true,
});
globalThis.HTMLElement = dom.window.HTMLElement;
(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// Dynamic imports so react-dom evaluates after globalThis.window is initialized
const React = await import("react");
const { act, createElement } = React;
const { createRoot } = await import("react-dom/client");
const { renderToString } = await import("react-dom/server");
const { render, fireEvent } = await import("@testing-library/react");
const { default: userEvent } = await import("@testing-library/user-event");
const { AuthForm } = await import("../src/components/auth-form.tsx");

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
      // spec 0010 AC-1: no way to registration; the organization owner opens accounts
      assert.ok(!doc.body.textContent?.includes("Hesabınız yok mu?"));
      assert.equal(doc.querySelector("a[href='/kayit']"), null);
      assert.ok(doc.body.textContent?.includes("Hesabınızı organizasyon sahibi açar"));
    });

    it("renders only the sign-in form: no register mode, no account type", () => {
      // spec 0010 AC-1: there is no register mode; the only form signs in, with no account type
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "empty" }));
      const dom = new JSDOM(html);
      const doc = dom.window.document;

      assert.notEqual(doc.querySelector("h1")?.textContent, "Hesap oluştur");
      assert.ok(!doc.body.textContent?.includes("Markanız ya da creator profiliniz için yeni bir hesap açın."));
      assert.equal(doc.querySelector("input[value='brand']"), null);
      assert.equal(doc.querySelector("input[value='creator']"), null);

      const submitBtn = doc.querySelector("button[type='submit']");
      assert.equal(submitBtn?.textContent, "Giriş yap");
      assert.ok(!doc.body.textContent?.includes("Zaten hesabınız var mı?"));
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

    it("renders rateLimited state with role=alert (AC-16)", async () => {
      // spec 0010 AC-1: no registration, so no registration limit; a 429 on sign-in is the 0008 lockout
      globalThis.fetch = async () =>
        new Response(JSON.stringify({ error: { code: "ACCOUNT_LOCKED", message: "kilit" } }), {
          status: 429,
          headers: { "Content-Type": "application/json", "Retry-After": "600" },
        });
      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));
      fireEvent.change(container.querySelector("input#email") as HTMLInputElement, { target: { value: "user@domain.com" } });
      fireEvent.change(container.querySelector("input#password") as HTMLInputElement, { target: { value: "Password123!" } });
      fireEvent.submit(container.querySelector("form") as HTMLFormElement);
      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      const alert = container.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("15 dakika kilitlendi"));
      assert.ok(!container.textContent?.includes("Bu ağdan çok fazla kayıt denemesi yapıldı."));
      unmount();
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
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "fieldErrors" }));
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
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "empty" }));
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

    it("passes axe-core on the sign-in field-error state, former register case (0 violations)", async () => {
      // spec 0010: no register mode; the sign-in form with its field-error state instead
      const html = renderToString(React.createElement(AuthForm, { mode: "login", initialState: "fieldErrors" }));
      const dom = new JSDOM(html, { runScripts: "dangerously" });
      const results = await axe.run(dom.window.document.body);
      assert.equal(results.violations.length, 0);
    });
  });

  describe("Interactive Flow & Form Behavior (AC-1, AC-13, AC-14, H-6, M-3, M-4)", () => {
    it("successful sign-in triggers onSuccess / navigation and never calls register", async () => {
      // spec 0010 AC-1: accounts are opened by the owner; the form signs in and never calls register
      let successCalled = false;
      const urls: string[] = [];
      globalThis.fetch = async (input: RequestInfo | URL) => {
        urls.push(String(input));
        if (String(input).includes("/api/auth/login")) {
          return new Response(JSON.stringify({ user: { id: "user-123", email: "new@creator.com", role: "creator" } }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(null, { status: 404 });
      };

      const { container, unmount } = render(
        React.createElement(AuthForm, {
          mode: "login",
          onSuccess: () => {
            successCalled = true;
          },
        })
      );

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      fireEvent.change(emailInput, { target: { value: "new@creator.com" } });
      fireEvent.change(passInput, { target: { value: "SecurePassword123!" } });
      fireEvent.submit(form);

      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      assert.equal(successCalled, true);
      assert.deepEqual(urls, ["/api/auth/login"]);
      unmount();
    });

    it("prevents double-submission while in flight", async () => {
      let fetchCount = 0;
      globalThis.fetch = async () => {
        fetchCount++;
        await new Promise((r) => setTimeout(r, 60));
        return new Response(JSON.stringify({ user: { id: "1" } }), { status: 201 });
      };

      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      fireEvent.change(emailInput, { target: { value: "double@creator.com" } });
      fireEvent.change(passInput, { target: { value: "SecurePassword123!" } });

      // Submit twice in rapid succession
      fireEvent.submit(form);
      fireEvent.submit(form);

      await act(async () => {
        await new Promise((r) => setTimeout(r, 100));
      });

      assert.equal(fetchCount, 1);
      unmount();
    });

    it("tab key navigation moves focus in exact sequence (M-4)", async () => {
      const user = userEvent.setup({ document: dom.window.document });
      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const togglePassBtn = container.querySelector("button[aria-label='Parolayı göster']") as HTMLButtonElement;
      const submitBtn = container.querySelector("button[type='submit']") as HTMLButtonElement;

      // tab 1: e-posta
      await user.tab();
      assert.equal(dom.window.document.activeElement, emailInput);

      // tab 2: parola
      await user.tab();
      assert.equal(dom.window.document.activeElement, passInput);

      // tab 3: göster/gizle
      await user.tab();
      assert.equal(dom.window.document.activeElement, togglePassBtn);

      // tab 4: gönder (spec 0010: no account-type radio)
      await user.tab();
      assert.equal(dom.window.document.activeElement, submitBtn);

      unmount();
    });

    it("pressing Enter in password field triggers form submission and fetch (M-4)", async () => {
      let fetchCalled = false;
      globalThis.fetch = async () => {
        fetchCalled = true;
        return new Response(JSON.stringify({ user: { id: "1" } }), { status: 200 });
      };

      const user = userEvent.setup({ document: dom.window.document });
      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;

      fireEvent.change(emailInput, { target: { value: "user@domain.com" } });
      fireEvent.change(passInput, { target: { value: "ValidPassword123" } });

      // Focus password input and type Enter
      passInput.focus();
      await user.keyboard("{Enter}");

      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      assert.equal(fetchCalled, true);
      unmount();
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

      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      fireEvent.change(emailInput, { target: { value: "valid@format.com" } });
      fireEvent.change(passInput, { target: { value: "12345" } });
      fireEvent.submit(form);

      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      // Post-422 DOM checks
      assert.equal(emailInput.getAttribute("aria-invalid"), "true");
      assert.equal(emailInput.getAttribute("aria-describedby"), "email-error");
      assert.equal(passInput.getAttribute("aria-invalid"), "true");
      assert.equal(passInput.getAttribute("aria-describedby"), "password-error");

      const emailErrEl = container.querySelector("#email-error");
      const passErrEl = container.querySelector("#password-error");
      assert.ok(emailErrEl?.textContent?.includes("Geçerli bir e-posta"));
      assert.ok(passErrEl?.textContent?.includes("Parola en az 10 karakter"));

      // Focus moved to first invalid field (M-3, M-5)
      assert.equal(dom.window.document.activeElement, emailInput);

      // Accessible live region announces field validation errors (M-3, M-5)
      const liveRegion = container.querySelector("div[role='status'][aria-live='polite']");
      assert.ok(liveRegion, "Live region must be present");
      assert.ok(liveRegion?.textContent?.includes("Geçerli bir e-posta adresi girin."));
      assert.ok(liveRegion?.textContent?.includes("Parola en az 10 karakter"));

      unmount();
    });

    it("transitions to offline state on 5xx server error for login (M-3)", async () => {
      globalThis.fetch = async () => {
        return new Response("Internal Server Error", { status: 500 });
      };

      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      fireEvent.change(emailInput, { target: { value: "user@domain.com" } });
      fireEvent.change(passInput, { target: { value: "Password123!" } });
      fireEvent.submit(form);

      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      const alert = container.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("Sunucuya ulaşılamıyor."));
      unmount();
    });

    it("transitions to offline state on 5xx server error for login, former register case (M-3)", async () => {
      globalThis.fetch = async () => {
        return new Response("Bad Gateway", { status: 502 });
      };

      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      fireEvent.change(emailInput, { target: { value: "user@domain.com" } });
      fireEvent.change(passInput, { target: { value: "Password123!" } });
      fireEvent.submit(form);

      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      const alert = container.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("Sunucuya ulaşılamıyor."));
      unmount();
    });

    it("transitions to offline state on non-JSON response body for login (M-3)", async () => {
      globalThis.fetch = async () => {
        return new Response("<html>Bad Gateway</html>", {
          status: 502,
          headers: { "Content-Type": "text/html" },
        });
      };

      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      fireEvent.change(emailInput, { target: { value: "user@domain.com" } });
      fireEvent.change(passInput, { target: { value: "Password123!" } });
      fireEvent.submit(form);

      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      const alert = container.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("Sunucuya ulaşılamıyor."));
      unmount();
    });

    it("transitions to offline state on non-JSON response body for login, former register case (M-3)", async () => {
      globalThis.fetch = async () => {
        return new Response("<html>Error</html>", {
          status: 404,
          headers: { "Content-Type": "text/html" },
        });
      };

      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      fireEvent.change(emailInput, { target: { value: "user@domain.com" } });
      fireEvent.change(passInput, { target: { value: "Password123!" } });
      fireEvent.submit(form);

      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      const alert = container.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("Sunucuya ulaşılamıyor."));
      unmount();
    });

    it("transitions to offline state on 503 with JSON body for login (L-1)", async () => {
      globalThis.fetch = async () => {
        return new Response(
          JSON.stringify({ error: { code: "INTERNAL_ERROR", message: "service unavailable" } }),
          { status: 503, headers: { "Content-Type": "application/json" } }
        );
      };

      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      fireEvent.change(emailInput, { target: { value: "user@domain.com" } });
      fireEvent.change(passInput, { target: { value: "Password123!" } });
      fireEvent.submit(form);

      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      const alert = container.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("Sunucuya ulaşılamıyor."));
      unmount();
    });

    it("transitions to offline state on 503 with JSON body for login, former register case (L-1)", async () => {
      globalThis.fetch = async () => {
        return new Response(
          JSON.stringify({ error: { code: "INTERNAL_ERROR", message: "service unavailable" } }),
          { status: 503, headers: { "Content-Type": "application/json" } }
        );
      };

      const { container, unmount } = render(React.createElement(AuthForm, { mode: "login" }));

      const emailInput = container.querySelector("input#email") as HTMLInputElement;
      const passInput = container.querySelector("input#password") as HTMLInputElement;
      const form = container.querySelector("form") as HTMLFormElement;

      fireEvent.change(emailInput, { target: { value: "user@domain.com" } });
      fireEvent.change(passInput, { target: { value: "Password123!" } });
      fireEvent.submit(form);

      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });

      const alert = container.querySelector("[role='alert']");
      assert.ok(alert);
      assert.ok(alert?.textContent?.includes("Sunucuya ulaşılamıyor."));
      unmount();
    });
  });
});
