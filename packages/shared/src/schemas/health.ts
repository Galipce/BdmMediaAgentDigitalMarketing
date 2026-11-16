import { z } from "zod";

export const UserRoleSchema = z.enum(["creator", "brand", "admin"]);
export type UserRole = z.infer<typeof UserRoleSchema>;

export const HealthStatusSchema = z.object({
  status: z.enum(["ok", "degraded", "error"]),
  service: z.string().min(1),
  version: z.string().min(1),
  timestamp: z.string().datetime()
});
export type HealthStatus = z.infer<typeof HealthStatusSchema>;
