import { z } from "zod";
import { UserSchema } from "./auth.ts";

/**
 * Spec 0010 — organization, workspaces (şirketler), members and per-workspace roles.
 * The server (services/api) is the authority; these schemas shape the web client's requests and read
 * the responses. Limits and reason codes mirror services/api/app/workspace_rules.py.
 */

export const WORKSPACE_LIMITS = {
  nameMin: 1,
  nameMax: 80,
  descriptionMax: 500,
  passwordMin: 10,
  passwordMax: 128,
} as const;

export const WorkspaceKindSchema = z.enum(["creator", "local_business"]);
export type WorkspaceKind = z.infer<typeof WorkspaceKindSchema>;

export const WorkspaceRoleSchema = z.enum(["manager", "editor", "viewer"]);
export type WorkspaceRole = z.infer<typeof WorkspaceRoleSchema>;

/** Turkish labels, as the panel shows them (R-5). */
export const WORKSPACE_ROLE_LABELS: Record<WorkspaceRole, string> = {
  manager: "Yönetici",
  editor: "Editör",
  viewer: "İzleyici",
};
export const WORKSPACE_KIND_LABELS: Record<WorkspaceKind, string> = {
  creator: "Creator hesabı",
  local_business: "Yerel işletme",
};

export const WorkspaceSchema = z.object({
  id: z.string(),
  name: z.string(),
  kind: WorkspaceKindSchema,
  description: z.string(),
  role: WorkspaceRoleSchema,
  memberCount: z.number().int().optional(),
});
export type Workspace = z.infer<typeof WorkspaceSchema>;

export const MeResponseSchema = z.object({
  user: UserSchema,
  organization: z.object({ name: z.string() }).nullable(),
  workspaces: z.array(WorkspaceSchema),
});
export type MeResponse = z.infer<typeof MeResponseSchema>;

const trimmed = (min: number, max: number) => z.string().trim().min(min).max(max);

export const WorkspaceInputSchema = z
  .object({
    name: trimmed(WORKSPACE_LIMITS.nameMin, WORKSPACE_LIMITS.nameMax),
    kind: WorkspaceKindSchema,
    description: trimmed(0, WORKSPACE_LIMITS.descriptionMax).optional(),
  })
  .strict();
export type WorkspaceInput = z.infer<typeof WorkspaceInputSchema>;

export const WorkspaceEditSchema = WorkspaceInputSchema.partial().strict();
export type WorkspaceEdit = z.infer<typeof WorkspaceEditSchema>;

const Password = z.string().min(WORKSPACE_LIMITS.passwordMin).max(WORKSPACE_LIMITS.passwordMax);

export const MemberInputSchema = z
  .object({
    email: z.string().trim().toLowerCase().max(254).regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/),
    temporaryPassword: Password,
    workspaces: z
      .array(z.object({ workspaceId: z.string(), role: WorkspaceRoleSchema }).strict())
      .optional(),
  })
  .strict();
export type MemberInput = z.infer<typeof MemberInputSchema>;

export const NewPasswordInputSchema = z.object({ newPassword: Password }).strict();

export const OrgMemberSchema = z.object({
  id: z.string(),
  email: z.string(),
  isOwner: z.boolean(),
  mustChangePassword: z.boolean(),
  workspaces: z.array(z.object({ workspaceId: z.string(), role: WorkspaceRoleSchema })),
});
export type OrgMember = z.infer<typeof OrgMemberSchema>;

export const WorkspaceMembersResponseSchema = z.object({
  members: z.array(
    z.object({ id: z.string(), email: z.string(), role: WorkspaceRoleSchema, isOwner: z.boolean() })
  ),
  candidates: z.array(z.object({ id: z.string(), email: z.string() })),
});
export type WorkspaceMembersResponse = z.infer<typeof WorkspaceMembersResponseSchema>;

export const WorkspaceReasonCodeSchema = z.enum([
  "VALIDATION_FAILED",
  "NAME_LENGTH",
  "DESCRIPTION_LENGTH",
  "KIND_INVALID",
  "ROLE_INVALID",
  "EMAIL_INVALID",
  "PASSWORD_LENGTH",
  "FIELD_NULL",
  "FIELD_UNKNOWN",
  "FIELD_TYPE",
  "NOT_FOUND",
  "WORKSPACE_NOT_FOUND",
  "MEMBER_NOT_FOUND",
  "OWNER_ONLY",
  "ROLE_FORBIDDEN",
  "OWNER_PROTECTED",
  "PASSWORD_CHANGE_REQUIRED",
  "PASSWORD_ALREADY_SET",
  "WORKSPACE_NAME_TAKEN",
  "EMAIL_TAKEN",
]);
export type WorkspaceReasonCode = z.infer<typeof WorkspaceReasonCodeSchema>;
