"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/context/auth-context";

interface NavItem {
  id: string;
  label: string;
  href?: string;
  comingSoon?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", href: "/dashboard" },
  {
    id: "organizations",
    label: "Organizations",
    href: "/dashboard#organizations",
  },
  { id: "projects", label: "Projects", href: "/dashboard/projects" },
  { id: "settings", label: "Settings", comingSoon: true },
];

export function DashboardShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  async function handleLogout() {
    if (isLoggingOut) {
      return;
    }
    setIsLoggingOut(true);
    try {
      await logout();
    } finally {
      router.replace("/login");
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 lg:flex">
      {/* Mobile top bar */}
      <header className="flex items-center justify-between border-b border-slate-800 bg-slate-900/90 px-4 py-3 lg:hidden">
        <Link
          href="/dashboard"
          className="text-sm font-bold tracking-wider text-sky-400"
        >
          INDEX_0
        </Link>
        <button
          type="button"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
          aria-expanded={mobileMenuOpen}
          aria-controls="dashboard-sidebar"
          className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500 focus:outline-none focus:ring-2 focus:ring-sky-400/50"
        >
          {mobileMenuOpen ? "Close menu" : "Menu"}
        </button>
      </header>

      {/* Sidebar */}
      <aside
        id="dashboard-sidebar"
        aria-label="Dashboard sidebar"
        className={`${
          mobileMenuOpen ? "flex" : "hidden"
        } w-full flex-col justify-between border-b border-slate-800 bg-slate-900/80 p-6 lg:flex lg:min-h-screen lg:w-64 lg:shrink-0 lg:border-b-0 lg:border-r`}
      >
        <div>
          <div className="hidden lg:block">
            <Link
              href="/dashboard"
              className="text-xs font-semibold uppercase tracking-widest text-sky-400"
            >
              INDEX_0 Control Plane
            </Link>
            <p className="mt-1 text-lg font-bold tracking-tight text-white">
              INDEX_0
            </p>
          </div>

          <nav aria-label="Dashboard navigation" className="mt-2 lg:mt-8">
            <ul className="space-y-1.5">
              {NAV_ITEMS.map((item) => {
                if (item.comingSoon || !item.href) {
                  return (
                    <li key={item.id}>
                      <span
                        aria-disabled="true"
                        className="flex cursor-not-allowed items-center justify-between rounded-lg px-3 py-2 text-sm text-slate-500"
                      >
                        <span>{item.label}</span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-400">
                          Soon
                        </span>
                      </span>
                    </li>
                  );
                }

                const isActive =
                  (item.id === "overview" && pathname === "/dashboard") ||
                  (item.id === "projects" &&
                    pathname === "/dashboard/projects");

                return (
                  <li key={item.id}>
                    <Link
                      href={item.href}
                      onClick={() => setMobileMenuOpen(false)}
                      aria-current={isActive ? "page" : undefined}
                      className={`block rounded-lg px-3 py-2 text-sm font-medium transition focus:outline-none focus:ring-2 focus:ring-sky-400/50 ${
                        isActive
                          ? "bg-sky-500/15 text-sky-300 ring-1 ring-inset ring-sky-500/30"
                          : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
                      }`}
                    >
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        </div>

        {/* User menu */}
        <section
          aria-label="User menu"
          className="mt-8 border-t border-slate-800 pt-5"
        >
          {user ? (
            <div className="mb-4">
              <p className="truncate text-sm font-semibold text-white">
                {user.full_name}
              </p>
              <p className="truncate text-xs text-slate-400">{user.email}</p>
            </div>
          ) : null}

          <button
            type="button"
            onClick={handleLogout}
            disabled={isLoggingOut}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:border-rose-500/60 hover:text-rose-200 focus:outline-none focus:ring-2 focus:ring-rose-400/50 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isLoggingOut ? "Signing out..." : "Sign out"}
          </button>
        </section>
      </aside>

      {/* Main content */}
      <main className="flex-1 px-6 py-8 lg:px-10 lg:py-10">
        <div className="mx-auto max-w-5xl">{children}</div>
      </main>
    </div>
  );
}
