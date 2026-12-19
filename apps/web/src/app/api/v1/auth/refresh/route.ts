import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import {
  clearAuthCookies,
  readAuthCookies,
  setAccessTokenCookie,
  setCsrfTokenCookie,
} from "@/lib/bff/cookies";
import { generateCsrfToken, validateCsrfRequest } from "@/lib/bff/csrf";
import {
  BackendUnavailableError,
  forwardToBackend,
  jsonErrorResponse,
  toProxyNextResponse,
} from "@/lib/bff/proxy";

interface BackendAccessToken {
  access_token?: string;
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  const csrfError = validateCsrfRequest(request);
  if (csrfError) {
    return csrfError;
  }

  const { refreshToken } = readAuthCookies(request);
  if (!refreshToken) {
    const unauthorized = jsonErrorResponse(
      401,
      "unauthorized",
      "Refresh token is missing.",
    );
    clearAuthCookies(unauthorized, request);
    setCsrfTokenCookie(unauthorized, request, generateCsrfToken());
    return unauthorized;
  }

  try {
    const refreshResult = await forwardToBackend<BackendAccessToken>({
      path: "/auth/refresh",
      method: "POST",
      body: { refresh_token: refreshToken },
    });

    if (refreshResult.status !== 200 || !refreshResult.data?.access_token) {
      const errorResponse = toProxyNextResponse(refreshResult);
      clearAuthCookies(errorResponse, request);
      setCsrfTokenCookie(errorResponse, request, generateCsrfToken());
      return errorResponse;
    }

    const response = NextResponse.json({ authenticated: true }, { status: 200 });
    setAccessTokenCookie(response, request, refreshResult.data.access_token);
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
