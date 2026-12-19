import type { NextRequest, NextResponse } from "next/server";

export const ACCESS_COOKIE_NAME = "index0_access_token";
export const REFRESH_COOKIE_NAME = "index0_refresh_token";
export const CSRF_COOKIE_NAME = "index0_csrf_token";

export const DEFAULT_ACCESS_MAX_AGE_SECONDS = 30 * 60;
export const DEFAULT_REFRESH_MAX_AGE_SECONDS = 7 * 24 * 60 * 60;

export interface AuthCookieTokens {
  accessToken?: string;
  refreshToken?: string;
  csrfToken?: string;
}

function parsePositiveIntEnv(rawValue: string | undefined, fallback: number): number {
  const parsed = Number.parseInt(rawValue ?? "", 10);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return fallback;
  }
  return parsed;
}

export function getAccessCookieMaxAge(): number {
  const minutes = parsePositiveIntEnv(
    process.env.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
    30,
  );
  return minutes * 60;
}

export function getRefreshCookieMaxAge(): number {
  const days = parsePositiveIntEnv(process.env.JWT_REFRESH_TOKEN_EXPIRE_DAYS, 7);
  return days * 24 * 60 * 60;
}

export function shouldUseSecureCookies(request: Request): boolean {
  const explicit = process.env.INDEX0_COOKIE_SECURE?.trim().toLowerCase();
  if (explicit === "true") {
    return true;
  }
  if (explicit === "false") {
    return false;
  }

  const forwardedProto = request.headers
    .get("x-forwarded-proto")
    ?.split(",")[0]
    ?.trim()
    .toLowerCase();
  if (forwardedProto) {
    return forwardedProto === "https";
  }

  try {
    return new URL(request.url).protocol === "https:";
  } catch {
    return false;
  }
}

export function setAccessTokenCookie(
  response: NextResponse,
  request: Request,
  accessToken: string,
): void {
  response.cookies.set(ACCESS_COOKIE_NAME, accessToken, {
    httpOnly: true,
    secure: shouldUseSecureCookies(request),
    sameSite: "lax",
    path: "/",
    maxAge: getAccessCookieMaxAge(),
  });
}

export function setRefreshTokenCookie(
  response: NextResponse,
  request: Request,
  refreshToken: string,
): void {
  response.cookies.set(REFRESH_COOKIE_NAME, refreshToken, {
    httpOnly: true,
    secure: shouldUseSecureCookies(request),
    sameSite: "lax",
    path: "/api/v1/auth",
    maxAge: getRefreshCookieMaxAge(),
  });
}

export function setCsrfTokenCookie(
  response: NextResponse,
  request: Request,
  csrfToken: string,
): void {
  response.cookies.set(CSRF_COOKIE_NAME, csrfToken, {
    httpOnly: false,
    secure: shouldUseSecureCookies(request),
    sameSite: "lax",
    path: "/",
    maxAge: getRefreshCookieMaxAge(),
  });
}

export function clearAuthCookies(
  response: NextResponse,
  request: Request,
): void {
  const secure = shouldUseSecureCookies(request);
  response.cookies.set(ACCESS_COOKIE_NAME, "", {
    httpOnly: true,
    secure,
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
  response.cookies.set(REFRESH_COOKIE_NAME, "", {
    httpOnly: true,
    secure,
    sameSite: "lax",
    path: "/api/v1/auth",
    maxAge: 0,
  });
  response.cookies.set(CSRF_COOKIE_NAME, "", {
    httpOnly: false,
    secure,
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
}

export function readAuthCookies(request: NextRequest): AuthCookieTokens {
  return {
    accessToken: request.cookies.get(ACCESS_COOKIE_NAME)?.value?.trim() || undefined,
    refreshToken: request.cookies.get(REFRESH_COOKIE_NAME)?.value?.trim() || undefined,
    csrfToken: request.cookies.get(CSRF_COOKIE_NAME)?.value?.trim() || undefined,
  };
}
