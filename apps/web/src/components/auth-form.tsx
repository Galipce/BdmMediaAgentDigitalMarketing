"use client";

import React, { useState, useEffect, useRef } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { RegisterInputSchema, LoginInputSchema } from "@bdm/shared";

export type AuthMode = "login" | "register";
export type AuthState =
  | "empty"
  | "focused"
  | "submitting"
  | "error"
  | "locked"
  | "offline"
  | "expired"
  | "fieldErrors"
  | "rateLimited";

interface AuthFormProps {
  mode: AuthMode;
  initialState?: AuthState;
  onSuccess?: () => void;
}

export function AuthForm({ mode, initialState = "empty", onSuccess }: AuthFormProps) {
  let router: { push: (url: string) => void; refresh: () => void } | null = null;
  try {
    router = useRouter();
  } catch {
    // Outside Next.js App Router context (e.g. testing)
  }
  const isRegister = mode === "register";

  const [state, setState] = useState<AuthState>(initialState);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"brand" | "creator" | "">("");
  const [showPassword, setShowPassword] = useState(false);
  const [emailFocused, setEmailFocused] = useState(false);
  const [retryMinutes, setRetryMinutes] = useState<number | null>(null);

  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [roleError, setRoleError] = useState<string | null>(null);

  const emailInputRef = useRef<HTMLInputElement>(null);
  const passwordInputRef = useRef<HTMLInputElement>(null);
  const roleBrandInputRef = useRef<HTMLInputElement>(null);

  // Parse URL query parameter for ?oturum=bitti
  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      if (params.get("oturum") === "bitti" && mode === "login") {
        setState("expired");
      }
    }
  }, [mode]);

  const hasFieldErrors = state === "fieldErrors";
  const isSubmitting = state === "submitting";

  const validateClientSide = (): boolean => {
    let hasErr = false;
    let firstInvalid: "email" | "password" | "role" | null = null;
    setEmailError(null);
    setPasswordError(null);
    setRoleError(null);

    if (isRegister) {
      const parsed = RegisterInputSchema.safeParse({
        email,
        password,
        role: role || undefined,
      });
      if (!parsed.success) {
        hasErr = true;
        for (const issue of parsed.error.issues) {
          const field = issue.path[0];
          if (field === "email") {
            setEmailError(issue.message);
            if (!firstInvalid) firstInvalid = "email";
          } else if (field === "password") {
            setPasswordError(
              password.length < 10
                ? `Parola en az 10 karakter olmalı (şu an ${password.length}).`
                : issue.message
            );
            if (!firstInvalid) firstInvalid = "password";
          } else if (field === "role") {
            setRoleError(issue.message);
            if (!firstInvalid) firstInvalid = "role";
          }
        }
      }
    } else {
      const parsed = LoginInputSchema.safeParse({
        email,
        password,
      });
      if (!parsed.success) {
        hasErr = true;
        for (const issue of parsed.error.issues) {
          const field = issue.path[0];
          if (field === "email") {
            setEmailError(issue.message);
            if (!firstInvalid) firstInvalid = "email";
          } else if (field === "password") {
            setPasswordError(issue.message);
            if (!firstInvalid) firstInvalid = "password";
          }
        }
      }
    }

    if (hasErr) {
      setState("fieldErrors");
      if (firstInvalid === "email") emailInputRef.current?.focus();
      else if (firstInvalid === "password") passwordInputRef.current?.focus();
      else if (firstInvalid === "role") roleBrandInputRef.current?.focus();
      return false;
    }
    return true;
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (isSubmitting) return;

    if (!validateClientSide()) {
      return;
    }

    setState("submitting");

    const endpoint = isRegister ? "/api/auth/register" : "/api/auth/login";
    const body: Record<string, string> = {
      email: email.trim().toLowerCase(),
      password,
    };
    if (isRegister && role) {
      body.role = role;
    }

    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        credentials: "same-origin",
      });

      if (res.ok) {
        if (onSuccess) {
          onSuccess();
        } else if (router) {
          router.push("/");
          router.refresh();
        } else if (typeof window !== "undefined") {
          window.location.href = "/";
        }
        return;
      }

      if (res.status >= 500) {
        setState("offline");
        return;
      }

      let data: any = null;
      try {
        data = await res.json();
      } catch {
        setState("offline");
        return;
      }

      const retryAfterHeader = res.headers.get("Retry-After");
      const code = data?.error?.code;

      if (res.status === 429) {
        let waitSec = 900;
        if (retryAfterHeader) {
          waitSec = parseInt(retryAfterHeader, 10) || 900;
        } else if (data?.error?.details?.[0]?.retryAfterSeconds) {
          waitSec = data.error.details[0].retryAfterSeconds;
        }
        const waitMin = Math.max(1, Math.ceil(waitSec / 60));
        setRetryMinutes(waitMin);

        if (code === "REGISTER_RATE_LIMITED" || isRegister) {
          setState("rateLimited");
        } else {
          setState("locked");
        }
        return;
      }

      if (res.status === 401) {
        setState("error");
        return;
      }

      if (res.status === 422) {
        setState("fieldErrors");
        let firstField: string | null = null;
        if (Array.isArray(data?.error?.details)) {
          for (const d of data.error.details) {
            if (!firstField) firstField = d.field;
            if (d.field === "email") setEmailError(d.message || "Geçerli bir e-posta adresi girin.");
            if (d.field === "password") setPasswordError(d.message || `Parola en az 10 karakter olmalı (şu an ${password.length}).`);
            if (d.field === "role") setRoleError(d.message || "Hesap türünü seçin.");
          }
        }
        if (firstField === "email") emailInputRef.current?.focus();
        else if (firstField === "password") passwordInputRef.current?.focus();
        else if (firstField === "role") roleBrandInputRef.current?.focus();
        return;
      }

      if (res.status === 409) {
        setState("fieldErrors");
        setEmailError("Bu e-posta adresi zaten kullanımda.");
        return;
      }

      // Default error fallback
      setState("error");
    } catch {
      // Network failure / server unreachable (offline)
      setState("offline");
    }
  };

  const heading = isRegister ? "Hesap oluştur" : "Giriş yap";
  const subheading = isRegister
    ? "Markanız ya da creator profiliniz için yeni bir hesap açın."
    : "Panelinize e-posta ve parolanızla girin.";
  const submitLabel = isRegister ? "Hesap oluştur" : "Giriş yap";
  const submittingLabel = isRegister ? "Hesap oluşturuluyor…" : "Giriş yapılıyor…";
  const switchPrompt = isRegister ? "Zaten hesabınız var mı?" : "Hesabınız yok mu?";
  const switchLink = isRegister ? "Giriş yap" : "Hesap oluştur";
  const switchHref = isRegister ? "/giris" : "/kayit";

  return (
    <div
      style={{
        width: "100%",
        minHeight: "800px",
        boxSizing: "border-box",
        display: "flex",
        flexWrap: "wrap",
        background: "#0B0F19",
        color: "#F3F4F6",
        fontFamily: "Inter, -apple-system, 'Segoe UI', Roboto, sans-serif",
      }}
    >
      {/* Brand Side Panel */}
      <section
        aria-label="BDM Media"
        style={{
          flex: "1 1 420px",
          minWidth: 0,
          boxSizing: "border-box",
          padding: "56px 56px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          gap: "40px",
          background: "#0F1629",
          borderRight: "1px solid #1F2937",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
          <div
            aria-hidden="true"
            style={{
              width: "40px",
              height: "40px",
              borderRadius: "10px",
              background: "#4F46E5",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontWeight: 700,
              fontSize: "16px",
              color: "#FFFFFF",
            }}
          >
            B
          </div>
          <span style={{ fontSize: "20px", fontWeight: 700, letterSpacing: "-0.01em" }}>
            BDM Media
          </span>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "16px", maxWidth: "460px" }}>
          <h2
            style={{
              margin: 0,
              fontSize: "32px",
              lineHeight: 1.2,
              fontWeight: 700,
              letterSpacing: "-0.02em",
            }}
          >
            Marka ve creator&apos;lar için tek panel.
          </h2>
          <p style={{ margin: 0, fontSize: "16px", lineHeight: 1.6, color: "#9CA3AF" }}>
            Marka-Creator iş birlikleri, viral dikey hikaye kancaları ve ses kontrollü AI video editörü.
          </p>
        </div>

        <p style={{ margin: 0, fontSize: "13px", color: "#9CA3AF" }}>© BDM Media</p>
      </section>

      {/* Main Form Section */}
      <main
        style={{
          flex: "1 1 440px",
          minWidth: 0,
          boxSizing: "border-box",
          padding: "48px 24px",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            width: "100%",
            maxWidth: "420px",
            boxSizing: "border-box",
            padding: "36px 32px",
            background: "#111827",
            border: "1px solid #1F2937",
            borderRadius: "16px",
            display: "flex",
            flexDirection: "column",
            gap: "24px",
          }}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
            <h1 style={{ margin: 0, fontSize: "26px", fontWeight: 700, letterSpacing: "-0.01em" }}>
              {heading}
            </h1>
            <p style={{ margin: 0, fontSize: "15px", lineHeight: 1.5, color: "#9CA3AF" }}>
              {subheading}
            </p>
          </div>

          {/* Expired Session Status (AC-6 / AC-8) */}
          {!isRegister && state === "expired" && (
            <div
              role="status"
              aria-live="polite"
              style={{
                display: "flex",
                gap: "12px",
                alignItems: "flex-start",
                padding: "14px 16px",
                borderRadius: "10px",
                background: "#0F1D3A",
                border: "1px solid #1E3A8A",
                color: "#BFDBFE",
                fontSize: "14px",
                lineHeight: 1.5,
              }}
            >
              <svg
                aria-hidden="true"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                style={{ flex: "none", marginTop: "1px" }}
              >
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="16" x2="12" y2="12" />
                <line x1="12" y1="8" x2="12.01" y2="8" />
              </svg>
              <span>
                <strong style={{ fontWeight: 600 }}>Oturumunuz sona erdi.</strong> Devam etmek için
                yeniden giriş yapın.
              </span>
            </div>
          )}

          {/* Error Alert (AC-4 / AC-5) */}
          {!isRegister && state === "error" && (
            <div
              role="alert"
              style={{
                display: "flex",
                gap: "12px",
                alignItems: "flex-start",
                padding: "14px 16px",
                borderRadius: "10px",
                background: "#2A1215",
                border: "1px solid #7F1D1D",
                color: "#FCA5A5",
                fontSize: "14px",
                lineHeight: 1.5,
              }}
            >
              <svg
                aria-hidden="true"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                style={{ flex: "none", marginTop: "1px" }}
              >
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              <span>E-posta ya da parola hatalı. Bilgilerinizi kontrol edip tekrar deneyin.</span>
            </div>
          )}

          {/* Locked Account Alert (AC-5) */}
          {!isRegister && state === "locked" && (
            <div
              role="alert"
              style={{
                display: "flex",
                gap: "12px",
                alignItems: "flex-start",
                padding: "14px 16px",
                borderRadius: "10px",
                background: "#2A1F08",
                border: "1px solid #78350F",
                color: "#FCD34D",
                fontSize: "14px",
                lineHeight: 1.5,
              }}
            >
              <svg
                aria-hidden="true"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                style={{ flex: "none", marginTop: "1px" }}
              >
                <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                <path d="M7 11V7a5 5 0 0 1 10 0v4" />
              </svg>
              <span>
                <strong style={{ fontWeight: 600 }}>Çok fazla hatalı deneme.</strong> Bu adresle giriş
                15 dakika kilitlendi. Yaklaşık {retryMinutes ?? 14} dakika sonra tekrar deneyebilirsiniz.
              </span>
            </div>
          )}

          {/* Rate Limited Alert (AC-16) */}
          {isRegister && state === "rateLimited" && (
            <div
              role="alert"
              style={{
                display: "flex",
                gap: "12px",
                alignItems: "flex-start",
                padding: "14px 16px",
                borderRadius: "10px",
                background: "#2A1F08",
                border: "1px solid #78350F",
                color: "#FCD34D",
                fontSize: "14px",
                lineHeight: 1.5,
              }}
            >
              <svg
                aria-hidden="true"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                style={{ flex: "none", marginTop: "1px" }}
              >
                <circle cx="12" cy="12" r="10" />
                <polyline points="12 6 12 12 16 14" />
              </svg>
              <span>
                <strong style={{ fontWeight: 600 }}>Bu ağdan çok fazla kayıt denemesi yapıldı.</strong>{" "}
                Yaklaşık {retryMinutes ?? 48} dakika sonra tekrar deneyebilirsiniz.
              </span>
            </div>
          )}

          {/* Offline Server Unreachable Alert */}
          {state === "offline" && (
            <div
              role="alert"
              style={{
                display: "flex",
                flexDirection: "column",
                gap: "12px",
                padding: "14px 16px",
                borderRadius: "10px",
                background: "#2A1215",
                border: "1px solid #7F1D1D",
                color: "#FCA5A5",
                fontSize: "14px",
                lineHeight: 1.5,
              }}
            >
              <div style={{ display: "flex", gap: "12px", alignItems: "flex-start" }}>
                <svg
                  aria-hidden="true"
                  width="20"
                  height="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  style={{ flex: "none", marginTop: "1px" }}
                >
                  <line x1="1" y1="1" x2="23" y2="23" />
                  <path d="M16.72 11.06A10.94 10.94 0 0 1 19 12.55" />
                  <path d="M5 12.55a10.94 10.94 0 0 1 5.17-2.39" />
                  <path d="M10.71 5.05A16 16 0 0 1 22.58 9" />
                  <path d="M1.42 9a15.91 15.91 0 0 1 4.7-2.88" />
                  <path d="M8.53 16.11a6 6 0 0 1 6.95 0" />
                  <line x1="12" y1="20" x2="12.01" y2="20" />
                </svg>
                <span>
                  <strong style={{ fontWeight: 600 }}>Sunucuya ulaşılamıyor.</strong> Bağlantınızı
                  kontrol edip tekrar deneyin. Girdiğiniz bilgiler korunur.
                </span>
              </div>
              <button
                type="button"
                onClick={() => handleSubmit()}
                style={{
                  alignSelf: "flex-start",
                  minHeight: "44px",
                  padding: "0 16px",
                  borderRadius: "8px",
                  border: "1px solid #7F1D1D",
                  background: "transparent",
                  color: "#FCA5A5",
                  font: "inherit",
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                Tekrar dene
              </button>
            </div>
          )}

          {/* Form */}
          <form
            noValidate
            aria-busy={isSubmitting}
            onSubmit={handleSubmit}
            style={{ display: "flex", flexDirection: "column", gap: "18px" }}
          >
            <style
              dangerouslySetInnerHTML={{
                __html: ":focus-visible { outline: 3px solid #A5B4FC; outline-offset: 2px; }",
              }}
            />

            {/* Accessible Live Region for Field Errors (M-5) */}
            <div
              role="status"
              aria-live="polite"
              style={{
                position: "absolute",
                width: "1px",
                height: "1px",
                padding: 0,
                margin: "-1px",
                overflow: "hidden",
                clip: "rect(0, 0, 0, 0)",
                whiteSpace: "nowrap",
                border: 0,
              }}
            >
              {hasFieldErrors && [emailError, passwordError, roleError].filter(Boolean).join(". ")}
            </div>
            {/* Email Field */}
            <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
              <label htmlFor="email" style={{ fontSize: "14px", fontWeight: 500, color: "#E5E7EB" }}>
                E-posta
              </label>
              <input
                ref={emailInputRef}
                id="email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                onFocus={() => setEmailFocused(true)}
                onBlur={() => setEmailFocused(false)}
                placeholder="ornek@sirket.com"
                aria-invalid={hasFieldErrors && !!emailError ? "true" : undefined}
                aria-describedby={hasFieldErrors && emailError ? "email-error" : undefined}
                style={{
                  height: "46px",
                  boxSizing: "border-box",
                  padding: "0 14px",
                  borderRadius: "8px",
                  border:
                    hasFieldErrors && emailError
                      ? "2px solid #F87171"
                      : emailFocused
                      ? "1px solid #6366F1"
                      : "1px solid #374151",
                  outline: emailFocused && !emailError ? "3px solid #A5B4FC" : "none",
                  outlineOffset: "2px",
                  background: "#0B0F19",
                  color: "#F3F4F6",
                  font: "inherit",
                  fontSize: "16px",
                }}
              />
              {hasFieldErrors && emailError && (
                <p
                  id="email-error"
                  style={{
                    margin: 0,
                    display: "flex",
                    gap: "6px",
                    alignItems: "center",
                    fontSize: "13px",
                    color: "#FCA5A5",
                  }}
                >
                  <svg
                    aria-hidden="true"
                    width="14"
                    height="14"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <circle cx="12" cy="12" r="10" />
                    <line x1="12" y1="8" x2="12" y2="12" />
                    <line x1="12" y1="16" x2="12.01" y2="16" />
                  </svg>
                  {emailError}
                </p>
              )}
            </div>

            {/* Password Field */}
            <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
              <label
                htmlFor="password"
                style={{ fontSize: "14px", fontWeight: 500, color: "#E5E7EB" }}
              >
                Parola
              </label>
              <div style={{ position: "relative", display: "flex" }}>
                <input
                  ref={passwordInputRef}
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={isRegister ? "new-password" : "current-password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  aria-invalid={hasFieldErrors && !!passwordError ? "true" : undefined}
                  aria-describedby={
                    hasFieldErrors && passwordError
                      ? "password-error"
                      : isRegister
                      ? "password-hint"
                      : undefined
                  }
                  style={{
                    flex: "1 1 auto",
                    minWidth: 0,
                    height: "46px",
                    boxSizing: "border-box",
                    padding: "0 56px 0 14px",
                    borderRadius: "8px",
                    border:
                      hasFieldErrors && passwordError
                        ? "2px solid #F87171"
                        : "1px solid #374151",
                    background: "#0B0F19",
                    color: "#F3F4F6",
                    font: "inherit",
                    fontSize: "16px",
                  }}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? "Parolayı gizle" : "Parolayı göster"}
                  aria-pressed={showPassword ? "true" : "false"}
                  style={{
                    position: "absolute",
                    right: "1px",
                    top: "1px",
                    width: "44px",
                    height: "44px",
                    border: 0,
                    borderRadius: "8px",
                    background: "transparent",
                    color: "#9CA3AF",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    cursor: "pointer",
                  }}
                >
                  {showPassword ? (
                    <svg
                      aria-hidden="true"
                      width="20"
                      height="20"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    >
                      <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" />
                      <line x1="1" y1="1" x2="23" y2="23" />
                    </svg>
                  ) : (
                    <svg
                      aria-hidden="true"
                      width="20"
                      height="20"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    >
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                      <circle cx="12" cy="12" r="3" />
                    </svg>
                  )}
                </button>
              </div>

              {hasFieldErrors && passwordError && (
                <p
                  id="password-error"
                  style={{
                    margin: 0,
                    display: "flex",
                    gap: "6px",
                    alignItems: "center",
                    fontSize: "13px",
                    color: "#FCA5A5",
                  }}
                >
                  <svg
                    aria-hidden="true"
                    width="14"
                    height="14"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <circle cx="12" cy="12" r="10" />
                    <line x1="12" y1="8" x2="12" y2="12" />
                    <line x1="12" y1="16" x2="12.01" y2="16" />
                  </svg>
                  {passwordError}
                </p>
              )}

              {isRegister && !hasFieldErrors && (
                <p id="password-hint" style={{ margin: 0, fontSize: "13px", color: "#9CA3AF" }}>
                  10–128 karakter. Harf, rakam ya da sembol zorunlu değil.
                </p>
              )}
            </div>

            {/* Role Fieldset (Register Only) */}
            {isRegister && (
              <fieldset
                aria-describedby={hasFieldErrors && roleError ? "role-error" : undefined}
                style={{
                  margin: 0,
                  padding: 0,
                  border: 0,
                  display: "flex",
                  flexDirection: "column",
                  gap: "8px",
                }}
              >
                <legend
                  style={{
                    padding: 0,
                    marginBottom: "8px",
                    fontSize: "14px",
                    fontWeight: 500,
                    color: "#E5E7EB",
                  }}
                >
                  Hesap türü
                </legend>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
                    gap: "10px",
                  }}
                >
                  <label
                    htmlFor="role-brand"
                    style={{
                      display: "flex",
                      gap: "10px",
                      alignItems: "flex-start",
                      padding: "12px",
                      minHeight: "44px",
                      boxSizing: "border-box",
                      borderRadius: "10px",
                      border: `1px solid ${hasFieldErrors && roleError ? "#F87171" : "#374151"}`,
                      background: "#0B0F19",
                      cursor: "pointer",
                    }}
                  >
                    <input
                      ref={roleBrandInputRef}
                      id="role-brand"
                      type="radio"
                      name="role"
                      value="brand"
                      checked={role === "brand"}
                      onChange={() => setRole("brand")}
                      style={{
                        margin: "3px 0 0",
                        width: "18px",
                        height: "18px",
                        accentColor: "#6366F1",
                      }}
                    />
                    <span style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                      <span style={{ fontSize: "15px", fontWeight: 600 }}>Marka</span>
                      <span style={{ fontSize: "13px", lineHeight: 1.4, color: "#9CA3AF" }}>
                        Kampanya ve brief verir
                      </span>
                    </span>
                  </label>

                  <label
                    htmlFor="role-creator"
                    style={{
                      display: "flex",
                      gap: "10px",
                      alignItems: "flex-start",
                      padding: "12px",
                      minHeight: "44px",
                      boxSizing: "border-box",
                      borderRadius: "10px",
                      border: `1px solid ${hasFieldErrors && roleError ? "#F87171" : "#374151"}`,
                      background: "#0B0F19",
                      cursor: "pointer",
                    }}
                  >
                    <input
                      id="role-creator"
                      type="radio"
                      name="role"
                      value="creator"
                      checked={role === "creator"}
                      onChange={() => setRole("creator")}
                      style={{
                        margin: "3px 0 0",
                        width: "18px",
                        height: "18px",
                        accentColor: "#6366F1",
                      }}
                    />
                    <span style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                      <span style={{ fontSize: "15px", fontWeight: 600 }}>Creator</span>
                      <span style={{ fontSize: "13px", lineHeight: 1.4, color: "#9CA3AF" }}>
                        İçerik üretir ve teslim eder
                      </span>
                    </span>
                  </label>
                </div>

                {hasFieldErrors && roleError && (
                  <p
                    id="role-error"
                    style={{
                      margin: 0,
                      display: "flex",
                      gap: "6px",
                      alignItems: "center",
                      fontSize: "13px",
                      color: "#FCA5A5",
                    }}
                  >
                    <svg
                      aria-hidden="true"
                      width="14"
                      height="14"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2.5"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    >
                      <circle cx="12" cy="12" r="10" />
                      <line x1="12" y1="8" x2="12" y2="12" />
                      <line x1="12" y1="16" x2="12.01" y2="16" />
                    </svg>
                    {roleError}
                  </p>
                )}

                <p style={{ margin: 0, fontSize: "13px", color: "#9CA3AF" }}>
                  Hesap türü sonradan değiştirilemez.
                </p>
              </fieldset>
            )}

            {/* Submit Button */}
            {isSubmitting ? (
              <button
                type="submit"
                disabled
                aria-disabled="true"
                style={{
                  minHeight: "48px",
                  border: 0,
                  borderRadius: "10px",
                  background: "#312E81",
                  color: "#C7D2FE",
                  font: "inherit",
                  fontSize: "16px",
                  fontWeight: 600,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: "10px",
                  cursor: "not-allowed",
                }}
              >
                <svg
                  aria-hidden="true"
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                >
                  <path d="M21 12a9 9 0 1 1-6.22-8.56" />
                </svg>
                {submittingLabel}
              </button>
            ) : (
              <button
                type="submit"
                style={{
                  minHeight: "48px",
                  border: 0,
                  borderRadius: "10px",
                  background: "#4F46E5",
                  color: "#FFFFFF",
                  font: "inherit",
                  fontSize: "16px",
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                {submitLabel}
              </button>
            )}
          </form>

          {/* Switch Link */}
          <p style={{ margin: 0, textAlign: "center", fontSize: "14px", color: "#9CA3AF" }}>
            {switchPrompt}{" "}
            <Link
              href={switchHref}
              style={{
                color: "#A5B4FC",
                fontWeight: 600,
                textDecoration: "underline",
                textUnderlineOffset: "3px",
              }}
            >
              {switchLink}
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
