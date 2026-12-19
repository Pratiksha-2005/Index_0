"use client";

import Link from "next/link";
import { useAuth } from "@/context/auth-context";
import { useOrganization } from "@/context/organization-context";

function formatIsoDate(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return parsed.toISOString().slice(0, 10);
}

export function OrganizationListSection() {
  const { user } = useAuth();
  const {
    organizations,
    isLoading,
    error,
    selectedOrganization,
    selectOrganization,
    clearSelection,
    refreshOrganizations,
  } = useOrganization();

  const authErrorMessage =
    error?.status === 401
      ? "Your session is no longer valid. Please sign in again."
      : error?.message;

  return (
    <div className="space-y-8">
      {/* Welcome section */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">
          Workspace Overview
        </p>
        <h1 className="mt-2 text-2xl font-bold tracking-tight text-white">
          {user ? `Welcome, ${user.full_name}` : "Workspace Overview"}
        </h1>
        {user ? (
          <p className="mt-1 text-sm text-slate-300">
            Signed in as <span className="font-medium text-white">{user.email}</span>
          </p>
        ) : null}
      </section>

      {/* Organization summary */}
      <section
        aria-label="Organization summary"
        className="grid grid-cols-1 gap-4 sm:grid-cols-2"
      >
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">
            Accessible Organizations
          </p>
          <p className="mt-2 text-2xl font-semibold text-white">
            {isLoading ? "…" : error ? "Unavailable" : organizations.length}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-400">
                Selected Organization
              </p>
              {selectedOrganization ? (
                <div className="mt-2">
                  <p className="text-lg font-semibold text-sky-300">
                    {selectedOrganization.name}
                  </p>
                  <p className="text-xs text-slate-400">
                    Slug: {selectedOrganization.slug}
                  </p>
                </div>
              ) : (
                <p className="mt-2 text-sm text-slate-300">
                  No organization selected. Choose one from the list below.
                </p>
              )}
            </div>

            {selectedOrganization ? (
              <div className="flex shrink-0 items-center gap-2">
                <Link
                  href="/dashboard/projects"
                  className="rounded-md bg-sky-500/15 px-2.5 py-1 text-xs font-medium text-sky-300 ring-1 ring-inset ring-sky-500/30 hover:bg-sky-500/25 focus:outline-none focus:ring-2 focus:ring-sky-400/50"
                >
                  View projects
                </Link>
                <button
                  type="button"
                  onClick={clearSelection}
                  className="rounded-md border border-slate-700 px-2.5 py-1 text-xs font-medium text-slate-300 hover:border-slate-500 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400/50"
                >
                  Clear
                </button>
              </div>
            ) : null}
          </div>
        </div>
      </section>

      {/* Organization list */}
      <section
        id="organizations"
        aria-labelledby="organizations-heading"
        className="rounded-xl border border-slate-800 bg-slate-900/60 p-6"
      >
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2
              id="organizations-heading"
              className="text-lg font-semibold text-white"
            >
              Organizations
            </h2>
            <p className="mt-0.5 text-sm text-slate-400">
              Select an organization to scope upcoming project workflows.
            </p>
          </div>

          <button
            type="button"
            onClick={() => void refreshOrganizations()}
            disabled={isLoading}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-500 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400/50 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isLoading ? "Loading..." : "Refresh"}
          </button>
        </div>

        {isLoading ? (
          <div
            role="status"
            aria-live="polite"
            className="space-y-3"
          >
            <p className="text-sm text-slate-300">Loading organizations...</p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="h-24 animate-pulse rounded-lg border border-slate-800 bg-slate-950/60" />
              <div className="h-24 animate-pulse rounded-lg border border-slate-800 bg-slate-950/60" />
            </div>
          </div>
        ) : error ? (
          <div
            role="alert"
            className="rounded-lg border border-rose-500/40 bg-rose-950/40 p-5"
          >
            <h3 className="text-sm font-semibold text-rose-200">
              {error.status === 401
                ? "Authentication required"
                : "Unable to load organizations"}
            </h3>
            <p className="mt-1 text-sm text-rose-200/90">
              {authErrorMessage}
            </p>
            <button
              type="button"
              onClick={() => void refreshOrganizations()}
              disabled={isLoading}
              className="mt-4 rounded-lg bg-rose-500 px-4 py-2 text-xs font-semibold text-white transition hover:bg-rose-400 focus:outline-none focus:ring-2 focus:ring-rose-400/50 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Retry
            </button>
          </div>
        ) : organizations.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-700 bg-slate-950/50 p-6 text-center">
            <h3 className="text-sm font-semibold text-slate-100">
              No organizations available
            </h3>
            <p className="mt-1 text-sm text-slate-400">
              Your account does not currently belong to any organizations.
            </p>
          </div>
        ) : (
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {organizations.map((org) => {
              const isSelected = selectedOrganization?.id === org.id;

              return (
                <li
                  key={org.id}
                  className={`rounded-lg border p-4 transition ${
                    isSelected
                      ? "border-sky-400 bg-sky-950/30 ring-1 ring-sky-400/40"
                      : "border-slate-800 bg-slate-950/70 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="truncate text-base font-semibold text-white">
                        {org.name}
                      </h3>
                      <p className="mt-0.5 truncate text-xs text-slate-400">
                        {org.slug}
                      </p>
                    </div>
                    {isSelected ? (
                      <span className="shrink-0 rounded-full bg-sky-500/20 px-2.5 py-0.5 text-xs font-medium text-sky-300">
                        Selected
                      </span>
                    ) : null}
                  </div>

                  <dl className="mt-3 space-y-1 text-xs text-slate-400">
                    <div className="flex justify-between gap-2">
                      <dt>ID</dt>
                      <dd className="truncate font-mono text-slate-300">
                        {org.id}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt>Created</dt>
                      <dd className="text-slate-300">
                        {formatIsoDate(org.created_at)}
                      </dd>
                    </div>
                  </dl>

                  <div className="mt-4">
                    <button
                      type="button"
                      onClick={() => selectOrganization(org.id)}
                      aria-pressed={isSelected}
                      className={`w-full rounded-lg px-3 py-2 text-xs font-semibold transition focus:outline-none focus:ring-2 focus:ring-sky-400/50 ${
                        isSelected
                          ? "bg-sky-500 text-slate-950"
                          : "border border-slate-700 bg-slate-900 text-slate-200 hover:border-slate-500 hover:text-white"
                      }`}
                    >
                      {isSelected ? "Selected organization" : "Select organization"}
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
