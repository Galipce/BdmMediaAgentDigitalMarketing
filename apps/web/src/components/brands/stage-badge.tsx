import React from "react";
import { BRAND_STAGE_LABELS, type BrandStage } from "@bdm/shared";
import { Pill, type Tone } from "../ui";

/** Stage colours (design 0012); the badge always carries its text, never colour alone. */
const TONES: Record<BrandStage, Omit<Tone, "label">> = {
  candidate: { bg: "#1F2937", fg: "#E5E7EB", bd: "#4B5563" },
  contacted: { bg: "#0F1D3A", fg: "#BFDBFE", bd: "#1E40AF" },
  negotiating: { bg: "#2A1F08", fg: "#FCD34D", bd: "#92400E" },
  agreed: { bg: "#062A1E", fg: "#6EE7B7", bd: "#047857" },
  completed: { bg: "#042F2E", fg: "#5EEAD4", bd: "#0F766E" },
  declined: { bg: "#2A1215", fg: "#FCA5A5", bd: "#7F1D1D" },
};

export function StageBadge({ stage, srPrefix }: { stage: BrandStage; srPrefix?: string }) {
  return <Pill tone={{ label: BRAND_STAGE_LABELS[stage], ...TONES[stage] }} srPrefix={srPrefix} />;
}
