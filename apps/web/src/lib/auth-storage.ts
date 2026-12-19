export const CSRF_COOKIE_NAME = "index0_csrf_token";

export function getCsrfTokenFromDocumentCookie(): string | null {
  if (typeof document === "undefined") {
    return null;
  }

  try {
    const rawCookie = document.cookie;
    if (!rawCookie) {
      return null;
    }

    const pairs = rawCookie.split(";");
    for (const pair of pairs) {
      const separatorIdx = pair.indexOf("=");
      if (separatorIdx === -1) {
        continue;
      }
      const name = pair.slice(0, separatorIdx).trim();
      if (name === CSRF_COOKIE_NAME) {
        const value = decodeURIComponent(pair.slice(separatorIdx + 1).trim());
        return value || null;
      }
    }
    return null;
  } catch {
    return null;
  }
}
