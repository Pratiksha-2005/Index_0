import type { NextRequest } from "next/server";
import { readAuthCookies } from "@/lib/bff/cookies";
import { validateCsrfRequest } from "@/lib/bff/csrf";
import {
  BackendUnavailableError,
  forwardToBackend,
  isAllowedProxyPath,
  jsonErrorResponse,
  readJsonBody,
  toProxyNextResponse,
} from "@/lib/bff/proxy";

type RouteContext = {
  params: Promise<{ path: string[] }>;
};

async function handleProxyRequest(
  request: NextRequest,
  context: RouteContext,
): Promise<Response> {
  const { path } = await context.params;
  if (!isAllowedProxyPath(path, request.method)) {
    return jsonErrorResponse(404, "not_found", "Requested endpoint not found.");
  }

  const csrfError = validateCsrfRequest(request);
  if (csrfError) {
    return csrfError;
  }

  const { accessToken } = readAuthCookies(request);
  if (!accessToken) {
    return jsonErrorResponse(401, "unauthorized", "Authentication required.");
  }

  let body: unknown;
  if (request.method === "POST" || request.method === "PATCH") {
    const parsed = await readJsonBody(request);
    if (!parsed.ok) {
      return jsonErrorResponse(400, "invalid_json", "Invalid JSON payload.");
    }
    body = parsed.data;
  }

  try {
    const result = await forwardToBackend({
      path: `/${path.join("/")}`,
      method: request.method,
      accessToken,
      body,
    });
    return toProxyNextResponse(result);
  } catch (err) {
    if (err instanceof BackendUnavailableError) {
      return jsonErrorResponse(
        503,
        "service_unavailable",
        "API service temporarily unavailable.",
      );
    }
    return jsonErrorResponse(
      500,
      "internal_error",
      "An unexpected error occurred.",
    );
  }
}

export async function GET(
  request: NextRequest,
  context: RouteContext,
): Promise<Response> {
  return handleProxyRequest(request, context);
}

export async function POST(
  request: NextRequest,
  context: RouteContext,
): Promise<Response> {
  return handleProxyRequest(request, context);
}

export async function PATCH(
  request: NextRequest,
  context: RouteContext,
): Promise<Response> {
  return handleProxyRequest(request, context);
}

export async function DELETE(
  request: NextRequest,
  context: RouteContext,
): Promise<Response> {
  return handleProxyRequest(request, context);
}
