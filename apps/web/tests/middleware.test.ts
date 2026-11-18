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

  it("allows unauthenticated request on public /kayit", () => {
    const req = new NextRequest("http://localhost:3000/kayit");
    const res = middleware(req);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("location"), null);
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
});
