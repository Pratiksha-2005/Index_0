import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import {
  clearAuthCookies,
  setAccessTokenCookie,
  setCsrfTokenCookie,
  setRefreshTokenCookie,
} from "@/lib/bff/cookies";
import { generateCsrfToken, validateCsrfRequest } from "@/lib/bff/csrf";
import {
  BackendUnavailableError,
  forwardToBackend,
  jsonErrorResponse,
  readJsonBody,
  toProxyNextResponse,
} from "@/lib/bff/proxy";

interface BackendTokenPair {
  access_token?: unknown;
  refresh_token?: unknown;
  token_type?: unknown;
}

function isNonEmptyTokenString(value: unknown): value is string {
  return typeof value === "string" && value.length > 0 && !/\s/.test(value);
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  const csrfError = validateCsrfRequest(request);
  if (csrfError) {
    return csrfError;
  }

  const parsed = await readJsonBody(request);
  if (!parsed.ok) {
    return jsonErrorResponse(400, "invalid_json", "Invalid JSON payload.");
  }

  try {
    const loginResult = await forwardToBackend<BackendTokenPair>({
      path: "/auth/login",
      method: "POST",
      body: parsed.data,
    });

    if (loginResult.status !== 200) {
      const errorResponse = toProxyNextResponse(loginResult);
      clearAuthCookies(errorResponse, request);
      // Preserve a fresh CSRF cookie so subsequent login retries succeed cleanly.
      setCsrfTokenCookie(errorResponse, request, generateCsrfToken());
      return errorResponse;
    }

    const accessToken = loginResult.data?.access_token;
    const refreshToken = loginResult.data?.refresh_token;
    if (
      !isNonEmptyTokenString(accessToken) ||
      !isNonEmptyTokenString(refreshToken)
    ) {
      const badGateway = jsonErrorResponse(
        502,
        "bad_gateway",
        "Authentication service returned an invalid token payload.",
      );
      clearAuthCookies(badGateway, request);
      setCsrfTokenCookie(badGateway, request, generateCsrfToken());
      return badGateway;
    }

    const meResult = await forwardToBackend({
      path: "/auth/me",
      method: "GET",
      accessToken,
    });

    if (meResult.status !== 200 || !meResult.data) {
      const failure = toProxyNextResponse(meResult);
      clearAuthCookies(failure, request);
      setCsrfTokenCookie(failure, request, generateCsrfToken());
      return failure;
    }

    const response = NextResponse.json(
      {
        authenticated: true,
        user: meResult.data,
      },
      { status: 200 },
    );
    setAccessTokenCookie(response, request, accessToken);
    setRefreshTokenCookie(response, request, refreshToken);
    setCsrfTokenCookie(response, request, generateCsrfToken());
    return response;
  } catch (err) {
    if (err instanceof BackendUnavailableError) {
      return jsonErrorResponse(
        503,
        "service_unavailable",
        "Authentication service temporarily unavailable.",
      );
    }
    return jsonErrorResponse(
      500,
      "internal_error",
      "An unexpected error occurred.",
    );
  }
}
