"use client";

import axios from "axios";
import Link from "next/link";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { useOrganization } from "@/context/organization-context";
import { normalizeApiError, type NormalizedApiError } from "@/lib/api";
import {
  MAX_PROJECT_NAME_LENGTH,
  createOrganizationProject,
  fetchOrganizationProjects,
  validateProjectCreateInput,
  type Project,
  type ProjectCreateFieldErrors,
} from "@/lib/projects";

function formatIsoDate(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return parsed.toISOString().slice(0, 10);
}

function formatProjectListErrorMessage(error: NormalizedApiError): string {
  if (error.status === 401) {
    return "Your session is no longer valid. Please sign in again.";
  }
  if (error.status === 403) {
    return "You do not have permission to view projects in this organization.";
  }
  if (error.status === 404) {
    return "The selected organization could not be found.";
  }
  return error.message;
}

function formatProjectCreateErrorMessage(error: NormalizedApiError): string {
  if (error.status === 401) {
    return "Your session is no longer valid. Please sign in again.";
  }
  if (error.status === 403) {
    return "You do not have permission to create projects in this organization.";
  }
  if (error.status === 404) {
    return "The selected organization could not be found.";
  }
  return error.message;
}

export function ProjectsWorkspace() {
  const {
    organizations,
    isLoading: isLoadingOrgs,
    error: orgsError,
    selectedOrganizationId,
    selectedOrganization,
    selectOrganization,
    refreshOrganizations,
  } = useOrganization();

  const [projects, setProjects] = useState<Project[]>([]);
  const [isLoadingProjects, setIsLoadingProjects] = useState<boolean>(false);
  const [projectsError, setProjectsError] = useState<NormalizedApiError | null>(
    null,
  );

  const [isCreateFormOpen, setIsCreateFormOpen] = useState<boolean>(false);
  const [projectName, setProjectName] = useState<string>("");
  const [projectDescription, setProjectDescription] = useState<string>("");
  const [fieldErrors, setFieldErrors] = useState<ProjectCreateFieldErrors>({});
  const [createError, setCreateError] = useState<string | null>(null);
  const [createSuccess, setCreateSuccess] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState<boolean>(false);

  const mountedRef = useRef<boolean>(true);
  const requestIdRef = useRef<number>(0);
  const abortControllerRef = useRef<AbortController | null>(null);
  const activeFetchOrgIdRef = useRef<string | null>(null);
  const selectedOrgIdRef = useRef<string | null>(selectedOrganizationId);
  const isCreatingRef = useRef<boolean>(false);

  selectedOrgIdRef.current = selectedOrganizationId;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      abortControllerRef.current?.abort();
    };
  }, []);

  const loadProjectsForOrg = useCallback(async (orgId: string) => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const currentRequestId = ++requestIdRef.current;
    activeFetchOrgIdRef.current = orgId;

    setIsLoadingProjects(true);
    setProjectsError(null);

    try {
      const items = await fetchOrganizationProjects(orgId, controller.signal);

      if (
        !mountedRef.current ||
        controller.signal.aborted ||
        currentRequestId !== requestIdRef.current ||
        selectedOrgIdRef.current !== orgId
      ) {
        return;
      }

      setProjects(items.filter((project) => project.organization_id === orgId));
    } catch (err) {
      if (
        !mountedRef.current ||
        controller.signal.aborted ||
        axios.isCancel(err) ||
        currentRequestId !== requestIdRef.current ||
        selectedOrgIdRef.current !== orgId
      ) {
        return;
      }

      setProjects([]);
      setProjectsError(normalizeApiError(err));
    } finally {
      if (currentRequestId === requestIdRef.current) {
        activeFetchOrgIdRef.current = null;
        if (mountedRef.current) {
          setIsLoadingProjects(false);
        }
      }
    }
  }, []);

  useEffect(() => {
    abortControllerRef.current?.abort();
    requestIdRef.current += 1;
    activeFetchOrgIdRef.current = null;

    setProjects([]);
    setProjectsError(null);
    setIsCreateFormOpen(false);
    setProjectName("");
    setProjectDescription("");
    setFieldErrors({});
    setCreateError(null);
    setCreateSuccess(null);

    if (!selectedOrganizationId) {
      setIsLoadingProjects(false);
      return;
    }

    void loadProjectsForOrg(selectedOrganizationId);
  }, [loadProjectsForOrg, selectedOrganizationId]);

  const handleRetryOrRefreshProjects = useCallback(() => {
    if (
      !selectedOrganizationId ||
      (isLoadingProjects && activeFetchOrgIdRef.current === selectedOrganizationId)
    ) {
      return;
    }
    void loadProjectsForOrg(selectedOrganizationId);
  }, [isLoadingProjects, loadProjectsForOrg, selectedOrganizationId]);

  async function handleCreateSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const targetOrgId = selectedOrganizationId;
    if (!targetOrgId || isCreatingRef.current) {
      return;
    }

    setCreateError(null);
    setCreateSuccess(null);

    const errors = validateProjectCreateInput({
      name: projectName,
      description: projectDescription,
    });
    setFieldErrors(errors);

    if (Object.keys(errors).length > 0) {
      return;
    }

    isCreatingRef.current = true;
    setIsCreating(true);

    try {
      const created = await createOrganizationProject(targetOrgId, {
        name: projectName,
        description: projectDescription,
      });

      if (!mountedRef.current || selectedOrgIdRef.current !== targetOrgId) {
        return;
      }

      setProjectName("");
      setProjectDescription("");
      setFieldErrors({});
      setIsCreateFormOpen(false);
      setCreateSuccess(`Project "${created.name}" created.`);

      await loadProjectsForOrg(targetOrgId);
    } catch (err) {
      if (!mountedRef.current || selectedOrgIdRef.current !== targetOrgId) {
        return;
      }
      const normalized = normalizeApiError(err);
      setCreateError(formatProjectCreateErrorMessage(normalized));
    } finally {
      isCreatingRef.current = false;
      if (mountedRef.current) {
        setIsCreating(false);
      }
    }
  }

  const canCreateProject = Boolean(
    selectedOrganization && !isLoadingOrgs && !orgsError,
  );

  return (
    <div className="space-y-8">
      {/* Header & organization switcher */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">
              Organization Workspace
            </p>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-white">
              Projects
            </h1>
            <p className="mt-1 text-sm text-slate-300">
              {selectedOrganization ? (
                <>
                  Scoped to{" "}
                  <span className="font-semibold text-sky-300">
                    {selectedOrganization.name}
                  </span>{" "}
                  <span className="text-slate-400">
                    ({selectedOrganization.slug})
                  </span>
                </>
              ) : (
                "Select an authorized organization to view and create projects."
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {organizations.length > 0 ? (
              <div>
                <label
                  htmlFor="active-organization-select"
                  className="sr-only"
                >
                  Active organization
                </label>
                <select
                  id="active-organization-select"
                  aria-label="Active organization"
                  value={selectedOrganizationId ?? ""}
                  onChange={(event) => selectOrganization(event.target.value)}
                  disabled={isLoadingOrgs}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/30 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <option value="" disabled>
                    Choose organization...
                  </option>
                  {organizations.map((org) => (
                    <option key={org.id} value={org.id}>
                      {org.name}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}

            <button
              type="button"
              onClick={() => {
                setCreateError(null);
                setCreateSuccess(null);
                setFieldErrors({});
                setIsCreateFormOpen((prev) => !prev);
              }}
              disabled={!canCreateProject}
              className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isCreateFormOpen ? "Cancel" : "Create project"}
            </button>
          </div>
        </div>
      </section>

      {createSuccess ? (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/40 bg-emerald-950/40 px-4 py-3 text-sm text-emerald-200"
        >
          {createSuccess}
        </div>
      ) : null}

      {/* Project creation form */}
      {isCreateFormOpen && selectedOrganization ? (
        <section
          aria-labelledby="create-project-heading"
          className="rounded-xl border border-slate-800 bg-slate-900/80 p-6"
        >
          <div className="mb-4">
            <h2
              id="create-project-heading"
              className="text-lg font-semibold text-white"
            >
              New project in {selectedOrganization.name}
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Only organization owners and admins can create projects.
            </p>
          </div>

          <form onSubmit={handleCreateSubmit} noValidate className="space-y-4">
            {createError ? (
              <div
                role="alert"
                className="rounded-lg border border-rose-500/40 bg-rose-950/50 px-3.5 py-2.5 text-sm text-rose-200"
              >
                {createError}
              </div>
            ) : null}

            <div>
              <label
                htmlFor="project-name"
                className="block text-sm font-medium text-slate-200"
              >
                Project name
              </label>
              <input
                id="project-name"
                name="name"
                type="text"
                value={projectName}
                onChange={(event) => setProjectName(event.target.value)}
                placeholder="Core Intelligence Engine"
                maxLength={MAX_PROJECT_NAME_LENGTH + 20}
                disabled={isCreating}
                aria-invalid={Boolean(fieldErrors.name)}
                aria-describedby={
                  fieldErrors.name ? "project-name-error" : undefined
                }
                className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/30 disabled:cursor-not-allowed disabled:opacity-60"
              />
              {fieldErrors.name ? (
                <p
                  id="project-name-error"
                  role="alert"
                  className="mt-1.5 text-xs text-rose-400"
                >
                  {fieldErrors.name}
                </p>
              ) : null}
            </div>

            <div>
              <label
                htmlFor="project-description"
                className="block text-sm font-medium text-slate-200"
              >
                Description{" "}
                <span className="font-normal text-slate-400">(optional)</span>
              </label>
              <textarea
                id="project-description"
                name="description"
                rows={3}
                value={projectDescription}
                onChange={(event) => setProjectDescription(event.target.value)}
                placeholder="Optional project overview..."
                disabled={isCreating}
                className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/30 disabled:cursor-not-allowed disabled:opacity-60"
              />
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={isCreating}
                className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/50 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isCreating ? "Creating project..." : "Create project"}
              </button>
              <button
                type="button"
                onClick={() => setIsCreateFormOpen(false)}
                disabled={isCreating}
                className="rounded-lg border border-slate-700 px-4 py-2 text-sm font-medium text-slate-300 hover:border-slate-500 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400/50 disabled:cursor-not-allowed disabled:opacity-60"
              >
                Close
              </button>
            </div>
          </form>
        </section>
      ) : null}

      {/* Organization preconditions or project listing */}
      <section
        aria-labelledby="project-list-heading"
        className="rounded-xl border border-slate-800 bg-slate-900/60 p-6"
      >
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2
              id="project-list-heading"
              className="text-lg font-semibold text-white"
            >
              Project list
            </h2>
            {selectedOrganization ? (
              <p className="mt-0.5 text-sm text-slate-400">
                Showing projects for {selectedOrganization.name}.
              </p>
            ) : null}
          </div>

          {selectedOrganization ? (
            <button
              type="button"
              onClick={handleRetryOrRefreshProjects}
              disabled={isLoadingProjects}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-500 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400/50 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isLoadingProjects ? "Loading..." : "Refresh"}
            </button>
          ) : null}
        </div>

        {isLoadingOrgs ? (
          <div role="status" aria-live="polite" className="space-y-3">
            <p className="text-sm text-slate-300">Loading organizations...</p>
          </div>
        ) : orgsError ? (
          <div
            role="alert"
            className="rounded-lg border border-rose-500/40 bg-rose-950/40 p-5"
          >
            <h3 className="text-sm font-semibold text-rose-200">
              Unable to load organizations
            </h3>
            <p className="mt-1 text-sm text-rose-200/90">
              {orgsError.message}
            </p>
            <button
              type="button"
              onClick={() => void refreshOrganizations()}
              className="mt-4 rounded-lg bg-rose-500 px-4 py-2 text-xs font-semibold text-white transition hover:bg-rose-400 focus:outline-none focus:ring-2 focus:ring-rose-400/50"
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
              Join or create an organization before managing projects.
            </p>
          </div>
        ) : !selectedOrganization ? (
          <div className="rounded-lg border border-dashed border-slate-700 bg-slate-950/50 p-6 text-center">
            <h3 className="text-sm font-semibold text-slate-100">
              No organization selected
            </h3>
            <p className="mt-1 text-sm text-slate-400">
              Choose an organization from the selector above or{" "}
              <Link
                href="/dashboard"
                className="font-medium text-sky-400 hover:text-sky-300"
              >
                select one on Overview
              </Link>
              .
            </p>
          </div>
        ) : isLoadingProjects ? (
          <div role="status" aria-live="polite" className="space-y-3">
            <p className="text-sm text-slate-300">Loading projects...</p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="h-24 animate-pulse rounded-lg border border-slate-800 bg-slate-950/60" />
              <div className="h-24 animate-pulse rounded-lg border border-slate-800 bg-slate-950/60" />
            </div>
          </div>
        ) : projectsError ? (
          <div
            role="alert"
            className="rounded-lg border border-rose-500/40 bg-rose-950/40 p-5"
          >
            <h3 className="text-sm font-semibold text-rose-200">
              {projectsError.status === 401
                ? "Authentication required"
                : projectsError.status === 403
                  ? "Access restricted"
                  : "Unable to load projects"}
            </h3>
            <p className="mt-1 text-sm text-rose-200/90">
              {formatProjectListErrorMessage(projectsError)}
            </p>
            <button
              type="button"
              onClick={handleRetryOrRefreshProjects}
              disabled={isLoadingProjects}
              className="mt-4 rounded-lg bg-rose-500 px-4 py-2 text-xs font-semibold text-white transition hover:bg-rose-400 focus:outline-none focus:ring-2 focus:ring-rose-400/50 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Retry
            </button>
          </div>
        ) : projects.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-700 bg-slate-950/50 p-6 text-center">
            <h3 className="text-sm font-semibold text-slate-100">
              No projects yet
            </h3>
            <p className="mt-1 text-sm text-slate-400">
              {selectedOrganization.name} does not have any projects yet.
            </p>
          </div>
        ) : (
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {projects.map((project) => (
              <li
                key={project.id}
                className="rounded-lg border border-slate-800 bg-slate-950/70 p-4"
              >
                <h3 className="truncate text-base font-semibold text-white">
                  {project.name}
                </h3>
                <p className="mt-1.5 text-sm text-slate-300">
                  {project.description ?? "No description provided."}
                </p>
                <dl className="mt-4 space-y-1 text-xs text-slate-400">
                  <div className="flex justify-between gap-2">
                    <dt>ID</dt>
                    <dd className="truncate font-mono text-slate-300">
                      {project.id}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt>Created</dt>
                    <dd className="text-slate-300">
                      {formatIsoDate(project.created_at)}
                    </dd>
                  </div>
                </dl>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
