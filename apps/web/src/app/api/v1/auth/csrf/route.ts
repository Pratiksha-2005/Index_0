import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import {
  readAuthCookies,
  setCsrfTokenCookie,
} from "@/lib/bff/cookies";
import { generateCsrfToken } from "@/lib/bff/csrf";

export async function GET(request: NextRequest): Promise<NextResponse> {
  const existing = readAuthCookies(request).csrfToken;
  const csrfToken = existing || generateCsrfToken();

  const response = NextResponse.json({ csrfReady: true }, { status: 200 });
  if (!existing) {
    setCsrfTokenCookie(response, request, csrfToken);
  }
  return response;
}
