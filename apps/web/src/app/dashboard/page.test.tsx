import { StrictMode } from "react";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { AxiosError, AxiosHeaders } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DashboardLayout from "@/app/dashboard/layout";
import DashboardPage from "@/app/dashboard/page";
import { AuthProvider } from "@/context/auth-context";
import {
  OrganizationProvider,
  useOrganization,
} from "@/context/organization-context";
import { apiClient } from "@/lib/api";
import type { SessionStatusResponse, UserPublic } from "@/lib/auth";
import type { Organization } from "@/lib/organizations";

const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: vi.fn(),
  }),
  usePathname: () => "/dashboard",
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

const SAMPLE_ORGS: Organization[] = [
  {
    id: "11111111-1111-4111-8111-111111111111",
    name: "INDEX_0 Core Security",
    slug: "index0-core-security",
    created_by: SAMPLE_USER.id,
    created_at: "2026-12-10T10:00:00Z",
    updated_at: "2026-12-11T10:00:00Z",
  },
  {
    id: "22222222-2222-4222-8222-222222222222",
    name: "Analytical Engine Labs",
    slug: "analytical-engine-labs",
    created_by: SAMPLE_USER.id,
    created_at: "2026-12-12T10:00:00Z",
    updated_at: "2026-12-12T10:00:00Z",
  },
];

function mockAuthenticatedUserAndOrgs(
  orgsImpl: () => Promise<{ data: Organization[] }>,
) {
  return vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
    if (url === "/auth/session") {
      return Promise.resolve({
        data: { authenticated: true, user: SAMPLE_USER },
      });
    }
    if (url === "/organizations") {
      return orgsImpl();
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`));
  });
}

describe("DashboardPage", () => {
  beforeEach(() => {
    window.localStorage.clear();
    replaceMock.mockReset();
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated users to /login?next=%2Fdashboard", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { authenticated: false, user: null },
    });

    render(
      <AuthProvider>
        <DashboardLayout>
          <DashboardPage />
        </DashboardLayout>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login?next=%2Fdashboard");
    });
    expect(screen.queryByText("Organizations")).not.toBeInTheDocument();
  });

  it("prevents flashing dashboard content while authentication is initializing", async () => {
    let resolveSession!: (value: { data: SessionStatusResponse }) => void;
    vi.spyOn(apiClient, "get").mockImplementation((url: string) => {
      if (url === "/auth/session") {
        return new Promise((resolve) => {
          resolveSession = resolve;
        });
      }
      if (url === "/organizations") {
        return Promise.resolve({ data: SAMPLE_ORGS });
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });

    render(
      <AuthProvider>
        <DashboardLayout>
          <DashboardPage />
        </DashboardLayout>
      </AuthProvider>,
    );

    expect(screen.getByRole("status")).toHaveTextContent(
      "Verifying authentication...",
    );
    expect(screen.queryByText("Organizations")).not.toBeInTheDocument();

    resolveSession({ data: { authenticated: true, user: SAMPLE_USER } });

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Welcome, Ada Lovelace",
      }),
    ).toBeInTheDocument();
  });

  it("renders user menu, disabled P2d placeholders, and multiple API organizations", async () => {
    mockAuthenticatedUserAndOrgs(async () => ({ data: SAMPLE_ORGS }));

    render(
      <AuthProvider>
        <DashboardLayout>
          <DashboardPage />
        </DashboardLayout>
      </AuthProvider>,
    );

    expect(
      await screen.findByText("INDEX_0 Core Security"),
    ).toBeInTheDocument();
    expect(screen.getByText("Analytical Engine Labs")).toBeInTheDocument();
    expect(screen.getByText("index0-core-security")).toBeInTheDocument();
    expect(
      screen.getByText("11111111-1111-4111-8111-111111111111"),
    ).toBeInTheDocument();

    const userMenu = screen.getByRole("region", { name: "User menu" });
    expect(within(userMenu).getByText("Ada Lovelace")).toBeInTheDocument();
    expect(within(userMenu).getByText("ada@index0.dev")).toBeInTheDocument();

    const sidebar = screen.getByRole("navigation", {
      name: "Dashboard navigation",
    });
    expect(
      within(sidebar).getByRole("link", { name: "Overview" }),
    ).toHaveAttribute("aria-current", "page");
    expect(
      within(sidebar).getByRole("link", { name: "Projects" }),
    ).toHaveAttribute("href", "/dashboard/projects");
  });

  it("renders empty state when backend returns zero organizations", async () => {
    mockAuthenticatedUserAndOrgs(async () => ({ data: [] }));

    render(
      <AuthProvider>
        <DashboardLayout>
          <DashboardPage />
        </DashboardLayout>
      </AuthProvider>,
    );

    expect(
      await screen.findByText("No organizations available"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Your account does not currently belong to any organizations.",
      ),
    ).toBeInTheDocument();
  });

  it("renders safe error state instead of empty state on API failure and retries without duplicates", async () => {
    let callCount = 0;
    let resolveRetry!: (value: { data: Organization[] }) => void;

    const getSpy = mockAuthenticatedUserAndOrgs(() => {
      callCount += 1;
      if (callCount === 1) {
        return Promise.reject(
          new AxiosError(
            "Internal Server Error",
            "ERR_BAD_RESPONSE",
            undefined,
            undefined,
            {
              status: 500,
              statusText: "Internal Server Error",
              headers: {},
              config: { headers: new AxiosHeaders() },
              data: { detail: "raw traceback hidden" },
            },
          ),
        );
      }
      return new Promise((resolve) => {
        resolveRetry = resolve;
      });
    });

    render(
      <AuthProvider>
        <DashboardLayout>
          <DashboardPage />
        </DashboardLayout>
      </AuthProvider>,
    );

    expect(
      await screen.findByText("Unable to load organizations"),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("No organizations available"),
    ).not.toBeInTheDocument();

    const retryButton = screen.getByRole("button", { name: "Retry" });
    fireEvent.click(retryButton);
    fireEvent.click(screen.getByRole("button", { name: "Loading..." }));

    expect(screen.getByText("Loading organizations...")).toBeInTheDocument();
    expect(
      getSpy.mock.calls.filter(([url]) => url === "/organizations"),
    ).toHaveLength(2);

    resolveRetry({ data: SAMPLE_ORGS });

    expect(
      await screen.findByText("INDEX_0 Core Security"),
    ).toBeInTheDocument();
  });

  it("supports selecting an organization from the list and clears selection when it disappears", async () => {
    let currentOrgs: Organization[] = [...SAMPLE_ORGS];

    mockAuthenticatedUserAndOrgs(async () => ({ data: currentOrgs }));

    render(
      <AuthProvider>
        <DashboardLayout>
          <DashboardPage />
        </DashboardLayout>
      </AuthProvider>,
    );

    const selectButtons = await screen.findAllByRole("button", {
      name: "Select organization",
    });
    expect(selectButtons).toHaveLength(2);

    fireEvent.click(selectButtons[0]);

    const summaryRegion = screen.getByRole("region", {
      name: "Organization summary",
    });
    expect(
      within(summaryRegion).getByText("INDEX_0 Core Security"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Selected organization" }),
    ).toHaveAttribute("aria-pressed", "true");

    // Next refresh returns only the second organization; selection must clear.
    currentOrgs = [SAMPLE_ORGS[1]];
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));

    expect(
      await within(summaryRegion).findByText(
        "No organization selected. Choose one from the list below.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText("INDEX_0 Core Security")).not.toBeInTheDocument();
  });

  it("prevents selecting an organization outside the authorized list", async () => {
    mockAuthenticatedUserAndOrgs(async () => ({ data: [SAMPLE_ORGS[0]] }));

    let lastSelectionResult: boolean | null = null;

    function SelectionHarness() {
      const { organizations, selectedOrganizationId, selectOrganization } =
        useOrganization();
      return (
        <div>
          <span data-testid="org-count">{organizations.length}</span>
          <span data-testid="selected-id">
            {selectedOrganizationId ?? "none"}
          </span>
          <button
            type="button"
            onClick={() => {
              lastSelectionResult = selectOrganization("foreign-org-uuid");
            }}
          >
            Select foreign
          </button>
          <button
            type="button"
            onClick={() => {
              lastSelectionResult = selectOrganization(SAMPLE_ORGS[0].id);
            }}
          >
            Select valid
          </button>
        </div>
      );
    }

    render(
      <AuthProvider>
        <OrganizationProvider>
          <SelectionHarness />
        </OrganizationProvider>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("org-count")).toHaveTextContent("1");
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Select foreign" }));
    });
    expect(lastSelectionResult).toBe(false);
    expect(screen.getByTestId("selected-id")).toHaveTextContent("none");

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Select valid" }));
    });
    expect(lastSelectionResult).toBe(true);
    expect(screen.getByTestId("selected-id")).toHaveTextContent(
      SAMPLE_ORGS[0].id,
    );
  });

  it("calls logout from user menu, clears local tokens, and navigates to /login", async () => {
    mockAuthenticatedUserAndOrgs(async () => ({ data: SAMPLE_ORGS }));
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValue({
      status: 204,
      data: undefined,
    });

    render(
      <AuthProvider>
        <DashboardLayout>
          <DashboardPage />
        </DashboardLayout>
      </AuthProvider>,
    );

    expect(
      await screen.findByText("INDEX_0 Core Security"),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith("/auth/logout");
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
    expect(window.localStorage.length).toBe(0);
  });

  it("loads organizations reliably under React StrictMode double-effect execution", async () => {
    mockAuthenticatedUserAndOrgs(async () => ({ data: SAMPLE_ORGS }));

    render(
      <StrictMode>
        <AuthProvider>
          <DashboardLayout>
            <DashboardPage />
          </DashboardLayout>
        </AuthProvider>
      </StrictMode>,
    );

    expect(
      await screen.findByText("INDEX_0 Core Security"),
    ).toBeInTheDocument();
  });
});
