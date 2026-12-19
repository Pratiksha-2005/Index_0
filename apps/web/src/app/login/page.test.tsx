import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AxiosError, AxiosHeaders } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import LoginPage from "@/app/login/page";
import { AuthProvider } from "@/context/auth-context";
import { apiClient } from "@/lib/api";
import type { LoginSessionResponse, UserPublic } from "@/lib/auth";

const replaceMock = vi.fn();
let currentSearchParams = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: vi.fn(),
  }),
  useSearchParams: () => currentSearchParams,
}));

const SAMPLE_USER: UserPublic = {
  id: "2f43c3f8-8c2e-4f1b-9a8d-7c6e5d4c3b2a",
  full_name: "Ada Lovelace",
  email: "ada@index0.dev",
  is_active: true,
  is_verified: false,
  created_at: "2026-12-16T00:00:00Z",
  updated_at: "2026-12-16T00:00:00Z",
};

const SAMPLE_LOGIN_SESSION: LoginSessionResponse = {
  authenticated: true,
  user: SAMPLE_USER,
};

describe("LoginPage", () => {
  beforeEach(() => {
    window.localStorage.clear();
    replaceMock.mockReset();
    currentSearchParams = new URLSearchParams();
    vi.restoreAllMocks();
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { authenticated: false, user: null },
    });
  });

  it("renders login form, registration confirmation banner, and sign-up link", async () => {
    currentSearchParams = new URLSearchParams("registered=1");

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
    );

    expect(
      await screen.findByRole("heading", { level: 1, name: "Sign in" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Email address")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Account created successfully. Sign in with your new credentials.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Create account" }),
    ).toHaveAttribute("href", "/register");
  });

  it("logs in via HttpOnly BFF session, leaves localStorage empty, and redirects safely", async () => {
    currentSearchParams = new URLSearchParams("next=//evil.example");

    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValue({
      status: 200,
      data: SAMPLE_LOGIN_SESSION,
    });

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
    );

    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "  ADA@Index0.Dev " },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPassword!123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith("/auth/login", {
        email: "ada@index0.dev",
        password: "StrongPassword!123",
      });
    });

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/dashboard");
    });

    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("shows invalid credentials error and stays on /login without storing tokens", async () => {
    vi.spyOn(apiClient, "post").mockRejectedValue(
      new AxiosError("Unauthorized", "ERR_BAD_REQUEST", undefined, undefined, {
        status: 401,
        statusText: "Unauthorized",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: {
          error: {
            code: "unauthorized",
            message: "Invalid email or password.",
          },
        },
      }),
    );

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
    );

    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "ada@index0.dev" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "wrong-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(
      await screen.findByText("Invalid email or password."),
    ).toBeInTheDocument();
    expect(replaceMock).not.toHaveBeenCalled();
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("prevents duplicate login submissions while request is pending", async () => {
    let resolveLogin!: (value: {
      status: number;
      data: LoginSessionResponse;
    }) => void;
    const postSpy = vi.spyOn(apiClient, "post").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveLogin = resolve;
        }),
    );

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
    );

    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "ada@index0.dev" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPassword!123" },
    });

    const submitButton = screen.getByRole("button", { name: "Sign in" });
    fireEvent.click(submitButton);
    fireEvent.click(submitButton);

    expect(postSpy).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("button", { name: "Signing in..." }),
    ).toBeDisabled();

    resolveLogin({ status: 200, data: SAMPLE_LOGIN_SESSION });

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/dashboard");
    });
  });
});
