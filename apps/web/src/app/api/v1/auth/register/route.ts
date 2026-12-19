import type { NextRequest } from "next/server";
import { validateCsrfRequest } from "@/lib/bff/csrf";
import {
  BackendUnavailableError,
  forwardToBackend,
  jsonErrorResponse,
  readJsonBody,
  toProxyNextResponse,
} from "@/lib/bff/proxy";

export async function POST(request: NextRequest): Promise<Response> {
  const csrfError = validateCsrfRequest(request);
  if (csrfError) {
    return csrfError;
  }

  const parsed = await readJsonBody(request);
  if (!parsed.ok) {
    return jsonErrorResponse(400, "invalid_json", "Invalid JSON payload.");
  }

  try {
    const result = await forwardToBackend({
      path: "/auth/register",
      method: "POST",
      body: parsed.data,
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
