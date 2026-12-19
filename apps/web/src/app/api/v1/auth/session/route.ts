import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import {
  clearAuthCookies,
  readAuthCookies,
  setAccessTokenCookie,
  setCsrfTokenCookie,
} from "@/lib/bff/cookies";
import { generateCsrfToken } from "@/lib/bff/csrf";
import {
  BackendUnavailableError,
  forwardToBackend,
} from "@/lib/bff/proxy";

interface BackendAccessToken {
  access_token?: string;
}

export async function GET(request: NextRequest): Promise<NextResponse> {
  const cookies = readAuthCookies(request);
  const csrfToken = cookies.csrfToken || generateCsrfToken();

  const finishUnauthenticated = (clearTokens: boolean): NextResponse => {
    const response = NextResponse.json(
      { authenticated: false, user: null },
      { status: 200 },
    );
    if (clearTokens) {
      clearAuthCookies(response, request);
    }
    setCsrfTokenCookie(response, request, csrfToken);
    return response;
  };

  if (!cookies.accessToken && !cookies.refreshToken) {
    return finishUnauthenticated(false);
  }

  try {
    let activeAccessToken = cookies.accessToken;

    if (activeAccessToken) {
      const meResult = await forwardToBackend({
        path: "/auth/me",
        method: "GET",
        accessToken: activeAccessToken,
      });

      if (meResult.status === 200 && meResult.data) {
        const response = NextResponse.json(
          { authenticated: true, user: meResult.data },
          { status: 200 },
        );
        setCsrfTokenCookie(response, request, csrfToken);
        return response;
      }

      if (meResult.status !== 401) {
        return finishUnauthenticated(false);
      }
      activeAccessToken = undefined;
    }

    if (!activeAccessToken && cookies.refreshToken) {
      const refreshResult = await forwardToBackend<BackendAccessToken>({
        path: "/auth/refresh",
        method: "POST",
        body: { refresh_token: cookies.refreshToken },
      });

      if (refreshResult.status === 200 && refreshResult.data?.access_token) {
        const refreshedAccessToken = refreshResult.data.access_token;
        const meAfterRefresh = await forwardToBackend({
          path: "/auth/me",
          method: "GET",
          accessToken: refreshedAccessToken,
        });

        if (meAfterRefresh.status === 200 && meAfterRefresh.data) {
          const response = NextResponse.json(
            { authenticated: true, user: meAfterRefresh.data },
            { status: 200 },
          );
          setAccessTokenCookie(response, request, refreshedAccessToken);
          setCsrfTokenCookie(response, request, csrfToken);
          return response;
        }
      }
    }

    return finishUnauthenticated(true);
  } catch (err) {
    if (err instanceof BackendUnavailableError) {
      return finishUnauthenticated(false);
    }
    return finishUnauthenticated(false);
  }
}
