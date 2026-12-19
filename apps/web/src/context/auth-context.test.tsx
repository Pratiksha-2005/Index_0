import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "@/context/auth-context";
import { apiClient } from "@/lib/api";
import type { UserPublic } from "@/lib/auth";

const SAMPLE_USER: UserPublic = {
  id: "2f43c3f8-8c2e-4f1b-9a8d-7c6e5d4c3b2a",
  full_name: "Ada Lovelace",
  email: "ada@index0.dev",
  is_active: true,
  is_verified: false,
  created_at: "2026-12-16T00:00:00Z",
  updated_at: "2026-12-16T00:00:00Z",
};

function AuthStateHarness() {
  const { status, user, logout } = useAuth();
  return (
    <div>
      <span data-testid="auth-status">{status}</span>
      <span data-testid="auth-email">{user?.email ?? "none"}</span>
      <button type="button" onClick={() => void logout()}>
        Trigger logout
      </button>
    </div>
  );
}

describe("AuthProvider", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    window.localStorage.clear();
  });

  it("handles unauthenticated state cleanly via GET /auth/session", async () => {
    const getSpy = vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { authenticated: false, user: null },
    });

    render(
      <AuthProvider>
        <AuthStateHarness />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("auth-status")).toHaveTextContent(
        "unauthenticated",
      );
    });
    expect(getSpy).toHaveBeenCalledWith("/auth/session");
    expect(screen.getByTestId("auth-email")).toHaveTextContent("none");
    expect(window.localStorage.length).toBe(0);
  });

  it("restores authenticated session via HttpOnly-cookie /auth/session without localStorage JWTs", async () => {
    const getSpy = vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { authenticated: true, user: SAMPLE_USER },
    });

    render(
      <AuthProvider>
        <AuthStateHarness />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("auth-status")).toHaveTextContent(
        "authenticated",
      );
    });
    expect(getSpy).toHaveBeenCalledWith("/auth/session");
    expect(screen.getByTestId("auth-email")).toHaveTextContent("ada@index0.dev");
    expect(window.localStorage.length).toBe(0);
  });

  it("transitions to unauthenticated when /auth/session request fails", async () => {
    vi.spyOn(apiClient, "get").mockRejectedValue(new Error("Service unavailable"));

    render(
      <AuthProvider>
        <AuthStateHarness />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("auth-status")).toHaveTextContent(
        "unauthenticated",
      );
    });
    expect(window.localStorage.length).toBe(0);
  });

  it("calls POST /auth/logout to revoke HttpOnly session cookies and resets state", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { authenticated: true, user: SAMPLE_USER },
    });
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValue({
      status: 204,
      data: undefined,
    });

    render(
      <AuthProvider>
        <AuthStateHarness />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("auth-status")).toHaveTextContent(
        "authenticated",
      );
    });

    await act(async () => {
      screen.getByRole("button", { name: "Trigger logout" }).click();
    });

    expect(postSpy).toHaveBeenCalledWith("/auth/logout");
    expect(screen.getByTestId("auth-status")).toHaveTextContent(
      "unauthenticated",
    );
    expect(screen.getByTestId("auth-email")).toHaveTextContent("none");
  });

  it("resets local authenticated state even if backend logout fails", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { authenticated: true, user: SAMPLE_USER },
    });
    const postSpy = vi
      .spyOn(apiClient, "post")
      .mockRejectedValue(new Error("Network error"));

    render(
      <AuthProvider>
        <AuthStateHarness />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("auth-status")).toHaveTextContent(
        "authenticated",
      );
    });

    await act(async () => {
      screen.getByRole("button", { name: "Trigger logout" }).click();
    });

    expect(postSpy).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("auth-status")).toHaveTextContent(
      "unauthenticated",
    );
  });
});
