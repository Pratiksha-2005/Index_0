import axios, {
  AxiosHeaders,
  type AxiosInstance,
  type InternalAxiosRequestConfig,
} from "axios";
import { getCsrfTokenFromDocumentCookie } from "@/lib/auth-storage";

export const DEFAULT_API_BASE_URL = "/api/v1";

export interface ApiErrorDetail {
  code: string;
  message: string;
}

export interface FastApiValidationItem {
  loc?: unknown;
  msg?: string;
  type?: string;
}

export interface ApiErrorResponse {
  error?: ApiErrorDetail;
  detail?: string | FastApiValidationItem[] | unknown;
}

export interface NormalizedApiError {
  status: number | null;
  code: string;
  message: string;
  isNetworkError: boolean;
}

export type CsrfTokenProvider = () => string | null;
export type UnauthorizedHandler = () => void;

interface RetriableAxiosConfig extends InternalAxiosRequestConfig {
  _authRetried?: boolean;
}

let unauthorizedHandler: UnauthorizedHandler | null = null;

const UNSAFE_HTTP_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const AUTH_NON_REFRESHABLE_ENDPOINTS = [
  "/auth/login",
  "/auth/register",
  "/auth/logout",
  "/auth/refresh",
  "/auth/session",
  "/auth/csrf",
];

export function registerUnauthorizedHandler(
  handler: UnauthorizedHandler | null,
): () => void {
  unauthorizedHandler = handler;
  return () => {
    if (unauthorizedHandler === handler) {
      unauthorizedHandler = null;
    }
  };
}

export function resolveApiBaseUrl(rawBaseUrl?: string): string {
  const candidate = rawBaseUrl?.trim();
  if (!candidate) {
    return DEFAULT_API_BASE_URL;
  }
  return candidate.replace(/\/+$/, "");
}

function isNonRefreshableAuthRequest(url?: string): boolean {
  if (!url) {
    return false;
  }
  return AUTH_NON_REFRESHABLE_ENDPOINTS.some(
    (endpoint) => url === endpoint || url.endsWith(endpoint),
  );
}

function formatValidationDetail(detail: unknown): string | null {
  if (typeof detail === "string" && detail.trim()) {
    return detail.trim();
  }
  if (!Array.isArray(detail) || detail.length === 0) {
    return null;
  }
  const first = detail[0] as FastApiValidationItem | undefined;
  if (first && typeof first.msg === "string" && first.msg.trim()) {
    return first.msg.trim().replace(/^Value error,\s*/i, "");
  }
  return "Please verify the submitted fields and try again.";
}

export function createApiClient(
  baseUrl: string = DEFAULT_API_BASE_URL,
  csrfProvider: CsrfTokenProvider = getCsrfTokenFromDocumentCookie,
): AxiosInstance {
  const instance = axios.create({
    baseURL: resolveApiBaseUrl(baseUrl),
    withCredentials: true,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
  });

  let pendingCsrfPromise: Promise<string | null> | null = null;
  let pendingRefreshPromise: Promise<boolean> | null = null;

  async function ensureCsrfToken(): Promise<string | null> {
    const existing = csrfProvider();
    if (existing) {
      return existing;
    }
    if (typeof document === "undefined") {
      return null;
    }

    if (!pendingCsrfPromise) {
      pendingCsrfPromise = instance
        .get("/auth/csrf")
        .then(() => csrfProvider())
        .catch(() => null)
        .finally(() => {
          pendingCsrfPromise = null;
        });
    }
    return pendingCsrfPromise;
  }

  async function attemptSessionRefresh(): Promise<boolean> {
    if (!pendingRefreshPromise) {
      pendingRefreshPromise = instance
        .post("/auth/refresh")
        .then((res) => res.status === 200)
        .catch(() => false)
        .finally(() => {
          pendingRefreshPromise = null;
        });
    }
    return pendingRefreshPromise;
  }

  instance.interceptors.request.use(async (config) => {
    const method = (config.method ?? "get").toUpperCase();
    if (!UNSAFE_HTTP_METHODS.has(method)) {
      return config;
    }

    const headers = AxiosHeaders.from(config.headers);
    if (!headers.has("X-CSRF-Token")) {
      const csrfToken = await ensureCsrfToken();
      if (csrfToken) {
        headers.set("X-CSRF-Token", csrfToken);
      }
    }
    config.headers = headers;
    return config;
  });

  instance.interceptors.response.use(
    (response) => response,
    async (error: unknown) => {
      if (!axios.isAxiosError(error)) {
        return Promise.reject(error);
      }

      const config = error.config as RetriableAxiosConfig | undefined;
      if (
        error.response?.status === 401 &&
        config &&
        !config._authRetried &&
        !isNonRefreshableAuthRequest(config.url)
      ) {
        config._authRetried = true;
        const refreshed = await attemptSessionRefresh();
        if (refreshed) {
          return instance.request(config);
        }
        unauthorizedHandler?.();
      }

      return Promise.reject(error);
    },
  );

  return instance;
}

export const apiClient: AxiosInstance = createApiClient();

export function normalizeApiError(error: unknown): NormalizedApiError {
  if (axios.isAxiosError<ApiErrorResponse>(error)) {
    const status = error.response?.status ?? null;
    const payload = error.response?.data;

    if (payload?.error?.code && payload.error.message) {
      return {
        status,
        code: payload.error.code,
        message: payload.error.message,
        isNetworkError: status === null,
      };
    }

    if (status === 422) {
      const validationMessage = formatValidationDetail(payload?.detail);
      if (validationMessage) {
        return {
          status,
          code: "validation_error",
          message: validationMessage,
          isNetworkError: false,
        };
      }
    }

    if (status !== null && status >= 500) {
      return {
        status,
        code: `http_${status}`,
        message: "The server encountered an error. Please try again later.",
        isNetworkError: false,
      };
    }

    if (status === null) {
      return {
        status: null,
        code: "network_error",
        message: "Unable to reach the server. Please check your connection and try again.",
        isNetworkError: true,
      };
    }

    return {
      status,
      code: `http_${status}`,
      message: error.message || "Request failed.",
      isNetworkError: false,
    };
  }

  if (error instanceof Error) {
    return {
      status: null,
      code: "unexpected_error",
      message: error.message || "An unexpected error occurred.",
      isNetworkError: false,
    };
  }

  return {
    status: null,
    code: "unknown_error",
    message: "An unknown error occurred.",
    isNetworkError: false,
  };
}
