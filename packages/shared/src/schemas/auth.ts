import { z } from "zod";

export const RoleSchema = z.enum(["creator", "brand", "admin"]);
export type Role = z.infer<typeof RoleSchema>;

export const RegisterRoleSchema = z.enum(["creator", "brand"], {
  message: "Hesap türünü seçin.",
});
export type RegisterRole = z.infer<typeof RegisterRoleSchema>;

export const EMAIL_REGEX = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export const RegisterInputSchema = z.object({
  email: z
    .string()
    .trim()
    .toLowerCase()
    .max(254, "Geçerli bir e-posta adresi girin.")
    .refine((val) => EMAIL_REGEX.test(val), {
      message: "Geçerli bir e-posta adresi girin.",
    }),
  password: z
    .string()
    .min(10, "Parola en az 10 karakter olmalı.")
    .max(128, "Parola en fazla 128 karakter olmalı."),
  role: RegisterRoleSchema,
});
export type RegisterInput = z.infer<typeof RegisterInputSchema>;

export const LoginInputSchema = z.object({
  email: z
    .string()
    .trim()
    .toLowerCase()
    .max(254, "Geçerli bir e-posta adresi girin.")
    .refine((val) => EMAIL_REGEX.test(val), {
      message: "Geçerli bir e-posta adresi girin.",
    }),
  password: z.string().min(1, "Parola boş olamaz."),
});
export type LoginInput = z.infer<typeof LoginInputSchema>;

export const UserSchema = z.object({
  id: z.string(),
  email: z.string(),
  role: RoleSchema,
  createdAt: z.string().optional(),
  // spec 0010: permissions come from these and the workspace roles; `role` stays for the parked briefs
  isOwner: z.boolean().optional(),
  mustChangePassword: z.boolean().optional(),
});
export type User = z.infer<typeof UserSchema>;

export const AuthResponseSchema = z.object({
  user: UserSchema,
});
export type AuthResponse = z.infer<typeof AuthResponseSchema>;

export const AuthReasonCodeSchema = z.enum([
  "VALIDATION_FAILED",
  "EMAIL_INVALID",
  "PASSWORD_LENGTH",
  "ROLE_INVALID",
  "EMAIL_TAKEN",
  "INVALID_CREDENTIALS",
  "ACCOUNT_LOCKED",
  "REGISTER_RATE_LIMITED",
  "SESSION_EXPIRED",
  "SESSION_REVOKED",
  "UNAUTHENTICATED",
]);
export type AuthReasonCode = z.infer<typeof AuthReasonCodeSchema>;

export const ApiErrorPayloadSchema = z.object({
  code: z.string(),
  message: z.string(),
  details: z.array(z.record(z.string(), z.unknown())).default([]),
});
export type ApiErrorPayload = z.infer<typeof ApiErrorPayloadSchema>;

export const ApiErrorResponseSchema = z.object({
  error: ApiErrorPayloadSchema,
});
export type ApiErrorResponse = z.infer<typeof ApiErrorResponseSchema>;
