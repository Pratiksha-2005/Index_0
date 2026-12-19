import { apiClient } from "@/lib/api";

export const MIN_PASSWORD_LENGTH = 8;
export const MAX_BCRYPT_PASSWORD_BYTES = 72;
export const MAX_LOGIN_PASSWORD_LENGTH = 256;
export const DEFAULT_POST_LOGIN_PATH = "/dashboard";

const EMAIL_REGEX =
  /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;

export interface RegisterRequest {
  full_name: string;
  email: string;
  password: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface UserPublic {
  id: string;
  full_name: string;
  email: string;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
  updated_at: string;
}

export interface LoginSessionResponse {
  authenticated: boolean;
  user: UserPublic;
}

export interface SessionStatusResponse {
  authenticated: boolean;
  user: UserPublic | null;
}

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

export interface RegisterFieldErrors {
  full_name?: string;
  email?: string;
  password?: string;
}

export interface LoginFieldErrors {
  email?: string;
  password?: string;
}

export function normalizeEmail(email: string): string {
  return email.trim().toLowerCase();
}

export function validateEmail(email: string): string | null {
  const normalized = normalizeEmail(email);
  if (!normalized) {
    return "Email address is required.";
  }
  if (normalized.length > 320 || !EMAIL_REGEX.test(normalized)) {
    return "Enter a valid email address.";
  }
  const [localPart, domainPart] = normalized.split("@", 2);
  if (
    !localPart ||
    !domainPart ||
    localPart.length > 64 ||
    domainPart.length > 255 ||
    localPart.includes("..")
  ) {
    return "Enter a valid email address.";
  }
  return null;
}

export function getUtf8ByteLength(value: string): number {
  return new TextEncoder().encode(value).length;
}

export function validateRegisterInput(
  input: RegisterRequest,
): RegisterFieldErrors {
  const errors: RegisterFieldErrors = {};

  const trimmedName = input.full_name.trim();
  if (!trimmedName) {
    errors.full_name = "Full name is required.";
  } else if (trimmedName.length > 255) {
    errors.full_name = "Full name must not exceed 255 characters.";
  }

  const emailError = validateEmail(input.email);
  if (emailError) {
    errors.email = emailError;
  }

  if (!input.password.trim()) {
    errors.password = "Password is required.";
  } else if (input.password.length < MIN_PASSWORD_LENGTH) {
    errors.password = `Password must be at least ${MIN_PASSWORD_LENGTH} characters.`;
  } else if (getUtf8ByteLength(input.password) > MAX_BCRYPT_PASSWORD_BYTES) {
    errors.password = `Password must not exceed ${MAX_BCRYPT_PASSWORD_BYTES} bytes.`;
  }

  return errors;
}

export function validateLoginInput(input: LoginRequest): LoginFieldErrors {
  const errors: LoginFieldErrors = {};

  const emailError = validateEmail(input.email);
  if (emailError) {
    errors.email = emailError;
  }

  if (!input.password) {
    errors.password = "Password is required.";
  } else if (input.password.length > MAX_LOGIN_PASSWORD_LENGTH) {
    errors.password = `Password must not exceed ${MAX_LOGIN_PASSWORD_LENGTH} characters.`;
  }

  return errors;
}

export function sanitizeRedirectPath(
  candidate: string | null | undefined,
  fallback: string = DEFAULT_POST_LOGIN_PATH,
): string {
  if (!candidate) {
    return fallback;
  }
  const trimmed = candidate.trim();
  if (
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//") ||
    trimmed.startsWith("/\\")
  ) {
    return fallback;
  }
  const pathnameOnly = trimmed.split("?")[0]?.split("#")[0] ?? "";
  if (pathnameOnly === "/login" || pathnameOnly === "/register") {
    return fallback;
  }
  return trimmed;
}

export async function registerUser(
  payload: RegisterRequest,
): Promise<UserPublic> {
  const body: RegisterRequest = {
    full_name: payload.full_name.trim(),
    email: normalizeEmail(payload.email),
    password: payload.password,
  };
  const response = await apiClient.post<UserPublic>("/auth/register", body);
  return response.data;
}

export async function loginUser(
  payload: LoginRequest,
): Promise<LoginSessionResponse> {
  const body: LoginRequest = {
    email: normalizeEmail(payload.email),
    password: payload.password,
  };
  const response = await apiClient.post<LoginSessionResponse>(
    "/auth/login",
    body,
  );
  return response.data;
}

export async function fetchSession(): Promise<SessionStatusResponse> {
  const response = await apiClient.get<SessionStatusResponse>("/auth/session");
  return response.data;
}

export async function fetchCurrentUser(): Promise<UserPublic> {
  const response = await apiClient.get<UserPublic>("/auth/me");
  return response.data;
}

export async function logoutSession(): Promise<void> {
  await apiClient.post("/auth/logout");
}
