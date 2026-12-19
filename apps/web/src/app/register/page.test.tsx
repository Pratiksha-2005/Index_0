import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AxiosError, AxiosHeaders } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import RegisterPage from "@/app/register/page";
import { AuthProvider } from "@/context/auth-context";
import { apiClient } from "@/lib/api";
import type { UserPublic } from "@/lib/auth";

const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: vi.fn(),
  }),
}));

const REGISTERED_USER: UserPublic = {
  id: "2f43c3f8-8c2e-4f1b-9a8d-7c6e5d4c3b2a",
  full_name: "Ada Lovelace",
  email: "ada@index0.dev",
  is_active: true,
  is_verified: false,
  created_at: "2026-12-16T00:00:00Z",
  updated_at: "2026-12-16T00:00:00Z",
};

describe("RegisterPage", () => {
  beforeEach(() => {
    window.localStorage.clear();
    replaceMock.mockReset();
    vi.restoreAllMocks();
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { authenticated: false, user: null },
    });
  });

  it("renders registration fields matching RegisterRequest and validates inputs", async () => {
    const postSpy = vi.spyOn(apiClient, "post");

    render(
      <AuthProvider>
        <RegisterPage />
      </AuthProvider>,
    );

    expect(
      screen.getByRole("heading", { level: 1, name: "Create account" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Full name")).toBeInTheDocument();
    expect(screen.getByLabelText("Email address")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText("Full name is required.")).toBeInTheDocument();
    expect(screen.getByText("Email address is required.")).toBeInTheDocument();
    expect(screen.getByText("Password is required.")).toBeInTheDocument();
    expect(postSpy).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Full name"), {
      target: { value: "Ada Lovelace" },
    });
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "ada@index0.dev" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "a".repeat(73) },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByText("Password must not exceed 72 bytes."),
    ).toBeInTheDocument();
    expect(postSpy).not.toHaveBeenCalled();
  });

  it("submits normalized RegisterRequest, redirects to /login?registered=1, and stores no tokens", async () => {
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValue({
      status: 201,
      data: REGISTERED_USER,
    });

    render(
      <AuthProvider>
        <RegisterPage />
      </AuthProvider>,
    );

    fireEvent.change(screen.getByLabelText("Full name"), {
      target: { value: "  Ada Lovelace  " },
    });
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "  ADA@Index0.Dev  " },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPassword!123" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith("/auth/register", {
        full_name: "Ada Lovelace",
        email: "ada@index0.dev",
        password: "StrongPassword!123",
      });
    });

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login?registered=1");
    });
    expect(window.localStorage.length).toBe(0);
  });

  it("displays backend duplicate email conflict errors safely", async () => {
    vi.spyOn(apiClient, "post").mockRejectedValue(
      new AxiosError("Conflict", "ERR_BAD_REQUEST", undefined, undefined, {
        status: 409,
        statusText: "Conflict",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: {
          error: {
            code: "conflict",
            message: "An account with this email already exists.",
          },
        },
      }),
    );

    render(
      <AuthProvider>
        <RegisterPage />
      </AuthProvider>,
    );

    fireEvent.change(screen.getByLabelText("Full name"), {
      target: { value: "Ada Lovelace" },
    });
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "ada@index0.dev" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPassword!123" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByText("An account with this email already exists."),
    ).toBeInTheDocument();
    expect(replaceMock).not.toHaveBeenCalled();
  });

  it("prevents duplicate submissions while registration request is in flight", async () => {
    let resolveRequest!: (value: { status: number; data: UserPublic }) => void;
    const postSpy = vi.spyOn(apiClient, "post").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveRequest = resolve;
        }),
    );

    render(
      <AuthProvider>
        <RegisterPage />
      </AuthProvider>,
    );

    fireEvent.change(screen.getByLabelText("Full name"), {
      target: { value: "Ada Lovelace" },
    });
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "ada@index0.dev" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPassword!123" },
    });

    const submitButton = screen.getByRole("button", { name: "Create account" });
    fireEvent.click(submitButton);
    fireEvent.click(submitButton);

    expect(postSpy).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("button", { name: "Creating account..." }),
    ).toBeDisabled();

    resolveRequest({ status: 201, data: REGISTERED_USER });

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login?registered=1");
    });
  });
});
