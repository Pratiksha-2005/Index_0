"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { AuthCard } from "@/components/auth/AuthCard";
import { PasswordInput } from "@/components/auth/PasswordInput";
import { useAuth } from "@/context/auth-context";
import { normalizeApiError } from "@/lib/api";
import {
  DEFAULT_POST_LOGIN_PATH,
  MAX_BCRYPT_PASSWORD_BYTES,
  MIN_PASSWORD_LENGTH,
  validateRegisterInput,
  type RegisterFieldErrors,
} from "@/lib/auth";

export default function RegisterPage() {
  const router = useRouter();
  const { register, status } = useAuth();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<RegisterFieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const isSubmittingRef = useRef(false);
  const redirectedRef = useRef(false);

  useEffect(() => {
    if (status === "authenticated" && !redirectedRef.current) {
      redirectedRef.current = true;
      router.replace(DEFAULT_POST_LOGIN_PATH);
    }
  }, [router, status]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmittingRef.current) {
      return;
    }

    setFormError(null);
    const errors = validateRegisterInput({
      full_name: fullName,
      email,
      password,
    });
    setFieldErrors(errors);

    if (Object.keys(errors).length > 0) {
      return;
    }

    isSubmittingRef.current = true;
    setIsSubmitting(true);

    try {
      await register({
        full_name: fullName,
        email,
        password,
      });
      redirectedRef.current = true;
      router.replace("/login?registered=1");
    } catch (error) {
      const normalized = normalizeApiError(error);
      setFormError(normalized.message);
    } finally {
      isSubmittingRef.current = false;
      setIsSubmitting(false);
    }
  }

  return (
    <AuthCard
      title="Create account"
      subtitle="Register an INDEX_0 operator account to continue."
      footerText="Already have an account?"
      footerLinkLabel="Sign in"
      footerLinkHref="/login"
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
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
            htmlFor="register-full-name"
            className="block text-sm font-medium text-slate-200"
          >
            Full name
          </label>
          <input
            id="register-full-name"
            name="full_name"
            type="text"
            autoComplete="name"
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            placeholder="Ada Lovelace"
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.full_name)}
            aria-describedby={
              fieldErrors.full_name ? "register-full-name-error" : undefined
            }
            className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/30 disabled:cursor-not-allowed disabled:opacity-60"
          />
          {fieldErrors.full_name ? (
            <p
              id="register-full-name-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-400"
            >
              {fieldErrors.full_name}
            </p>
          ) : null}
        </div>

        <div>
          <label
            htmlFor="register-email"
            className="block text-sm font-medium text-slate-200"
          >
            Email address
          </label>
          <input
            id="register-email"
            name="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="ada@index0.dev"
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.email)}
            aria-describedby={
              fieldErrors.email ? "register-email-error" : undefined
            }
            className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/30 disabled:cursor-not-allowed disabled:opacity-60"
          />
          {fieldErrors.email ? (
            <p
              id="register-email-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-400"
            >
              {fieldErrors.email}
            </p>
          ) : null}
        </div>

        <PasswordInput
          id="register-password"
          name="password"
          label="Password"
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          placeholder="Minimum 8 characters"
          hint={`Must be ${MIN_PASSWORD_LENGTH} characters minimum and at most ${MAX_BCRYPT_PASSWORD_BYTES} bytes.`}
          error={fieldErrors.password}
          disabled={isSubmitting}
        />

        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/50 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isSubmitting ? "Creating account..." : "Create account"}
        </button>
      </form>
    </AuthCard>
  );
}
