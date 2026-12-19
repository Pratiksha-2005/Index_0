import type { NextRequest } from "next/server";
import { readAuthCookies } from "@/lib/bff/cookies";
import {
  BackendUnavailableError,
  forwardToBackend,
  jsonErrorResponse,
  toProxyNextResponse,
} from "@/lib/bff/proxy";

export async function GET(request: NextRequest): Promise<Response> {
  const { accessToken } = readAuthCookies(request);
  if (!accessToken) {
    return jsonErrorResponse(401, "unauthorized", "Authentication required.");
  }

  try {
    const result = await forwardToBackend({
      path: "/auth/me",
      method: "GET",
      accessToken,
    });
    return toProxyNextResponse(result);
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
