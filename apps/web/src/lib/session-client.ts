/**
 * Session Client (Spec 0008 / AC-6, AC-7, AC-8, AC-9, R-4)
 * - Automatically retries once after refreshing expired access tokens on 401.
 * - Deduplicates refresh requests across browser tabs using navigator.locks.
 * - Redirects to /giris?oturum=bitti when session expires (7 days) or is revoked.
 * - Never stores tokens in localStorage or sessionStorage.
 */

let inFlightRefresh: Promise<boolean> | null = null;

export async function refreshSession(): Promise<boolean> {
  const doRefresh = async (): Promise<boolean> => {
    try {
      const res = await fetch("/api/auth/refresh", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
      });
      return res.ok;
    } catch {
      return false;
    }
  };

  // If navigator.locks is supported, acquire cross-tab lock to prevent refresh race (AC-7 / R-4)
  if (typeof navigator !== "undefined" && "locks" in navigator && navigator.locks) {
    return navigator.locks.request("bdm_session_refresh", async () => {
      // L-7: First check if another tab already refreshed while we waited for the lock
      try {
        const checkRes = await fetch("/api/auth/me", {
          method: "GET",
          credentials: "same-origin",
        });
        if (checkRes.ok) {
          return true;
        }
      } catch {
        // Fallback to refresh if check fails
      }
      return doRefresh();
    });
  }

  // Fallback in-memory deduplication for current window/tab or non-supporting environments
  if (!inFlightRefresh) {
    inFlightRefresh = doRefresh().finally(() => {
      inFlightRefresh = null;
    });
  }
  return inFlightRefresh;
}

export async function fetchWithSession(
  input: RequestInfo | URL,
  init?: RequestInit
): Promise<Response> {
  const reqInit: RequestInit = {
    ...init,
    credentials: init?.credentials ?? "same-origin",
  };

  let response = await fetch(input, reqInit);

  // If unauthorized (401), attempt a single session refresh and retry once
  if (response.status === 401) {
    const refreshed = await refreshSession();
    if (refreshed) {
      // Retry once with new cookies
      response = await fetch(input, reqInit);
    }
    if (!refreshed || response.status === 401) {
      // Refresh failed or retry was still 401: session expired or revoked (AC-6 / AC-7)
      Object.defineProperty(response, "sessionExpired", {
        value: true,
        enumerable: true,
        writable: true,
        configurable: true,
      });
      if (typeof window !== "undefined") {
        window.location.href = "/giris?oturum=bitti";
      }
    }
  }

  return response;
}

export async function logout(): Promise<void> {
  try {
    await fetch("/api/auth/logout", {
      method: "POST",
      credentials: "same-origin",
    });
  } finally {
    if (typeof window !== "undefined") {
      window.location.href = "/giris";
    }
  }
}
