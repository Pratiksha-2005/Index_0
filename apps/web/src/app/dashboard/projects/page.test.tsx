import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { AxiosError, AxiosHeaders, type AxiosRequestConfig } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DashboardLayout from "@/app/dashboard/layout";
import DashboardPage from "@/app/dashboard/page";
import ProjectsPage from "@/app/dashboard/projects/page";
import { AuthProvider } from "@/context/auth-context";
import { apiClient } from "@/lib/api";
import type { UserPublic } from "@/lib/auth";
import type { Organization } from "@/lib/organizations";
import type { Project } from "@/lib/projects";

const replaceMock = vi.fn();
let currentPathname = "/dashboard/projects";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: vi.fn(),
  }),
  usePathname: () => currentPathname,
}));

const SAMPLE_USER: UserPublic = {
  id: "2f43c3f8-8c2e-4f1b-9a8d-7c6e5d4c3b2a",
  full_name: "Ada Lovelace",
  email: "ada@index0.dev",
  is_active: true,
  is_verified: true,
  created_at: "2026-12-16T00:00:00Z",
  updated_at: "2026-12-16T00:00:00Z",
};

const ORG_A: Organization = {
  id: "11111111-1111-4111-8111-111111111111",
  name: "INDEX_0 Alpha",
  slug: "index0-alpha",
  created_by: SAMPLE_USER.id,
  created_at: "2026-12-10T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
};

const ORG_B: Organization = {
  id: "22222222-2222-4222-8222-222222222222",
  name: "INDEX_0 Beta",
  slug: "index0-beta",
  created_by: SAMPLE_USER.id,
  created_at: "2026-12-11T10:00:00Z",
  updated_at: "2026-12-11T10:00:00Z",
};

const ORG_A_PROJECTS: Project[] = [
  {
    id: "aaaa1111-1111-4111-8111-111111111111",
    organization_id: ORG_A.id,
    name: "Alpha Analyzer",
    description: "Static vulnerability engine",
    created_at: "2026-12-15T10:00:00Z",
  },
];

const ORG_B_PROJECTS: Project[] = [
  {
    id: "bbbb2222-2222-4222-8222-222222222222",
    organization_id: ORG_B.id,
    name: "Beta Remediation",
    description: null,
    created_at: "2026-12-16T10:00:00Z",
  },
];

function renderProjectsWithAuth() {
  return render(
    <AuthProvider>
      <DashboardLayout>
        <ProjectsPage />
      </DashboardLayout>
    </AuthProvider>,
  );
}

function makeAxiosError(
  status: number,
  code: string,
  message: string,
): AxiosError {
  return new AxiosError(message, "ERR_BAD_REQUEST", undefined, undefined, {
    status,
    statusText: String(status),
    headers: {},
    config: { headers: new AxiosHeaders() },
    data: {
      error: {
        code,
        message,
      },
    },
  });
}

describe("ProjectsPage", () => {
  beforeEach(() => {
    window.localStorage.clear();
    replaceMock.mockReset();
    currentPathname = "/dashboard/projects";
    vi.restoreAllMocks();
  });

  it("shows empty organization state and disables project creation when user has zero organizations", async () => {
    vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
      if (url === "/organizations") return Promise.resolve({ data: [] });
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    renderProjectsWithAuth();

    expect(
      await screen.findByText("No organizations available"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Join or create an organization before managing projects.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Create project" }),
    ).toBeDisabled();
  });

  it("disables project creation when no organization is selected", async () => {
    vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
      if (url === "/organizations") {
        return Promise.resolve({ data: [ORG_A, ORG_B] });
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    renderProjectsWithAuth();

    expect(
      await screen.findByText("No organization selected"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Create project" }),
    ).toBeDisabled();
  });

  it("renders loading state, fetches selected organization projects via real route, and displays API fields", async () => {

    let resolveProjects!: (value: { data: Project[] }) => void;
    const getSpy = vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
      if (url === "/organizations") {
        return Promise.resolve({ data: [ORG_A, ORG_B] });
      }
      if (url === `/organizations/${ORG_A.id}/projects`) {
        return new Promise((resolve) => {
          resolveProjects = resolve;
        });
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    renderProjectsWithAuth();

    const selector = await screen.findByRole("combobox", {
      name: "Active organization",
    });
    fireEvent.change(selector, { target: { value: ORG_A.id } });

    expect(screen.getByText("Loading projects...")).toBeInTheDocument();
    expect(getSpy).toHaveBeenCalledWith(
      `/organizations/${ORG_A.id}/projects`,
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );

    resolveProjects({ data: ORG_A_PROJECTS });

    expect(await screen.findByText("Alpha Analyzer")).toBeInTheDocument();
    expect(
      screen.getByText("Static vulnerability engine"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("aaaa1111-1111-4111-8111-111111111111"),
    ).toBeInTheDocument();

    const sidebar = screen.getByRole("navigation", {
      name: "Dashboard navigation",
    });
    expect(
      within(sidebar).getByRole("link", { name: "Projects" }),
    ).toHaveAttribute("aria-current", "page");
  });

  it("renders empty project state when organization has zero projects", async () => {
    vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
      if (url === "/organizations") return Promise.resolve({ data: [ORG_A] });
      if (url === `/organizations/${ORG_A.id}/projects`) {
        return Promise.resolve({ data: [] });
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    renderProjectsWithAuth();

    const selector = await screen.findByRole("combobox", {
      name: "Active organization",
    });
    fireEvent.change(selector, { target: { value: ORG_A.id } });

    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
    expect(
      screen.getByText("INDEX_0 Alpha does not have any projects yet."),
    ).toBeInTheDocument();
  });

  it("renders error state and retries loading projects on API failure", async () => {

    let attempts = 0;
    const getSpy = vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
      if (url === "/organizations") return Promise.resolve({ data: [ORG_A] });
      if (url === `/organizations/${ORG_A.id}/projects`) {
        attempts += 1;
        if (attempts === 1) {
          return Promise.reject(
            makeAxiosError(503, "service_unavailable", "Service temporarily unavailable."),
          );
        }
        return Promise.resolve({ data: ORG_A_PROJECTS });
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    renderProjectsWithAuth();

    const selector = await screen.findByRole("combobox", {
      name: "Active organization",
    });
    fireEvent.change(selector, { target: { value: ORG_A.id } });

    expect(
      await screen.findByText("Unable to load projects"),
    ).toBeInTheDocument();
    expect(screen.queryByText("No projects yet")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText("Alpha Analyzer")).toBeInTheDocument();
    expect(
      getSpy.mock.calls.filter(
        ([url]) => url === `/organizations/${ORG_A.id}/projects`,
      ),
    ).toHaveLength(2);
  });

  it("clears previous organization projects immediately on switch and ignores delayed responses from previous org", async () => {

    let resolveOrgARetry!: (value: { data: Project[] }) => void;
    let resolveOrgB!: (value: { data: Project[] }) => void;
    let orgACallCount = 0;
    let orgASignalAborted = false;

    vi.spyOn(apiClient, "get").mockImplementation(
      (url: string, config?: AxiosRequestConfig) => {
        if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
        if (url === "/organizations") {
          return Promise.resolve({ data: [ORG_A, ORG_B] });
        }
        if (url === `/organizations/${ORG_A.id}/projects`) {
          orgACallCount += 1;
          if (orgACallCount === 1) {
            return Promise.resolve({ data: ORG_A_PROJECTS });
          }
          config?.signal?.addEventListener?.("abort", () => {
            orgASignalAborted = true;
          });
          return new Promise((resolve) => {
            resolveOrgARetry = resolve;
          });
        }
        if (url === `/organizations/${ORG_B.id}/projects`) {
          return new Promise((resolve) => {
            resolveOrgB = resolve;
          });
        }
        return Promise.reject(new Error(`Unexpected GET ${url}`));
      },
    );

    renderProjectsWithAuth();

    const selector = await screen.findByRole("combobox", {
      name: "Active organization",
    });
    fireEvent.change(selector, { target: { value: ORG_A.id } });

    expect(await screen.findByText("Alpha Analyzer")).toBeInTheDocument();

    // Trigger a pending refresh for Org A, then immediately switch to Org B.
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    fireEvent.change(selector, { target: { value: ORG_B.id } });

    // Previous projects must clear immediately while Org B loads.
    expect(screen.queryByText("Alpha Analyzer")).not.toBeInTheDocument();
    expect(screen.getByText("Loading projects...")).toBeInTheDocument();
    expect(orgASignalAborted).toBe(true);

    // Org B resolves first.
    resolveOrgB({ data: ORG_B_PROJECTS });
    expect(await screen.findByText("Beta Remediation")).toBeInTheDocument();

    // Delayed response from Org A arrives afterward and must NOT overwrite Org B.
    resolveOrgARetry({ data: ORG_A_PROJECTS });

    await waitFor(() => {
      expect(screen.getByText("Beta Remediation")).toBeInTheDocument();
      expect(screen.queryByText("Alpha Analyzer")).not.toBeInTheDocument();
    });
  });

  it("preserves selected organization when navigating from /dashboard to /dashboard/projects", async () => {
    vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
      if (url === "/organizations") {
        return Promise.resolve({ data: [ORG_A, ORG_B] });
      }
      if (url === `/organizations/${ORG_B.id}/projects`) {
        return Promise.resolve({ data: ORG_B_PROJECTS });
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    currentPathname = "/dashboard";
    const { rerender } = render(
      <AuthProvider>
        <DashboardLayout>
          <DashboardPage />
        </DashboardLayout>
      </AuthProvider>,
    );

    const selectButtons = await screen.findAllByRole("button", {
      name: "Select organization",
    });
    fireEvent.click(selectButtons[1]);

    currentPathname = "/dashboard/projects";
    rerender(
      <AuthProvider>
        <DashboardLayout>
          <ProjectsPage />
        </DashboardLayout>
      </AuthProvider>,
    );

    expect(await screen.findByText("Beta Remediation")).toBeInTheDocument();
    expect(screen.queryByText("Alpha Analyzer")).not.toBeInTheDocument();
  });

  it("filters out any cross-organization projects if returned unexpectedly", async () => {
    vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
      if (url === "/organizations") return Promise.resolve({ data: [ORG_A] });
      if (url === `/organizations/${ORG_A.id}/projects`) {
        return Promise.resolve({ data: [...ORG_A_PROJECTS, ...ORG_B_PROJECTS] });
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    renderProjectsWithAuth();

    const selector = await screen.findByRole("combobox", {
      name: "Active organization",
    });
    fireEvent.change(selector, { target: { value: ORG_A.id } });

    expect(await screen.findByText("Alpha Analyzer")).toBeInTheDocument();
    expect(screen.queryByText("Beta Remediation")).not.toBeInTheDocument();
  });

  it("creates a project using exact ProjectCreate schema, refreshes list, validates input, and blocks duplicates", async () => {

    const createdProject: Project = {
      id: "cccc3333-3333-4333-8333-333333333333",
      organization_id: ORG_A.id,
      name: "Gateway Scanner",
      description: "Inspects API contracts",
      created_at: "2026-12-16T12:00:00Z",
    };
    let projectsList: Project[] = [...ORG_A_PROJECTS];

    vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
      if (url === "/organizations") return Promise.resolve({ data: [ORG_A] });
      if (url === `/organizations/${ORG_A.id}/projects`) {
        return Promise.resolve({ data: projectsList });
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    let resolveCreate!: (value: { status: number; data: Project }) => void;
    const postSpy = vi.spyOn(apiClient, "post").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveCreate = resolve;
        }),
    );

    renderProjectsWithAuth();

    const selector = await screen.findByRole("combobox", {
      name: "Active organization",
    });
    fireEvent.change(selector, { target: { value: ORG_A.id } });
    expect(await screen.findByText("Alpha Analyzer")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Create project" }));

    // Blank name validation rejection.
    const submitButton = screen.getByRole("button", { name: "Create project" });
    fireEvent.click(submitButton);
    expect(
      await screen.findByText("Project name is required."),
    ).toBeInTheDocument();
    expect(postSpy).not.toHaveBeenCalled();

    // Over 255-character name rejection.
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "x".repeat(256) },
    });
    fireEvent.click(submitButton);
    expect(
      await screen.findByText("Project name must not exceed 255 characters."),
    ).toBeInTheDocument();
    expect(postSpy).not.toHaveBeenCalled();

    // Valid submission + duplicate-submission protection.
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "  Gateway Scanner  " },
    });
    fireEvent.change(screen.getByLabelText(/Description/i), {
      target: { value: "  Inspects API contracts  " },
    });

    fireEvent.click(submitButton);
    fireEvent.click(submitButton);

    expect(postSpy).toHaveBeenCalledTimes(1);
    expect(postSpy).toHaveBeenCalledWith(
      `/organizations/${ORG_A.id}/projects`,
      {
        name: "Gateway Scanner",
        description: "Inspects API contracts",
      },
    );
    expect(
      screen.getByRole("button", { name: "Creating project..." }),
    ).toBeDisabled();

    projectsList = [...ORG_A_PROJECTS, createdProject];
    resolveCreate({ status: 201, data: createdProject });

    expect(
      await screen.findByText('Project "Gateway Scanner" created.'),
    ).toBeInTheDocument();
    expect(await screen.findByText("Gateway Scanner")).toBeInTheDocument();
  });

  it("handles 401 and 403 responses safely without exposing raw backend errors", async () => {

    let mode: "401-list" | "403-create" = "401-list";

    vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") return Promise.resolve({ data: { authenticated: true, user: SAMPLE_USER } });
      if (url === "/organizations") {
        return Promise.resolve({ data: [ORG_A, ORG_B] });
      }
      if (url === `/organizations/${ORG_A.id}/projects`) {
        if (mode === "401-list") {
          return Promise.reject(
            makeAxiosError(401, "unauthorized", "Authentication required."),
          );
        }
        return Promise.resolve({ data: ORG_A_PROJECTS });
      }
      if (url === `/organizations/${ORG_B.id}/projects`) {
        return Promise.resolve({ data: ORG_B_PROJECTS });
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    vi.spyOn(apiClient, "post").mockRejectedValue(
      makeAxiosError(
        403,
        "forbidden",
        "Insufficient organization permissions for this project operation.",
      ),
    );

    renderProjectsWithAuth();

    const selector = await screen.findByRole("combobox", {
      name: "Active organization",
    });
    fireEvent.change(selector, { target: { value: ORG_A.id } });

    expect(
      await screen.findByText(
        "Your session is no longer valid. Please sign in again.",
      ),
    ).toBeInTheDocument();

    // Switch to Org B where list succeeds, then test 403 on project creation (e.g., MEMBER role).
    mode = "403-create";
    fireEvent.change(selector, { target: { value: ORG_B.id } });
    expect(await screen.findByText("Beta Remediation")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "Blocked Project" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));

    expect(
      await screen.findByText(
        "You do not have permission to create projects in this organization.",
      ),
    ).toBeInTheDocument();
  });
});
