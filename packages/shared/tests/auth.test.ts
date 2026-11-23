import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  RegisterInputSchema,
  LoginInputSchema,
  UserSchema,
  AuthReasonCodeSchema,
  ApiErrorResponseSchema,
  type AuthReasonCode,
} from "../src/schemas/auth.ts";

describe("Shared Auth Schemas & Contracts (Spec 0008)", () => {
  describe("RegisterInputSchema boundaries & normalization", () => {
    test("valid registration with 10-char password and creator role", () => {
      const parsed = RegisterInputSchema.parse({
        email: "  Creator@Example.COM  ",
        password: "1234567890",
        role: "creator",
      });
      assert.equal(parsed.email, "creator@example.com");
      assert.equal(parsed.password, "1234567890");
      assert.equal(parsed.role, "creator");
    });

    test("valid registration with 128-char password and brand role", () => {
      const longPass = "a".repeat(128);
      const parsed = RegisterInputSchema.parse({
        email: "Brand@Test.io",
        password: longPass,
        role: "brand",
      });
      assert.equal(parsed.email, "brand@test.io");
      assert.equal(parsed.password.length, 128);
      assert.equal(parsed.role, "brand");
    });

    test("rejects password shorter than 10 chars (9 chars)", () => {
      assert.throws(
        () =>
          RegisterInputSchema.parse({
            email: "user@example.com",
            password: "a".repeat(9),
            role: "creator",
          }),
        /Parola en az 10 karakter olmalı/
      );
    });

    test("rejects password longer than 128 chars (129 chars)", () => {
      assert.throws(
        () =>
          RegisterInputSchema.parse({
            email: "user@example.com",
            password: "a".repeat(129),
            role: "brand",
          }),
        /Parola en fazla 128 karakter olmalı/
      );
    });

    test("rejects admin role on registration", () => {
      assert.throws(() =>
        RegisterInputSchema.parse({
          email: "admin@example.com",
          password: "password12345",
          role: "admin",
        })
      );
    });

    test("rejects invalid role on registration", () => {
      assert.throws(() =>
        RegisterInputSchema.parse({
          email: "user@example.com",
          password: "password12345",
          role: "moderator",
        })
      );
    });

    test("rejects invalid email formats", () => {
      const invalidEmails = [
        "not-an-email",
        "missing@domain",
        "@nodomain.com",
        "spaces in@email.com",
      ];
      for (const email of invalidEmails) {
        assert.throws(
          () =>
            RegisterInputSchema.parse({
              email,
              password: "password12345",
              role: "creator",
            }),
          /Geçerli bir e-posta adresi/
        );
      }
    });
  });

  describe("LoginInputSchema validation", () => {
    test("valid login input with email normalization", () => {
      const parsed = LoginInputSchema.parse({
        email: "  User@domain.COM ",
        password: "anySecretPassword",
      });
      assert.equal(parsed.email, "user@domain.com");
      assert.equal(parsed.password, "anySecretPassword");
    });

    test("rejects empty password", () => {
      assert.throws(
        () =>
          LoginInputSchema.parse({
            email: "user@domain.com",
            password: "",
          }),
        /Parola boş olamaz/
      );
    });

    test("rejects invalid email", () => {
      assert.throws(
        () =>
          LoginInputSchema.parse({
            email: "invalid-email",
            password: "somepassword",
          }),
        /Geçerli bir e-posta adresi/
      );
    });
  });

  describe("UserSchema & Role validation", () => {
    test("valid user objects for all three roles", () => {
      for (const role of ["creator", "brand", "admin"] as const) {
        const user = UserSchema.parse({
          id: "018e3a2b-1234-7000-8000-000000000001",
          email: `${role}@example.com`,
          role,
          createdAt: new Date().toISOString(),
        });
        assert.equal(user.role, role);
      }
    });

    test("rejects unknown user role", () => {
      assert.throws(() =>
        UserSchema.parse({
          id: "some-id",
          email: "test@test.com",
          role: "superadmin",
        })
      );
    });
  });

  describe("AuthReasonCodeSchema & ApiErrorResponseSchema", () => {
    test("all standard reason codes are accepted", () => {
      const expectedCodes: AuthReasonCode[] = [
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
      ];
      for (const code of expectedCodes) {
        assert.equal(AuthReasonCodeSchema.parse(code), code);
      }
    });

    test("rejects unknown reason code", () => {
      assert.throws(() => AuthReasonCodeSchema.parse("UNKNOWN_CODE"));
    });

    test("validates structured api error response", () => {
      const err = ApiErrorResponseSchema.parse({
        error: {
          code: "VALIDATION_FAILED",
          message: "Doğrulama hatası",
          details: [
            { field: "email", reason: "EMAIL_INVALID", message: "Geçersiz e-posta" },
          ],
        },
      });
      assert.equal(err.error.code, "VALIDATION_FAILED");
      assert.equal(err.error.details.length, 1);
    });
  });

  describe("Shared & API Contract Identity (test_contract.py alignment)", () => {
    test("validates exact test_contract register payload shape", () => {
      const regPayload = {
        email: "contract.user@example.com",
        password: "validContractPassword123",
        role: "creator" as const,
      };
      const parsed = RegisterInputSchema.parse(regPayload);
      assert.equal(parsed.email, regPayload.email);
      assert.equal(parsed.password, regPayload.password);
      assert.equal(parsed.role, regPayload.role);
    });

    test("validates exact test_contract login payload shape", () => {
      const loginPayload = {
        email: "contract.user@example.com",
        password: "validContractPassword123",
      };
      const parsed = LoginInputSchema.parse(loginPayload);
      assert.equal(parsed.email, loginPayload.email);
      assert.equal(parsed.password, loginPayload.password);
    });
  });
});
