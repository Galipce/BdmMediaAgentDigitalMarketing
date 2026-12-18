// Spec 0013 web tests: drafts and a fake outreach API. Not a test file.
import type { Draft, DraftGenerateInput, DraftSummary } from "@bdm/shared";
import { failure } from "./brands-fixtures.ts";

export const EMAIL_BODY = "Merhaba Lavanta Kozmetik ekibi,\n\nYaz koleksiyonunuz için kısa videolar öneriyoruz.\n\nthedidivibe ekibi";

export function makeDraft(id: string, extra: Partial<Draft> = {}): Draft {
  return {
    id,
    brandId: "b1",
    channel: "email",
    language: "tr",
    instruction: "",
    subject: "Yaz koleksiyonu için iş birliği",
    body: EMAIL_BODY,
    status: "draft",
    version: 1,
    createdBy: "mert@ornek.com",
    createdAt: "2026-12-09T08:20:00Z",
    updatedAt: "2026-12-09T08:20:00Z",
    approvedBy: null,
    approvedAt: null,
    // spec 0014: the empty send record (the defaults DraftSchema gives a 0013-shaped answer)
    sendState: null,
    sentBy: null,
    sentAt: null,
    sentTo: [],
    sentCc: [],
    sentManually: false,
    reply: null, // spec 0016: not sent, no replies
    basedOnProposalAt: null, // spec 0019: not based on a proposal
    replyOf: null, // spec 0017: not a reply draft
    ...extra,
  };
}

const summary = (d: Draft): DraftSummary => {
  const { body, instruction, ...rest } = d;
  void instruction;
  return { ...rest, preview: d.subject || body.slice(0, 120) };
};

/** An in-memory outreach API; each method can be overridden. `log` records the calls. */
export function fakeOutreach(start: Draft[], opts: { remaining?: number; descriptionEmpty?: boolean; proposalAt?: string | null } = {}, overrides: Record<string, unknown> = {}) {
  const drafts = new Map(start.map((d) => [d.id, d]));
  const log: string[] = [];
  let remaining = opts.remaining ?? 27;
  const quota = () => ({ used: 30 - remaining, limit: 30, remaining, resetsAt: "2026-12-09T21:00:00+00:00" });
  const api = {
    list: async () => {
      log.push("list");
      return { ok: true, data: { drafts: [...drafts.values()].reverse().map(summary), quota: quota(), companyDescriptionEmpty: Boolean(opts.descriptionEmpty), proposalAt: opts.proposalAt ?? null } };
    },
    generate: async (_w: string, _b: string, input: DraftGenerateInput) => {
      log.push(`generate ${JSON.stringify(input)}`);
      const d = makeDraft(`n${drafts.size + 1}`, {
        channel: input.channel,
        language: input.language ?? "tr",
        instruction: input.instruction ?? "",
        subject: input.channel === "dm" ? "" : "Yaz koleksiyonu için iş birliği",
        body: input.channel === "dm" ? "Merhaba! thedidivibe'den yazıyoruz." : EMAIL_BODY,
      });
      drafts.set(d.id, d);
      remaining -= 1;
      return { ok: true, data: { draft: d, quota: quota() } };
    },
    get: async (_w: string, _b: string, id: string) => {
      log.push(`get ${id}`);
      const d = drafts.get(id);
      return d ? { ok: true, data: { draft: d } } : failure(404, "DRAFT_NOT_FOUND", "Taslak bulunamadı.");
    },
    edit: async (_w: string, _b: string, id: string, input: { subject?: string; body?: string }) => {
      log.push(`edit ${id} ${JSON.stringify(input)}`);
      const d = { ...drafts.get(id)!, ...input, version: drafts.get(id)!.version + 1 };
      drafts.set(id, d);
      return { ok: true, data: { draft: d } };
    },
    approve: async (_w: string, _b: string, id: string, version: number) => {
      log.push(`approve ${id} v${version}`);
      const d = { ...drafts.get(id)!, status: "approved" as const, approvedBy: "sahip@ornek.com", approvedAt: "2026-12-09T08:42:00Z" };
      drafts.set(id, d);
      return { ok: true, data: { draft: d } };
    },
    duplicate: async (_w: string, _b: string, id: string) => {
      log.push(`duplicate ${id}`);
      const src = drafts.get(id)!;
      const d = { ...src, id: `n${drafts.size + 1}`, status: "draft" as const, version: 1, approvedBy: null, approvedAt: null };
      drafts.set(d.id, d);
      return { ok: true, data: { draft: d } };
    },
    remove: async (_w: string, _b: string, id: string) => {
      log.push(`remove ${id}`);
      drafts.delete(id);
      return { ok: true, data: null };
    },
    // spec 0017: a reply draft answering the sent draft `id`
    replyDraft: async (_w: string, _b: string, id: string, input: { language?: "tr" | "en"; instruction?: string }) => {
      log.push(`replyDraft ${id} ${JSON.stringify(input)}`);
      const src = drafts.get(id)!;
      const d = makeDraft(`n${drafts.size + 1}`, {
        language: input.language ?? "tr",
        instruction: input.instruction ?? "",
        subject: `Re: ${src.subject}`,
        body: "Merhaba,\n\nHızlı dönüşünüz için teşekkür ederiz.\n\nthedidivibe ekibi",
        replyOf: { draftId: id, at: src.reply?.lastAt ?? null, from: src.reply?.lastFrom ?? null },
      });
      drafts.set(d.id, d);
      remaining -= 1;
      return { ok: true, data: { draft: d, quota: quota(), truncated: false } };
    },
    ...overrides,
  };
  return { api: api as never, log, drafts };
}
