import Link from "next/link";
import type { ReactNode } from "react";

interface AuthCardProps {
  title: string;
  subtitle: string;
  children: ReactNode;
  footerText: string;
  footerLinkLabel: string;
  footerLinkHref: string;
}

export function AuthCard({
  title,
  subtitle,
  children,
  footerText,
  footerLinkLabel,
  footerLinkHref,
}: AuthCardProps) {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-md flex-col justify-center px-6 py-12">
      <div className="mb-8">
        <Link
          href="/"
          className="text-xs font-semibold uppercase tracking-widest text-sky-400 hover:text-sky-300"
        >
          INDEX_0 Control Plane
        </Link>
        <h1 className="mt-3 text-3xl font-bold tracking-tight text-white">
          {title}
        </h1>
        <p className="mt-2 text-sm text-slate-300">{subtitle}</p>
      </div>

      <section className="rounded-xl border border-slate-800 bg-slate-900/80 p-6 shadow-xl">
        {children}
      </section>

      <p className="mt-6 text-center text-sm text-slate-400">
        {footerText}{" "}
        <Link
          href={footerLinkHref}
          className="font-medium text-sky-400 hover:text-sky-300 focus:outline-none focus:underline"
        >
          {footerLinkLabel}
        </Link>
      </p>
    </main>
  );
}
