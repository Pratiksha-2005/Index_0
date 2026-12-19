"use client";

import { Suspense, useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AuthCard } from "@/components/auth/AuthCard";
import { PasswordInput } from "@/components/auth/PasswordInput";
import { useAuth } from "@/context/auth-context";
import { normalizeApiError } from "@/lib/api";
import {
  DEFAULT_POST_LOGIN_PATH,
  sanitizeRedirectPath,
  validateLoginInput,
  type LoginFieldErrors,
} from "@/lib/auth";

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { login, status } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<LoginFieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const isSubmittingRef = useRef(false);
  const redirectedRef = useRef(false);

  const isRegistered = searchParams.get("registered") === "1";
  const nextPath = sanitizeRedirectPath(
    searchParams.get("next"),
    DEFAULT_POST_LOGIN_PATH,
  );

  useEffect(() => {
    if (status === "authenticated" && !redirectedRef.current) {
      redirectedRef.current = true;
      router.replace(nextPath);
    }
  }, [nextPath, router, status]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmittingRef.current) {
      return;
    }

    setFormError(null);
    const errors = validateLoginInput({ email, password });
    setFieldErrors(errors);

    if (Object.keys(errors).length > 0) {
      return;
    }

    isSubmittingRef.current = true;
    setIsSubmitting(true);

    try {
      await login({ email, password });
      if (!redirectedRef.current) {
        redirectedRef.current = true;
        router.replace(nextPath);
      }
    } catch (error) {
      const normalized = normalizeApiError(error);
      if (normalized.status === 401) {
        setFormError(normalized.message || "Invalid email or password.");
      } else {
        setFormError(normalized.message);
      }
    } finally {
      isSubmittingRef.current = false;
      setIsSubmitting(false);
    }
  }

  return (
    <AuthCard
      title="Sign in"
      subtitle="Authenticate with your INDEX_0 credentials."
      footerText="Need an account?"
      footerLinkLabel="Create account"
      footerLinkHref="/register"
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {isRegistered && !formError ? (
          <div
            role="status"
            className="rounded-lg border border-emerald-500/40 bg-emerald-950/40 px-3.5 py-2.5 text-sm text-emerald-200"
          >
            Account created successfully. Sign in with your new credentials.
          </div>
        ) : null}

        {formError ? (
          <div
            role="alert"
            className="rounded-lg border border-rose-500/40 bg-rose-950/50 px-3.5 py-2.5 text-sm text-rose-200"
          >
            {formError}
          </div>
        ) : null}

        <div>
          <label
            htmlFor="login-email"
            className="block text-sm font-medium text-slate-200"
          >
            Email address
          </label>
          <input
            id="login-email"
            name="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="ada@index0.dev"
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.email)}
            aria-describedby={fieldErrors.email ? "login-email-error" : undefined}
            className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/30 disabled:cursor-not-allowed disabled:opacity-60"
          />
          {fieldErrors.email ? (
            <p
              id="login-email-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-400"
            >
              {fieldErrors.email}
            </p>
          ) : null}
        </div>

        <PasswordInput
          id="login-password"
          name="password"
          label="Password"
          value={password}
          onChange={setPassword}
          autoComplete="current-password"
          placeholder="Enter your password"
          error={fieldErrors.password}
          disabled={isSubmitting}
        />

        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/50 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isSubmitting ? "Signing in..." : "Sign in"}
        </button>
      </form>
    </AuthCard>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <main
          role="status"
          aria-live="polite"
          className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center px-6 py-12 text-center"
        >
          <p className="text-sm text-slate-300">Loading sign-in form...</p>
        </main>
      }
    >
      <LoginFormContent />
    </Suspense>
  );
}
