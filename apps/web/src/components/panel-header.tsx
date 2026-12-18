"use client";

import React from "react";
import type { Workspace } from "@bdm/shared";
import { logout } from "../lib/session-client";
import { WorkspaceSwitcher } from "./workspace-switcher";

/* Spec 0010: Ayarlar shows for the owner and a Yönetici. Spec 0012: Markalar comes first, in a creator
   workspace only (R-1); the old Briefler tab is gone for good. */
export type PanelTab = "markalar" | "creator" | "medya" | "icerik" | "story" | "editor" | "ayarlar";

interface PanelHeaderProps {
  activeTab?: PanelTab;
  onTabChange?: (tab: PanelTab) => void;
  user?: { email: string };
  organization?: string | null;
  workspaces?: Workspace[];
  currentWorkspaceId?: string | null;
  onWorkspaceChange?: (id: string) => void;
  /** false for a member with no workspace (R-7 "erişim yok") or before the first workspace exists */
  showTabs?: boolean;
  canSettings?: boolean;
  /** spec 0012 R-1: the selected workspace is a creator account */
  showBrands?: boolean;
  onLogout?: () => void;
}

// spec 0018: Creator x Marka follows Markalar, in a creator workspace only
const TAB_LABELS: Record<PanelTab, string> = { markalar: "Markalar", creator: "Creator x Marka", medya: "Medya", icerik: "İçerik", story: "Story", editor: "Editör", ayarlar: "Ayarlar" };

export function PanelHeader({
  activeTab = "story",
  onTabChange,
  user = { email: "" },
  organization,
  workspaces = [],
  currentWorkspaceId = null,
  onWorkspaceChange,
  showTabs = true,
  canSettings = false,
  showBrands = false,
  onLogout,
}: PanelHeaderProps) {
  const handleLogout = async () => {
    if (onLogout) {
      onLogout();
    } else {
      await logout();
    }
  };

  const tabs: PanelTab[] = [
    ...(showBrands ? (["markalar", "creator"] as const) : []),
    // spec 0017 C-7: every company has a media library
    "medya",
    // spec 0023: every company prepares and shares its content
    "icerik",
    "story",
    "editor",
    ...(canSettings ? (["ayarlar"] as const) : []),
  ];
  const orgName = organization || "BDM Media";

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
      <style>{`.bdm-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
header button:focus-visible,header select:focus-visible{outline:3px solid #A5B4FC;outline-offset:2px}`}</style>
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
          {orgName.charAt(0).toLocaleUpperCase("tr-TR")}
        </div>
        <span data-testid="org-name" style={{ fontSize: "17px", fontWeight: 700 }}>{orgName}</span>
      </div>

      {workspaces.length > 0 && currentWorkspaceId && (
        <WorkspaceSwitcher
          workspaces={workspaces}
          currentId={currentWorkspaceId}
          onChange={(id) => onWorkspaceChange?.(id)}
        />
      )}

      {showTabs ? (
        <nav
          aria-label="Panel bölümleri"
          style={{ display: "flex", flexWrap: "wrap", gap: "4px", flex: "1 1 auto" }}
        >
          {tabs.map((tab) => (
            <button
              key={tab}
              type="button"
              aria-current={activeTab === tab ? "page" : undefined}
              onClick={() => onTabChange?.(tab)}
              style={{
                minHeight: "44px",
                padding: "0 16px",
                border: 0,
                borderRadius: "8px",
                background: activeTab === tab ? "#1E1B4B" : "transparent",
                color: activeTab === tab ? "#E0E7FF" : "#D1D5DB",
                font: "inherit",
                fontSize: "15px",
                fontWeight: activeTab === tab ? 600 : 500,
                cursor: "pointer",
              }}
            >
              {TAB_LABELS[tab]}
            </button>
          ))}
        </nav>
      ) : (
        <div style={{ flex: "1 1 auto" }} />
      )}

      <div style={{ display: "flex", alignItems: "center", gap: "12px", flex: "none", flexWrap: "wrap" }}>
        <span style={{ fontSize: "14px", fontWeight: 500 }}>{user.email}</span>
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
