"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/context/auth-context";
import { sanitizeRedirectPath } from "@/lib/auth";

const PUBLIC_AUTH_ROUTES = new Set(["/login", "/register"]);

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { status, isLoggingOut } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const redirectedToRef = useRef<string | null>(null);

  useEffect(() => {
    if (status === "authenticated") {
      redirectedToRef.current = null;
      return;
    }

    if (status !== "unauthenticated") {
      return;
    }

    const currentPath = pathname || "/";
    if (PUBLIC_AUTH_ROUTES.has(currentPath)) {
      return;
    }

    const search =
      typeof window !== "undefined" ? window.location.search : "";
    const fullTarget = `${currentPath}${search}`;
    const safeNext = sanitizeRedirectPath(fullTarget, "");
    const loginUrl =
      !isLoggingOut && safeNext
        ? `/login?next=${encodeURIComponent(safeNext)}`
        : "/login";

    if (redirectedToRef.current === loginUrl) {
      return;
    }

    redirectedToRef.current = loginUrl;
    router.replace(loginUrl);
  }, [isLoggingOut, pathname, router, status]);

  if (status === "loading") {
    return (
      <main
        role="status"
        aria-live="polite"
        className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center px-6 py-12 text-center"
      >
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-slate-700 border-t-sky-400" />
        <p className="mt-4 text-sm text-slate-300">
          Verifying authentication...
        </p>
      </main>
    );
  }

  if (status === "unauthenticated") {
    return (
      <main
        role="status"
        aria-live="polite"
        className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center px-6 py-12 text-center"
      >
        <p className="text-sm text-slate-300">Redirecting to sign in...</p>
      </main>
    );
  }

  return <>{children}</>;
}
