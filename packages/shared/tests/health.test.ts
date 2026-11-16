import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { HealthStatusSchema, UserRoleSchema } from "../src/schemas/health.ts";

describe("Shared Schemas — Health & UserRole", () => {
  test("UserRoleSchema validates allowed roles and rejects invalid", () => {
    assert.equal(UserRoleSchema.parse("creator"), "creator");
    assert.equal(UserRoleSchema.parse("brand"), "brand");
    assert.equal(UserRoleSchema.parse("admin"), "admin");
    assert.throws(() => UserRoleSchema.parse("invalid_role"));
  });

  test("HealthStatusSchema validates correct health response", () => {
    const validData = {
      status: "ok",
      service: "ai-engine",
      version: "0.1.0",
      timestamp: new Date().toISOString()
    };
    const parsed = HealthStatusSchema.parse(validData);
    assert.equal(parsed.status, "ok");
    assert.equal(parsed.service, "ai-engine");
  });

  test("HealthStatusSchema rejects missing required fields", () => {
    const invalidData = {
      status: "ok"
    };
    assert.throws(() => HealthStatusSchema.parse(invalidData));
  });
});
