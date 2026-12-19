import { randomBytes, timingSafeEqual } from "crypto";
import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import { CSRF_COOKIE_NAME } from "@/lib/bff/cookies";

export const CSRF_HEADER_NAME = "x-csrf-token";
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function generateCsrfToken(): string {
  return randomBytes(32).toString("hex");
}

const LOOPBACK_HOSTNAMES = new Set(["localhost", "127.0.0.1", "[::1]", "::1"]);

function parseSingleOrigin(rawValue: string): string | null {
  const trimmed = rawValue.trim();
  if (!trimmed || trimmed === "*") {
    return null;
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    return parsed.origin.toLowerCase();
  } catch {
    return null;
  }
}

function getConfiguredOriginAllowlist(): Set<string> | null {
  const rawAllowlist = process.env.INDEX0_ALLOWED_ORIGINS?.trim();
  if (rawAllowlist) {
    const origins = new Set<string>();
    for (const candidate of rawAllowlist.split(",")) {
      const origin = parseSingleOrigin(candidate);
      if (origin) {
        origins.add(origin);
      }
    }
    return origins;
  }

  const rawAppBaseUrl = process.env.APP_BASE_URL?.trim();
  if (rawAppBaseUrl) {
    const origin = parseSingleOrigin(rawAppBaseUrl);
    return origin ? new Set([origin]) : new Set();
  }

  const rawPlaywrightUrl = process.env.PLAYWRIGHT_BASE_URL?.trim();
  if (rawPlaywrightUrl) {
    const origin = parseSingleOrigin(rawPlaywrightUrl);
    return origin ? new Set([origin]) : new Set();
  }

  return null;
}

function getAllowedOrigins(request: NextRequest): Set<string> {
  const configured = getConfiguredOriginAllowlist();
  if (configured !== null) {
    return configured;
  }

  const trustProxy =
    process.env.INDEX0_TRUST_PROXY?.trim().toLowerCase() === "true";

  if (trustProxy) {
    const forwardedHost = request.headers
      .get("x-forwarded-host")
      ?.split(",")[0]
      ?.trim();
    const host = forwardedHost || request.headers.get("host")?.trim();
    const forwardedProto = request.headers
      .get("x-forwarded-proto")
      ?.split(",")[0]
      ?.trim()
      .toLowerCase();

    const proto =
      forwardedProto ||
      (new URL(request.url).protocol === "https:" ? "https" : "http");

    if (host && (proto === "http" || proto === "https")) {
      const proxiedOrigin = parseSingleOrigin(`${proto}://${host}`);
      if (proxiedOrigin) {
        return new Set([proxiedOrigin]);
      }
    }
  }

  try {
    const requestUrl = new URL(request.url);
    if (requestUrl.protocol !== "http:" && requestUrl.protocol !== "https:") {
      return new Set();
    }
    const hostname = requestUrl.hostname.toLowerCase();
    if (
      process.env.NODE_ENV === "production" &&
      !LOOPBACK_HOSTNAMES.has(hostname)
    ) {
      return new Set();
    }
    return new Set([requestUrl.origin.toLowerCase()]);
  } catch {
    return new Set();
  }
}

export function hasTrustedOriginOrReferer(request: NextRequest): boolean {
  const allowedOrigins = getAllowedOrigins(request);
  if (allowedOrigins.size === 0) {
    return false;
  }

  const originHeader = request.headers.get("origin")?.trim();
  if (originHeader) {
    const parsedOrigin = parseSingleOrigin(originHeader);
    return parsedOrigin !== null && allowedOrigins.has(parsedOrigin);
  }

  const refererHeader = request.headers.get("referer")?.trim();
  if (refererHeader) {
    const parsedRefererOrigin = parseSingleOrigin(refererHeader);
    return (
      parsedRefererOrigin !== null && allowedOrigins.has(parsedRefererOrigin)
    );
  }

  return false;
}

export function hasValidCsrfToken(request: NextRequest): boolean {
  const cookieToken = request.cookies.get(CSRF_COOKIE_NAME)?.value?.trim();
  const headerToken = request.headers.get(CSRF_HEADER_NAME)?.trim();

  if (!cookieToken || !headerToken) {
    return false;
  }

  const cookieBuf = Buffer.from(cookieToken, "utf8");
  const headerBuf = Buffer.from(headerToken, "utf8");
  if (cookieBuf.length === 0 || cookieBuf.length !== headerBuf.length) {
    return false;
  }

  return timingSafeEqual(cookieBuf, headerBuf);
}

export function validateCsrfRequest(request: NextRequest): NextResponse | null {
  if (!UNSAFE_METHODS.has(request.method.toUpperCase())) {
    return null;
  }

  if (!hasTrustedOriginOrReferer(request)) {
    return NextResponse.json(
      {
        error: {
          code: "csrf_origin_mismatch",
          message: "Cross-origin request rejected.",
        },
      },
      { status: 403 },
    );
  }

  if (!hasValidCsrfToken(request)) {
    return NextResponse.json(
      {
        error: {
          code: "csrf_invalid",
          message: "Invalid or missing CSRF token.",
        },
      },
      { status: 403 },
    );
  }

  return null;
}
