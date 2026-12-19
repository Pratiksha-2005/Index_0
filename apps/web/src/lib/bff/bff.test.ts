import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET as csrfRouteGet } from "@/app/api/v1/auth/csrf/route";
import { POST as loginRoutePost } from "@/app/api/v1/auth/login/route";
import { POST as logoutRoutePost } from "@/app/api/v1/auth/logout/route";
import { POST as refreshRoutePost } from "@/app/api/v1/auth/refresh/route";
import { POST as registerRoutePost } from "@/app/api/v1/auth/register/route";
import { GET as sessionRouteGet } from "@/app/api/v1/auth/session/route";
import {
  DELETE as proxyDelete,
  GET as proxyGet,
  PATCH as proxyPatch,
  POST as proxyPost,
} from "@/app/api/v1/[...path]/route";
import {
  ACCESS_COOKIE_NAME,
  CSRF_COOKIE_NAME,
  REFRESH_COOKIE_NAME,
  shouldUseSecureCookies,
} from "@/lib/bff/cookies";
import { validateCsrfRequest } from "@/lib/bff/csrf";
import { buildBackendTargetUrl, isAllowedProxyPath } from "@/lib/bff/proxy";

const SAMPLE_USER = {
  id: "2f43c3f8-8c2e-4f1b-9a8d-7c6e5d4c3b2a",
  full_name: "Ada Lovelace",
  email: "ada@index0.dev",
  is_active: true,
  is_verified: true,
  created_at: "2026-12-16T00:00:00Z",
  updated_at: "2026-12-16T00:00:00Z",
};

describe("Next.js BFF security, cookies, CSRF, and proxy", () => {
  const originalEnv = { ...process.env };

  beforeEach(() => {
    vi.restoreAllMocks();
    process.env.INDEX0_BACKEND_API_URL = "http://127.0.0.1:8001/api/v1";
    delete process.env.INDEX0_COOKIE_SECURE;
  });

  afterEach(() => {
    process.env = { ...originalEnv };
  });

  it("sets Secure cookies on HTTPS/forwarded-HTTPS and omits Secure on HTTP localhost", () => {
    expect(
      shouldUseSecureCookies(new Request("http://localhost:3001/api/v1/auth/login")),
    ).toBe(false);
    expect(
      shouldUseSecureCookies(
        new Request("https://app.index0.dev/api/v1/auth/login"),
      ),
    ).toBe(true);
    expect(
      shouldUseSecureCookies(
        new Request("http://localhost:3001/api/v1/auth/login", {
          headers: { "x-forwarded-proto": "https" },
        }),
      ),
    ).toBe(true);
  });

  it("allows only strict Phase 1/2 API paths and blocks path traversal or SSRF", () => {
    expect(isAllowedProxyPath(["organizations"], "GET")).toBe(true);
    expect(isAllowedProxyPath(["organizations"], "POST")).toBe(true);
    expect(
      isAllowedProxyPath(
        ["organizations", "11111111-1111-4111-8111-111111111111", "projects"],
        "POST",
      ),
    ).toBe(true);

    expect(isAllowedProxyPath(["organizations", "..", "admin"], "GET")).toBe(
      false,
    );
    expect(isAllowedProxyPath(["organizations"], "DELETE")).toBe(false);
    expect(isAllowedProxyPath(["internal", "secrets"], "GET")).toBe(false);

    const target = buildBackendTargetUrl("/organizations");
    expect(target.toString()).toBe("http://127.0.0.1:8001/api/v1/organizations");
  });

  it("enforces same-origin Origin/Referer and double-submit CSRF tokens on unsafe requests", () => {
    const crossOriginReq = new NextRequest("http://localhost:3001/api/v1/organizations", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        origin: "https://evil.example",
        "x-csrf-token": "abc",
        cookie: `${CSRF_COOKIE_NAME}=abc`,
      },
    });
    expect(validateCsrfRequest(crossOriginReq)?.status).toBe(403);

    const mismatchedCsrfReq = new NextRequest("http://localhost:3001/api/v1/organizations", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        origin: "http://localhost:3001",
        "x-csrf-token": "wrong",
        cookie: `${CSRF_COOKIE_NAME}=expected`,
      },
    });
    expect(validateCsrfRequest(mismatchedCsrfReq)?.status).toBe(403);

    const validReq = new NextRequest("http://localhost:3001/api/v1/organizations", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        origin: "http://localhost:3001",
        "x-csrf-token": "matching-token",
        cookie: `${CSRF_COOKIE_NAME}=matching-token`,
      },
    });
    expect(validateCsrfRequest(validReq)).toBeNull();
  });

  it("sets HttpOnly SameSite=Lax auth cookies on login and never exposes JWTs in JSON", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            access_token: "secret-access-jwt",
            refresh_token: "secret-refresh-jwt",
            token_type: "bearer",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(SAMPLE_USER), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );

    const req = new NextRequest("http://localhost:3001/api/v1/auth/login", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        origin: "http://localhost:3001",
        "content-type": "application/json",
        "x-csrf-token": "csrf-123",
        cookie: `${CSRF_COOKIE_NAME}=csrf-123`,
      },
      body: JSON.stringify({
        email: "ada@index0.dev",
        password: "StrongPassword!123",
      }),
    });

    const response = await loginRoutePost(req);
    expect(response.status).toBe(200);

    const bodyText = await response.text();
    expect(bodyText).not.toContain("secret-access-jwt");
    expect(bodyText).not.toContain("secret-refresh-jwt");
    expect(JSON.parse(bodyText)).toEqual({
      authenticated: true,
      user: SAMPLE_USER,
    });

    const accessCookie = response.cookies.get(ACCESS_COOKIE_NAME);
    const refreshCookie = response.cookies.get(REFRESH_COOKIE_NAME);
    const csrfCookie = response.cookies.get(CSRF_COOKIE_NAME);

    expect(accessCookie?.value).toBe("secret-access-jwt");
    expect(accessCookie?.httpOnly).toBe(true);
    expect(accessCookie?.sameSite).toBe("lax");
    expect(accessCookie?.path).toBe("/");

    expect(refreshCookie?.value).toBe("secret-refresh-jwt");
    expect(refreshCookie?.httpOnly).toBe(true);
    expect(refreshCookie?.sameSite).toBe("lax");
    expect(refreshCookie?.path).toBe("/api/v1/auth");

    expect(csrfCookie?.httpOnly).toBe(false);
    expect(csrfCookie?.value).not.toBe("csrf-123");
    expect(fetchSpy).toHaveBeenCalledTimes(2);
  });

  it("rotates access cookie via /auth/refresh and restores expired session cleanly", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          access_token: "refreshed-access-jwt",
          token_type: "bearer",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const refreshReq = new NextRequest("http://localhost:3001/api/v1/auth/refresh", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        origin: "http://localhost:3001",
        "x-csrf-token": "csrf-123",
        cookie: `${CSRF_COOKIE_NAME}=csrf-123; ${REFRESH_COOKIE_NAME}=valid-refresh-jwt`,
      },
    });

    const refreshRes = await refreshRoutePost(refreshReq);
    expect(refreshRes.status).toBe(200);
    expect(await refreshRes.json()).toEqual({ authenticated: true });
    expect(refreshRes.cookies.get(ACCESS_COOKIE_NAME)?.value).toBe(
      "refreshed-access-jwt",
    );

    // Also test /auth/session auto-refresh when access cookie expired (401 on /me)
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response(null, { status: 401 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ access_token: "new-access-from-session" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(SAMPLE_USER), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );

    const sessionReq = new NextRequest("http://localhost:3001/api/v1/auth/session", {
      method: "GET",
      headers: {
        cookie: `${ACCESS_COOKIE_NAME}=expired; ${REFRESH_COOKIE_NAME}=valid-refresh-jwt; ${CSRF_COOKIE_NAME}=csrf-123`,
      },
    });
    const sessionRes = await sessionRouteGet(sessionReq);
    expect(sessionRes.status).toBe(200);
    expect(await sessionRes.json()).toEqual({
      authenticated: true,
      user: SAMPLE_USER,
    });
    expect(sessionRes.cookies.get(ACCESS_COOKIE_NAME)?.value).toBe(
      "new-access-from-session",
    );
  });

  it("revokes server tokens on logout and clears cookies even if backend fails", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new Error("Backend unreachable"));

    const req = new NextRequest("http://localhost:3001/api/v1/auth/logout", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        origin: "http://localhost:3001",
        "x-csrf-token": "csrf-123",
        cookie: `${ACCESS_COOKIE_NAME}=acc; ${REFRESH_COOKIE_NAME}=ref; ${CSRF_COOKIE_NAME}=csrf-123`,
      },
    });

    const response = await logoutRoutePost(req);
    expect(response.status).toBe(503);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(response.cookies.get(ACCESS_COOKIE_NAME)?.maxAge).toBe(0);
    expect(response.cookies.get(REFRESH_COOKIE_NAME)?.maxAge).toBe(0);
    expect(response.cookies.get(CSRF_COOKIE_NAME)?.maxAge).toBe(0);
  });

  it("forwards HttpOnly access cookie as Bearer header for proxied organization/project calls", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const getReq = new NextRequest("http://localhost:3001/api/v1/organizations", {
      method: "GET",
      headers: {
        cookie: `${ACCESS_COOKIE_NAME}=server-jwt-token`,
      },
    });
    const getRes = await proxyGet(getReq, {
      params: Promise.resolve({ path: ["organizations"] }),
    });
    expect(getRes.status).toBe(200);
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        href: "http://127.0.0.1:8001/api/v1/organizations",
      }),
      expect.objectContaining({
        method: "GET",
        headers: expect.objectContaining({
          Authorization: "Bearer server-jwt-token",
        }),
      }),
    );

    const disallowedPost = new NextRequest("http://localhost:3001/api/v1/admin/hack", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        origin: "http://localhost:3001",
      },
    });
    const disallowedRes = await proxyPost(disallowedPost, {
      params: Promise.resolve({ path: ["admin", "hack"] }),
    });
    expect(disallowedRes.status).toBe(404);
  });

  it("generates CSRF cookie on /auth/csrf when missing", async () => {
    const req = new NextRequest("http://localhost:3001/api/v1/auth/csrf", {
      method: "GET",
    });
    const res = await csrfRouteGet(req);
    expect(res.status).toBe(200);
    expect(res.cookies.get(CSRF_COOKIE_NAME)?.value).toBeTruthy();
    expect(res.cookies.get(CSRF_COOKIE_NAME)?.httpOnly).toBe(false);
  });

  it("hardens CSRF Origin/Referer checks against missing origins and spoofed forwarded headers", async () => {
    process.env.INDEX0_ALLOWED_ORIGINS = "https://app.index0.dev";
    delete process.env.INDEX0_TRUST_PROXY;

    // 1. Same-origin Origin header against configured origin
    const allowedOriginReq = new NextRequest("http://127.0.0.1:3001/api/v1/organizations", {
      method: "POST",
      headers: {
        origin: "https://app.index0.dev",
        "x-csrf-token": "tok",
        cookie: `${CSRF_COOKIE_NAME}=tok`,
      },
    });
    expect(validateCsrfRequest(allowedOriginReq)).toBeNull();

    // 2. Same-origin Referer when Origin is absent
    const refererOnlyReq = new NextRequest("http://127.0.0.1:3001/api/v1/organizations", {
      method: "POST",
      headers: {
        referer: "https://app.index0.dev/dashboard?tab=projects",
        "x-csrf-token": "tok",
        cookie: `${CSRF_COOKIE_NAME}=tok`,
      },
    });
    expect(validateCsrfRequest(refererOnlyReq)).toBeNull();

    // 3. Missing both Origin and Referer -> 403
    const missingOriginAndReferer = new NextRequest("http://127.0.0.1:3001/api/v1/organizations", {
      method: "POST",
      headers: {
        "x-csrf-token": "tok",
        cookie: `${CSRF_COOKIE_NAME}=tok`,
      },
    });
    expect(validateCsrfRequest(missingOriginAndReferer)?.status).toBe(403);

    // 4. Spoofed X-Forwarded-Host -> 403 (even when unset env fallback applies)
    delete process.env.INDEX0_ALLOWED_ORIGINS;
    delete process.env.APP_BASE_URL;
    delete process.env.PLAYWRIGHT_BASE_URL;

    const spoofedForwardedHost = new NextRequest("http://localhost:3001/api/v1/organizations", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        "x-forwarded-host": "evil.example",
        "x-forwarded-proto": "https",
        origin: "https://evil.example",
        "x-csrf-token": "tok",
        cookie: `${CSRF_COOKIE_NAME}=tok`,
      },
    });
    expect(validateCsrfRequest(spoofedForwardedHost)?.status).toBe(403);

    // 5. Spoofed X-Forwarded-Proto -> 403 when trust proxy is disabled
    const spoofedForwardedProto = new NextRequest("http://localhost:3001/api/v1/organizations", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        "x-forwarded-proto": "https",
        origin: "https://localhost:3001",
        "x-csrf-token": "tok",
        cookie: `${CSRF_COOKIE_NAME}=tok`,
      },
    });
    expect(validateCsrfRequest(spoofedForwardedProto)?.status).toBe(403);

    // 6. Explicit INDEX0_TRUST_PROXY=true allows matching forwarded origin when unconfigured
    process.env.INDEX0_TRUST_PROXY = "true";
    const trustedProxyReq = new NextRequest("http://127.0.0.1:3001/api/v1/organizations", {
      method: "POST",
      headers: {
        "x-forwarded-host": "app.index0.dev",
        "x-forwarded-proto": "https",
        origin: "https://app.index0.dev",
        "x-csrf-token": "tok",
        cookie: `${CSRF_COOKIE_NAME}=tok`,
      },
    });
    expect(validateCsrfRequest(trustedProxyReq)).toBeNull();
    delete process.env.INDEX0_TRUST_PROXY;

    // 7. Mutating auth and proxied handlers enforce hardened CSRF checks
    const badRegister = await registerRoutePost(
      new NextRequest("http://localhost:3001/api/v1/auth/register", {
        method: "POST",
        headers: {
          "x-forwarded-host": "evil.example",
          origin: "http://evil.example",
          "x-csrf-token": "tok",
          cookie: `${CSRF_COOKIE_NAME}=tok`,
        },
        body: JSON.stringify({ full_name: "A", email: "a@b.com", password: "Password!123" }),
      }),
    );
    expect(badRegister.status).toBe(403);

    const orgId = "11111111-1111-4111-8111-111111111111";
    const projectId = "22222222-2222-4222-8222-222222222222";
    const badPatch = await proxyPatch(
      new NextRequest(`http://localhost:3001/api/v1/organizations/${orgId}/projects/${projectId}`, {
        method: "PATCH",
        headers: {
          "x-forwarded-proto": "https",
          origin: "https://localhost:3001",
          "x-csrf-token": "tok",
          cookie: `${CSRF_COOKIE_NAME}=tok; ${ACCESS_COOKIE_NAME}=acc`,
        },
        body: JSON.stringify({ name: "Updated" }),
      }),
      { params: Promise.resolve({ path: ["organizations", orgId, "projects", projectId] }) },
    );
    expect(badPatch.status).toBe(403);

    const badDelete = await proxyDelete(
      new NextRequest(`http://localhost:3001/api/v1/organizations/${orgId}/projects/${projectId}`, {
        method: "DELETE",
        headers: {
          "x-csrf-token": "tok",
          cookie: `${CSRF_COOKIE_NAME}=tok; ${ACCESS_COOKIE_NAME}=acc`,
        },
      }),
      { params: Promise.resolve({ path: ["organizations", orgId, "projects", projectId] }) },
    );
    expect(badDelete.status).toBe(403);
  });

  it("rejects malformed or missing login tokens with 502 without leaking JWTs", async () => {
    for (const payload of [
      { refresh_token: "leaked-refresh-only", token_type: "bearer" },
      { access_token: "leaked-access-only", token_type: "bearer" },
      { access_token: "   ", refresh_token: "bad with spaces", token_type: "bearer" },
      { access_token: 12345, refresh_token: "valid-ref", token_type: "bearer" },
    ]) {
      vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );

      const req = new NextRequest("http://localhost:3001/api/v1/auth/login", {
        method: "POST",
        headers: {
          host: "localhost:3001",
          origin: "http://localhost:3001",
          "content-type": "application/json",
          "x-csrf-token": "csrf-123",
          cookie: `${CSRF_COOKIE_NAME}=csrf-123`,
        },
        body: JSON.stringify({
          email: "ada@index0.dev",
          password: "StrongPassword!123",
        }),
      });

      const res = await loginRoutePost(req);
      expect(res.status).toBe(502);
      const text = await res.text();
      expect(text).not.toContain("leaked-refresh-only");
      expect(text).not.toContain("leaked-access-only");
      expect(res.cookies.get(ACCESS_COOKIE_NAME)?.maxAge).toBe(0);
      expect(res.cookies.get(REFRESH_COOKIE_NAME)?.maxAge).toBe(0);
      expect(res.cookies.get(CSRF_COOKIE_NAME)?.value).toBeTruthy();
    }

    // Preserves normal invalid-credential 401 handling
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: { code: "unauthorized", message: "Invalid email or password." },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      ),
    );

    const invalidReq = new NextRequest("http://localhost:3001/api/v1/auth/login", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        origin: "http://localhost:3001",
        "content-type": "application/json",
        "x-csrf-token": "csrf-123",
        cookie: `${CSRF_COOKIE_NAME}=csrf-123`,
      },
      body: JSON.stringify({
        email: "ada@index0.dev",
        password: "WrongPassword!123",
      }),
    });
    const invalidRes = await loginRoutePost(invalidReq);
    expect(invalidRes.status).toBe(401);
  });

  it("clears cookies and returns non-204 when backend rejects logout revocation", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: { code: "unauthorized", message: "Invalid token." },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      ),
    );

    const req = new NextRequest("http://localhost:3001/api/v1/auth/logout", {
      method: "POST",
      headers: {
        host: "localhost:3001",
        origin: "http://localhost:3001",
        "x-csrf-token": "csrf-123",
        cookie: `${ACCESS_COOKIE_NAME}=acc; ${REFRESH_COOKIE_NAME}=ref; ${CSRF_COOKIE_NAME}=csrf-123`,
      },
    });

    const response = await logoutRoutePost(req);
    expect(response.status).toBe(401);
    expect(response.cookies.get(ACCESS_COOKIE_NAME)?.maxAge).toBe(0);
    expect(response.cookies.get(REFRESH_COOKIE_NAME)?.maxAge).toBe(0);
    expect(response.cookies.get(CSRF_COOKIE_NAME)?.maxAge).toBe(0);
  });
});
