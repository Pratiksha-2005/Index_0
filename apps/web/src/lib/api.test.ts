import {
  AxiosError,
  AxiosHeaders,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from "axios";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  DEFAULT_API_BASE_URL,
  apiClient,
  createApiClient,
  normalizeApiError,
  registerUnauthorizedHandler,
  resolveApiBaseUrl,
} from "@/lib/api";
import {
  CSRF_COOKIE_NAME,
  getCsrfTokenFromDocumentCookie,
} from "@/lib/auth-storage";

describe("api client", () => {
  beforeEach(() => {
    registerUnauthorizedHandler(null);
    document.cookie = `${CSRF_COOKIE_NAME}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    registerUnauthorizedHandler(null);
    document.cookie = `${CSRF_COOKIE_NAME}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`;
  });

  it("uses same-origin /api/v1 BFF baseURL with credentials enabled", () => {
    expect(resolveApiBaseUrl(undefined)).toBe(DEFAULT_API_BASE_URL);
    expect(resolveApiBaseUrl("   ")).toBe(DEFAULT_API_BASE_URL);
    expect(apiClient.defaults.baseURL).toBe("/api/v1");
    expect(apiClient.defaults.withCredentials).toBe(true);
  });

  it("normalizes trailing slashes from custom base URLs", () => {
    expect(resolveApiBaseUrl("https://api.index0.local/api/v1///")).toBe(
      "https://api.index0.local/api/v1",
    );

    const custom = createApiClient("http://localhost:9000/api/v1");
    expect(custom.defaults.baseURL).toBe("http://localhost:9000/api/v1");
  });

  it("attaches X-CSRF-Token only on unsafe HTTP methods without accessing localStorage", async () => {
    document.cookie = `${CSRF_COOKIE_NAME}=csrf-cookie-value; path=/`;
    const localStorageSpy = vi.spyOn(
      Object.getPrototypeOf(window.localStorage) as Storage,
      "getItem",
    );

    const capturedHeaders: Array<{ method?: string; csrf: unknown }> = [];
    const client = createApiClient("/api/v1");
    client.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
      capturedHeaders.push({
        method: config.method,
        csrf: AxiosHeaders.from(config.headers).get("X-CSRF-Token"),
      });
      return {
        data: { ok: true },
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      } satisfies AxiosResponse;
    };

    await client.get("/auth/session");
    await client.post("/organizations", { name: "Org", slug: "org-1" });

    expect(capturedHeaders).toEqual([
      { method: "get", csrf: undefined },
      { method: "post", csrf: "csrf-cookie-value" },
    ]);
    expect(localStorageSpy).not.toHaveBeenCalled();
  });

  it("fetches /auth/csrf automatically when CSRF cookie is absent before unsafe requests", async () => {
    const client = createApiClient("/api/v1");
    const calls: Array<{ url?: string; csrf: unknown }> = [];

    client.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
      if (config.url === "/auth/csrf") {
        document.cookie = `${CSRF_COOKIE_NAME}=bootstrapped-csrf; path=/`;
        calls.push({ url: config.url, csrf: undefined });
        return {
          data: { csrfReady: true },
          status: 200,
          statusText: "OK",
          headers: {},
          config,
        } satisfies AxiosResponse;
      }

      calls.push({
        url: config.url,
        csrf: AxiosHeaders.from(config.headers).get("X-CSRF-Token"),
      });
      return {
        data: { ok: true },
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      } satisfies AxiosResponse;
    };

    await client.post("/auth/login", { email: "a@b.com", password: "pw" });

    expect(calls).toEqual([
      { url: "/auth/csrf", csrf: undefined },
      { url: "/auth/login", csrf: "bootstrapped-csrf" },
    ]);
  });

  it("does not access document.cookie or localStorage during server-side rendering", async () => {
    vi.stubGlobal("document", undefined);
    expect(getCsrfTokenFromDocumentCookie()).toBeNull();

    let csrfHeader: unknown;
    const client = createApiClient("/api/v1");
    client.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
      csrfHeader = AxiosHeaders.from(config.headers).get("X-CSRF-Token");
      return {
        data: { ok: true },
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      } satisfies AxiosResponse;
    };

    await client.post("/auth/login", { email: "a@b.com", password: "pw" });
    expect(csrfHeader).toBeUndefined();
  });

  it("refreshes access session once on protected 401 and invokes unauthorizedHandler when refresh fails", async () => {
    const onUnauthorized = vi.fn();
    registerUnauthorizedHandler(onUnauthorized);
    document.cookie = `${CSRF_COOKIE_NAME}=csrf-123; path=/`;

    const client = createApiClient("/api/v1");
    let orgAttempts = 0;
    let shouldRefreshSucceed = true;

    client.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
      if (config.url === "/auth/refresh") {
        if (shouldRefreshSucceed) {
          return {
            data: { authenticated: true },
            status: 200,
            statusText: "OK",
            headers: {},
            config,
          } satisfies AxiosResponse;
        }
        throw new AxiosError("Unauthorized", "ERR_BAD_REQUEST", config, undefined, {
          status: 401,
          statusText: "Unauthorized",
          headers: {},
          config,
          data: { error: { code: "unauthorized", message: "Revoked." } },
        });
      }

      if (config.url === "/organizations") {
        orgAttempts += 1;
        if (orgAttempts === 1) {
          throw new AxiosError("Expired", "ERR_BAD_REQUEST", config, undefined, {
            status: 401,
            statusText: "Unauthorized",
            headers: {},
            config,
            data: { error: { code: "unauthorized", message: "Expired." } },
          });
        }
        return {
          data: [{ id: "org-1" }],
          status: 200,
          statusText: "OK",
          headers: {},
          config,
        } satisfies AxiosResponse;
      }

      throw new AxiosError("Unauthorized", "ERR_BAD_REQUEST", config, undefined, {
        status: 401,
        statusText: "Unauthorized",
        headers: {},
        config,
        data: { error: { code: "unauthorized", message: "Bad credentials." } },
      });
    };

    // Protected 401 refreshes and retries once cleanly.
    const res = await client.get("/organizations");
    expect(res.status).toBe(200);
    expect(res.data).toEqual([{ id: "org-1" }]);
    expect(onUnauthorized).not.toHaveBeenCalled();

    // Credential endpoints never trigger refresh or unauthorizedHandler.
    await expect(
      client.post("/auth/login", { email: "a@b.com", password: "wrong" }),
    ).rejects.toBeInstanceOf(AxiosError);
    expect(onUnauthorized).not.toHaveBeenCalled();

    // Failed refresh invokes unauthorizedHandler cleanly.
    orgAttempts = 0;
    shouldRefreshSucceed = false;
    await expect(client.get("/organizations")).rejects.toBeInstanceOf(AxiosError);
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it("normalizes backend INDEX0Error, FastAPI 422 details, 5xx, and unknown errors safely", () => {
    const axiosErr = new AxiosError(
      "Request failed with status code 403",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 403,
        statusText: "Forbidden",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: {
          error: {
            code: "forbidden",
            message: "You are not a member of this organization.",
          },
        },
      },
    );

    expect(normalizeApiError(axiosErr)).toEqual({
      status: 403,
      code: "forbidden",
      message: "You are not a member of this organization.",
      isNetworkError: false,
    });

    const validationErr = new AxiosError(
      "Unprocessable Entity",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 422,
        statusText: "Unprocessable Entity",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: {
          detail: [
            {
              loc: ["body", "password"],
              msg: "Value error, Password must not exceed 72 bytes.",
              type: "value_error",
            },
          ],
        },
      },
    );

    expect(normalizeApiError(validationErr)).toEqual({
      status: 422,
      code: "validation_error",
      message: "Password must not exceed 72 bytes.",
      isNetworkError: false,
    });

    const serverErr = new AxiosError(
      "Internal Server Error with stack details",
      "ERR_BAD_RESPONSE",
      undefined,
      undefined,
      {
        status: 500,
        statusText: "Internal Server Error",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: { detail: "raw traceback should stay hidden" },
      },
    );

    expect(normalizeApiError(serverErr)).toEqual({
      status: 500,
      code: "http_500",
      message: "The server encountered an error. Please try again later.",
      isNetworkError: false,
    });

    expect(normalizeApiError(new Error("Boom"))).toEqual({
      status: null,
      code: "unexpected_error",
      message: "Boom",
      isNetworkError: false,
    });

    expect(normalizeApiError("raw string")).toEqual({
      status: null,
      code: "unknown_error",
      message: "An unknown error occurred.",
      isNetworkError: false,
    });
  });
});
