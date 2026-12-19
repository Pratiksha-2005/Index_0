import { NextResponse } from "next/server";

export const DEFAULT_BACKEND_API_URL = "http://localhost:8000/api/v1";

const UUID_PATTERN = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

const ALLOWED_PROXY_ROUTES: ReadonlyArray<{
  pattern: RegExp;
  methods: ReadonlySet<string>;
}> = [
  {
    pattern: /^organizations$/,
    methods: new Set(["GET", "POST"]),
  },
  {
    pattern: new RegExp(`^organizations/${UUID_PATTERN}$`),
    methods: new Set(["GET", "PATCH"]),
  },
  {
    pattern: new RegExp(`^organizations/${UUID_PATTERN}/members$`),
    methods: new Set(["GET", "POST"]),
  },
  {
    pattern: new RegExp(
      `^organizations/${UUID_PATTERN}/members/${UUID_PATTERN}$`,
    ),
    methods: new Set(["PATCH", "DELETE"]),
  },
  {
    pattern: new RegExp(`^organizations/${UUID_PATTERN}/projects$`),
    methods: new Set(["GET", "POST"]),
  },
  {
    pattern: new RegExp(
      `^organizations/${UUID_PATTERN}/projects/${UUID_PATTERN}$`,
    ),
    methods: new Set(["GET", "PATCH", "DELETE"]),
  },
];

export interface BackendApiResponse<T = unknown> {
  status: number;
  data: T | null;
}

export function resolveBackendApiBaseUrl(): URL {
  const raw =
    process.env.INDEX0_BACKEND_API_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_BASE_URL?.trim() ||
    DEFAULT_BACKEND_API_URL;
  const normalized = raw.replace(/\/+$/, "");
  const parsed = new URL(normalized);
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("Invalid backend API URL protocol.");
  }
  return parsed;
}

export function isAllowedProxyPath(
  pathSegments: string[],
  method: string,
): boolean {
  if (pathSegments.length === 0) {
    return false;
  }

  for (const segment of pathSegments) {
    if (
      !segment ||
      segment === "." ||
      segment === ".." ||
      segment.includes("/") ||
      segment.includes("\\") ||
      segment.includes("?") ||
      segment.includes("#")
    ) {
      return false;
    }
  }

  const joinedPath = pathSegments.join("/");
  const upperMethod = method.toUpperCase();
  return ALLOWED_PROXY_ROUTES.some(
    (rule) => rule.pattern.test(joinedPath) && rule.methods.has(upperMethod),
  );
}

export function buildBackendTargetUrl(relativePath: string): URL {
  const base = resolveBackendApiBaseUrl();
  const cleanRelative = relativePath.replace(/^\/+/, "");
  const basePath = base.pathname.replace(/\/+$/, "");
  const target = new URL(`${base.origin}${basePath}/${cleanRelative}`);

  if (target.origin !== base.origin || !target.pathname.startsWith(`${basePath}/`)) {
    throw new Error("Resolved backend URL escaped configured origin.");
  }

  return target;
}

export class BackendUnavailableError extends Error {
  constructor() {
    super("Backend service is unavailable.");
  }
}

export async function forwardToBackend<T = unknown>(options: {
  path: string;
  method: string;
  accessToken?: string;
  body?: unknown;
}): Promise<BackendApiResponse<T>> {
  const targetUrl = buildBackendTargetUrl(options.path);
  const headers: Record<string, string> = {
    Accept: "application/json",
  };

  if (options.accessToken) {
    headers.Authorization = `Bearer ${options.accessToken}`;
  }

  let encodedBody: string | undefined;
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    encodedBody = JSON.stringify(options.body);
  }

  let response: Response;
  try {
    response = await fetch(targetUrl, {
      method: options.method.toUpperCase(),
      headers,
      body: encodedBody,
      cache: "no-store",
    });
  } catch {
    throw new BackendUnavailableError();
  }

  if (response.status === 204) {
    return { status: 204, data: null };
  }

  const text = await response.text();
  if (!text) {
    return { status: response.status, data: null };
  }

  try {
    return {
      status: response.status,
      data: JSON.parse(text) as T,
    };
  } catch {
    return { status: response.status, data: null };
  }
}

export async function readJsonBody(
  request: Request,
): Promise<{ ok: true; data: unknown } | { ok: false }> {
  try {
    const data: unknown = await request.json();
    return { ok: true, data };
  } catch {
    return { ok: false };
  }
}

export function jsonErrorResponse(
  status: number,
  code: string,
  message: string,
): NextResponse {
  return NextResponse.json(
    {
      error: {
        code,
        message,
      },
    },
    { status },
  );
}

export function toProxyNextResponse(result: BackendApiResponse): NextResponse {
  if (result.status === 204) {
    return new NextResponse(null, { status: 204 });
  }
  return NextResponse.json(result.data ?? {}, { status: result.status });
}
