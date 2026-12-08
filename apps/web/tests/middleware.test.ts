import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { middleware } from "../src/middleware.ts";
import { NextRequest } from "next/server.js";

describe("Web Middleware Session Gate (AC-12)", () => {
  it("redirects unauthenticated request on / to /giris", () => {
    const req = new NextRequest("http://localhost:3000/");
    const res = middleware(req);
    assert.equal(res.status, 307);
    assert.equal(res.headers.get("location"), "http://localhost:3000/giris");
  });

  it("allows unauthenticated request on public /giris", () => {
    const req = new NextRequest("http://localhost:3000/giris");
    const res = middleware(req);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("location"), null);
  });

  it("sends /kayit to /giris with or without a session (registration closed)", () => {
    // spec 0010 AC-1 (plan R-2): registration is closed; /kayit leads to sign-in, with or without a session
    const req = new NextRequest("http://localhost:3000/kayit");
    const res = middleware(req);
    assert.equal(res.status, 307);
    assert.equal(res.headers.get("location"), "http://localhost:3000/giris");
    const signedIn = new NextRequest("http://localhost:3000/kayit", { headers: { cookie: "access_token=x" } });
    assert.equal(middleware(signedIn).headers.get("location"), "http://localhost:3000/giris");
  });

  it("allows unauthenticated static assets and api/auth endpoints", () => {
    const reqNext = new NextRequest("http://localhost:3000/_next/static/chunk.js");
    assert.equal(middleware(reqNext).status, 200);

    const reqApi = new NextRequest("http://localhost:3000/api/auth/login");
    assert.equal(middleware(reqApi).status, 200);
  });

  it("allows request on / when access_token cookie is present", () => {
    const req = new NextRequest("http://localhost:3000/", {
      headers: {
        cookie: "access_token=valid_token_value",
      },
    });
    const res = middleware(req);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("location"), null);
  });

  it("allows request on / when access_token cookie is present even if JWT payload exp is expired (M-3, H-4)", () => {
    // Expired JWT payload (exp: 1 hour in the past). Middleware only checks cookie existence.
    const expiredPayload = Buffer.from(
      JSON.stringify({ sub: "user-1", exp: Math.floor(Date.now() / 1000) - 3600 })
    ).toString("base64url");
    const expiredJwt = `eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.${expiredPayload}.dummySignature`;

    const req = new NextRequest("http://localhost:3000/", {
      headers: {
        cookie: `access_token=${expiredJwt}`,
      },
    });
    const res = middleware(req);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("location"), null);
  });
});
