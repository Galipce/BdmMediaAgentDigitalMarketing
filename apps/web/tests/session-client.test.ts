import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { fetchWithSession, refreshSession, logout } from "../src/lib/session-client.ts";

describe("Session Client Lifecycle & Deduplication (AC-6, AC-7, AC-8, AC-9, R-4)", () => {
  beforeEach(() => {
    // Setup global window and storage mocks for Node environment
    (globalThis as unknown as { window: unknown }).window = {
      location: { href: "" },
    };
  });

  it("transparently refreshes on 401 and retries request once", async () => {
    let callCount = 0;
    globalThis.fetch = async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/auth/refresh")) {
        return new Response(JSON.stringify({ status: "ok" }), { status: 200 });
      }
      if (url.includes("/api/protected")) {
        callCount++;
        if (callCount === 1) {
          // First attempt returns 401
          return new Response(JSON.stringify({ error: { code: "UNAUTHENTICATED" } }), {
            status: 401,
          });
        }
        // Second attempt after refresh succeeds
        return new Response(JSON.stringify({ data: "success" }), { status: 200 });
      }
      return new Response(null, { status: 404 });
    };

    const res = await fetchWithSession("/api/protected");
    assert.equal(res.status, 200);
    const data = await res.json();
    assert.equal(data.data, "success");
    assert.equal(callCount, 2);
  });

  it("redirects to /giris?oturum=bitti when refresh fails", async () => {
    const win = { location: { href: "" } };
    (globalThis as unknown as { window: unknown }).window = win;

    globalThis.fetch = async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/auth/refresh")) {
        return new Response(JSON.stringify({ error: { code: "SESSION_EXPIRED" } }), {
          status: 401,
        });
      }
      return new Response(JSON.stringify({ error: { code: "UNAUTHENTICATED" } }), {
        status: 401,
      });
    };

    await fetchWithSession("/api/protected");
    assert.equal(win.location.href, "/giris?oturum=bitti");
  });

  it("deduplicates refresh across tabs via navigator.locks (R-4)", async () => {
    let refreshCalls = 0;
    let meCalls = 0;
    globalThis.fetch = async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/auth/refresh")) {
        refreshCalls++;
        await new Promise((r) => setTimeout(r, 20));
        return new Response(JSON.stringify({ status: "ok" }), { status: 200 });
      }
      if (url.includes("/api/auth/me")) {
        meCalls++;
        // If refresh already happened once by another tab, /api/auth/me succeeds
        if (refreshCalls > 0) {
          return new Response(JSON.stringify({ user: { id: "u1" } }), { status: 200 });
        }
        return new Response(null, { status: 401 });
      }
      return new Response(null, { status: 200 });
    };

    let lockHolder: Promise<unknown> = Promise.resolve();
    let lockRequestCount = 0;
    const locksMock = {
      request: async (_name: string, callback: () => Promise<unknown>) => {
        lockRequestCount++;
        const next = lockHolder.then(() => callback());
        lockHolder = next;
        return next;
      },
    };
    Object.defineProperty(globalThis.navigator, "locks", {
      value: locksMock,
      configurable: true,
      writable: true,
    });

    const [r1, r2] = await Promise.all([refreshSession(), refreshSession()]);
    assert.equal(r1, true);
    assert.equal(r2, true);
    assert.equal(lockRequestCount, 2);
    // H-6 / L-7: Exactly ONE /refresh call made across both tabs!
    assert.equal(refreshCalls, 1);
    assert.equal(meCalls, 2);
  });

  it("never stores session tokens in localStorage or sessionStorage (AC-9)", async () => {
    const storage: Record<string, string> = {};
    const mockStorage = {
      getItem: (k: string) => storage[k] ?? null,
      setItem: (k: string, v: string) => {
        storage[k] = v;
      },
      removeItem: (k: string) => {
        delete storage[k];
      },
      clear: () => {
        for (const k in storage) delete storage[k];
      },
    };
    (globalThis as unknown as { localStorage: unknown }).localStorage = mockStorage;
    (globalThis as unknown as { sessionStorage: unknown }).sessionStorage = mockStorage;

    globalThis.fetch = async () => {
      return new Response(JSON.stringify({ user: { id: "1", email: "test@example.com" } }), {
        status: 200,
      });
    };

    await fetchWithSession("/api/auth/me");
    assert.equal(mockStorage.getItem("access_token"), null);
    assert.equal(mockStorage.getItem("refresh_token"), null);
  });

  it("logout calls /api/auth/logout and redirects to /giris (AC-8)", async () => {
    const win = { location: { href: "" } };
    (globalThis as unknown as { window: unknown }).window = win;

    let logoutCalled = false;
    globalThis.fetch = async (input: RequestInfo | URL) => {
      if (String(input).includes("/api/auth/logout")) {
        logoutCalled = true;
        return new Response(null, { status: 200 });
      }
      return new Response(null, { status: 404 });
    };

    await logout();
    assert.equal(logoutCalled, true);
    assert.equal(win.location.href, "/giris");
  });
});
