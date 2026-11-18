"use client";

import React from "react";
import { logout } from "../lib/session-client";

export type PanelTab = "briefler" | "story" | "editor";

interface PanelHeaderProps {
  activeTab?: PanelTab;
  onTabChange?: (tab: PanelTab) => void;
  user?: {
    email: string;
    role: "brand" | "creator" | "admin";
  };
  onLogout?: () => void;
}

export function PanelHeader({
  activeTab = "briefler",
  onTabChange,
  user = { email: "marka@ornek.com", role: "brand" },
  onLogout,
}: PanelHeaderProps) {
  const handleLogout = async () => {
    if (onLogout) {
      onLogout();
    } else {
      await logout();
    }
  };

  const roleLabelMap: Record<string, string> = {
    brand: "Marka",
    creator: "Creator",
    admin: "Admin",
  };
  const roleLabel = roleLabelMap[user.role] || user.role;

  return (
    <header
      style={{
        boxSizing: "border-box",
        padding: "14px 32px",
        borderBottom: "1px solid #1F2937",
        background: "#0F1629",
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        gap: "16px 24px",
        color: "#F3F4F6",
        fontFamily: "Inter, -apple-system, 'Segoe UI', Roboto, sans-serif",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "10px", flex: "none" }}>
        <div
          aria-hidden="true"
          style={{
            width: "32px",
            height: "32px",
            borderRadius: "8px",
            background: "#4F46E5",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontWeight: 700,
            fontSize: "14px",
            color: "#FFFFFF",
          }}
        >
          B
        </div>
        <span style={{ fontSize: "17px", fontWeight: 700 }}>BDM Media</span>
      </div>

      <nav
        aria-label="Panel bölümleri"
        style={{ display: "flex", flexWrap: "wrap", gap: "4px", flex: "1 1 auto" }}
      >
        <button
          type="button"
          aria-current={activeTab === "briefler" ? "page" : undefined}
          onClick={() => onTabChange?.("briefler")}
          style={{
            minHeight: "44px",
            padding: "0 16px",
            border: 0,
            borderRadius: "8px",
            background: activeTab === "briefler" ? "#1E1B4B" : "transparent",
            color: activeTab === "briefler" ? "#E0E7FF" : "#D1D5DB",
            font: "inherit",
            fontSize: "15px",
            fontWeight: activeTab === "briefler" ? 600 : 500,
            cursor: "pointer",
          }}
        >
          Briefler
        </button>
        <button
          type="button"
          aria-current={activeTab === "story" ? "page" : undefined}
          onClick={() => onTabChange?.("story")}
          style={{
            minHeight: "44px",
            padding: "0 16px",
            border: 0,
            borderRadius: "8px",
            background: activeTab === "story" ? "#1E1B4B" : "transparent",
            color: activeTab === "story" ? "#E0E7FF" : "#D1D5DB",
            font: "inherit",
            fontSize: "15px",
            fontWeight: activeTab === "story" ? 600 : 500,
            cursor: "pointer",
          }}
        >
          Story
        </button>
        <button
          type="button"
          aria-current={activeTab === "editor" ? "page" : undefined}
          onClick={() => onTabChange?.("editor")}
          style={{
            minHeight: "44px",
            padding: "0 16px",
            border: 0,
            borderRadius: "8px",
            background: activeTab === "editor" ? "#1E1B4B" : "transparent",
            color: activeTab === "editor" ? "#E0E7FF" : "#D1D5DB",
            font: "inherit",
            fontSize: "15px",
            fontWeight: activeTab === "editor" ? 600 : 500,
            cursor: "pointer",
          }}
        >
          Editör
        </button>
      </nav>

      <div style={{ display: "flex", alignItems: "center", gap: "12px", flex: "none", flexWrap: "wrap" }}>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: "2px" }}>
          <span style={{ fontSize: "14px", fontWeight: 500 }}>{user.email}</span>
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              padding: "2px 8px",
              borderRadius: "999px",
              background: "#1E1B4B",
              color: "#C7D2FE",
              fontSize: "12px",
              fontWeight: 600,
            }}
          >
            <span
              style={{
                position: "absolute",
                width: "1px",
                height: "1px",
                overflow: "hidden",
                clip: "rect(0 0 0 0)",
              }}
            >
              Rol:{" "}
            </span>
            {roleLabel}
          </span>
        </div>

        <button
          type="button"
          onClick={handleLogout}
          style={{
            minHeight: "44px",
            padding: "0 14px",
            borderRadius: "8px",
            border: "1px solid #374151",
            background: "transparent",
            color: "#E5E7EB",
            font: "inherit",
            fontSize: "14px",
            fontWeight: 600,
            display: "flex",
            alignItems: "center",
            gap: "8px",
            cursor: "pointer",
          }}
        >
          <svg
            aria-hidden="true"
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
            <polyline points="16 17 21 12 16 7" />
            <line x1="21" y1="12" x2="9" y2="12" />
          </svg>
          Çıkış yap
        </button>
      </div>
    </header>
  );
}
