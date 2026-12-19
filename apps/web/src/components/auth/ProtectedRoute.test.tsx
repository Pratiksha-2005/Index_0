import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { AuthProvider } from "@/context/auth-context";
import { apiClient } from "@/lib/api";
import type { SessionStatusResponse, UserPublic } from "@/lib/auth";

const replaceMock = vi.fn();
let currentPathname = "/dashboard";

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

describe("ProtectedRoute", () => {
  beforeEach(() => {
    replaceMock.mockReset();
    currentPathname = "/dashboard";
    vi.restoreAllMocks();
  });

  it("does not flash protected content while authentication is initializing", async () => {
    let resolveSession!: (value: { data: SessionStatusResponse }) => void;
    vi.spyOn(apiClient, "get").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSession = resolve;
        }),
    );

    render(
      <AuthProvider>
        <ProtectedRoute>
          <div>Sensitive workspace content</div>
        </ProtectedRoute>
      </AuthProvider>,
    );

    expect(screen.getByRole("status")).toHaveTextContent(
      "Verifying authentication...",
    );
    expect(
      screen.queryByText("Sensitive workspace content"),
    ).not.toBeInTheDocument();
    expect(replaceMock).not.toHaveBeenCalled();

    resolveSession({ data: { authenticated: true, user: SAMPLE_USER } });

    expect(
      await screen.findByText("Sensitive workspace content"),
    ).toBeInTheDocument();
  });

  it("redirects unauthenticated users to /login preserving destination without rendering protected content", async () => {
    currentPathname = "/organizations/123";
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { authenticated: false, user: null },
    });

    render(
      <AuthProvider>
        <ProtectedRoute>
          <div>Protected organization data</div>
        </ProtectedRoute>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith(
        "/login?next=%2Forganizations%2F123",
      );
    });
    expect(
      screen.queryByText("Protected organization data"),
    ).not.toBeInTheDocument();
  });

  it("allows authenticated users to view protected content without redirecting", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { authenticated: true, user: SAMPLE_USER },
    });

    render(
      <AuthProvider>
        <ProtectedRoute>
          <h1>Protected area ready</h1>
        </ProtectedRoute>
      </AuthProvider>,
    );

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Protected area ready",
      }),
    ).toBeInTheDocument();
    expect(replaceMock).not.toHaveBeenCalled();
  });
});
