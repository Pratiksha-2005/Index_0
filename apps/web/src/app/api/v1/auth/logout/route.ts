import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import { clearAuthCookies, readAuthCookies } from "@/lib/bff/cookies";
import { validateCsrfRequest } from "@/lib/bff/csrf";
import {
  BackendUnavailableError,
  forwardToBackend,
  jsonErrorResponse,
} from "@/lib/bff/proxy";

export async function POST(request: NextRequest): Promise<NextResponse> {
  const csrfError = validateCsrfRequest(request);
  if (csrfError) {
    return csrfError;
  }

  const { accessToken, refreshToken } = readAuthCookies(request);
  let revocationStatus: number | null = null;

  if (refreshToken) {
    try {
      const result = await forwardToBackend({
        path: "/auth/logout",
        method: "POST",
        accessToken,
        body: { refresh_token: refreshToken },
      });
      revocationStatus = result.status;
    } catch (err) {
      const status = err instanceof BackendUnavailableError ? 503 : 500;
      const failure = jsonErrorResponse(
        status,
        "service_unavailable",
        "Local session cleared; backend revocation could not be confirmed.",
      );
      clearAuthCookies(failure, request);
      return failure;
    }
  }

  if (revocationStatus !== null && (revocationStatus < 200 || revocationStatus >= 300)) {
    const code =
      revocationStatus >= 500 ? "service_unavailable" : "revocation_unconfirmed";
    const failure = jsonErrorResponse(
      revocationStatus,
      code,
      "Local session cleared; backend revocation could not be confirmed.",
    );
    clearAuthCookies(failure, request);
    return failure;
  }

  const response = new NextResponse(null, { status: 204 });
  clearAuthCookies(response, request);
  return response;
}
