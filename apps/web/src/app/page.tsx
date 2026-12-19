import Link from "next/link";

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center px-6 py-16">
      <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">
        INDEX_0 Control Plane
      </p>
      <h1 className="mt-3 text-4xl font-bold tracking-tight text-white">
        INDEX_0
      </h1>
      <p className="mt-4 text-base text-slate-300">
        Autonomous software engineering intelligence platform foundation.
      </p>
      <nav aria-label="Authentication navigation" className="mt-8 flex flex-wrap gap-3">
        <Link
          href="/login"
          className="rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/50"
        >
          Sign in
        </Link>
        <Link
          href="/register"
          className="rounded-lg border border-slate-700 bg-slate-900 px-4 py-2.5 text-sm font-semibold text-slate-100 transition hover:border-slate-500 hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-sky-400/50"
        >
          Create account
        </Link>
        <Link
          href="/dashboard"
          className="rounded-lg border border-slate-800 px-4 py-2.5 text-sm font-medium text-slate-300 transition hover:border-slate-700 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400/50"
        >
          Dashboard
        </Link>
      </nav>
    </main>
  );
}
