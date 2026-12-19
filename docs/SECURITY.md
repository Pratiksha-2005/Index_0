# INDEX_0 — Security Policy & Practices

> **Status:** Phase 0–2 Foundation & Web BFF Security Implemented  
> **Scope:** Documents implemented Phase 0–2 security controls alongside planned application security measures.

---

## 1. Environment Variables & Secret Hygiene

- **Git Exclusion:** `.gitignore` ignores `.env` and `.env.*` while preserving `!.env.example` and `!.env.*.example`.
- **Template Discipline:** `.env.example` and `apps/web/.env.example` contain only non-secret placeholders. Real credentials must reside only in local `.env` files or secret stores.
- **Server-Only vs. Browser-Public Variables:**
  - **Server-only (never `NEXT_PUBLIC_`):** `APP_SECRET_KEY`, `DATABASE_URL`, `DATABASE_TEST_URL`, `REDIS_URL`, `INDEX0_BACKEND_API_URL`, `INDEX0_ALLOWED_ORIGINS`, `INDEX0_COOKIE_SECURE`, `INDEX0_TRUST_PROXY`.
  - **Browser-public:** `NEXT_PUBLIC_APP_NAME` and legacy/E2E fallback `NEXT_PUBLIC_API_BASE_URL` (browser requests target same-origin `/api/v1`).
- **Automated CI Hygiene Check:** `.github/workflows/ci.yml` verifies `.env.example` exists and `.env` is untracked and ignored by `.gitignore`.

---

## 2. Database & Cache Hardening

- **No Hardcoded Secrets in Compose:** `infrastructure/docker/docker-compose.yml` interpolates `INDEX0_DB_PASSWORD` and `INDEX0_REDIS_PASSWORD`.
- **Redis Authentication & Fail-Closed Revocation:** `index0-redis` enforces `--requirepass` and binds strictly to `127.0.0.1:6379`. JWT revocation checks in `backend/app/modules/auth/revocation.py` fail closed (`503 Service Unavailable`) if Redis is unavailable.
- **Container & Network Isolation:** Services run on `index0_network` with dedicated named volumes (`index0_postgres_data`, `index0_redis_data`) and port `5433:5432` for PostgreSQL.

---

## 3. Authentication, BFF Cookies & CSRF Controls (Implemented)

| Control Area | Implemented Behavior | Status |
| :--- | :--- | :--- |
| **Password Hashing** | `passlib` / `bcrypt` with explicit 72-byte input cap and constant-time uniform `401` login failures | **Confirmed** |
| **JWT & Token Revocation** | HS256 access (`30m` default) and refresh (`7d` default) tokens with required `jti`, `sub`, `exp`, `type`; Redis-backed namespaced revocation on logout; valid refresh tokens still revoke if an accompanying access token has expired | **Confirmed** |
| **Next.js BFF Cookie Storage** | Browser JS never reads or stores JWTs (`localStorage`/`sessionStorage`/React state hold zero tokens). `/api/v1/auth/login` stores tokens in `HttpOnly`, `SameSite=Lax` cookies: `index0_access_token` (`Path=/`) and `index0_refresh_token` (`Path=/api/v1/auth`) | **Confirmed** |
| **HTTPS Cookie Flag** | `INDEX0_COOKIE_SECURE=true` forces `Secure` cookies in production HTTPS; unset allows HTTP on `localhost` dev while honoring `x-forwarded-proto=https` / `https:` URLs | **Confirmed** |
| **CSRF Defense** | All unsafe BFF routes (`POST`, `PUT`, `PATCH`, `DELETE`) enforce double-submit `index0_csrf_token` cookie + `X-CSRF-Token` header (`crypto.timingSafeEqual`) and `Origin`/`Referer` matching server-configured `INDEX0_ALLOWED_ORIGINS` / `APP_BASE_URL` (ignoring arbitrary `X-Forwarded-*` headers unless `INDEX0_TRUST_PROXY=true`) | **Confirmed** |
| **BFF SSRF & Traversal Guard** | `/api/v1/[...path]` validates path segments, enforces UUID-scoped organization/project allowlists and HTTP methods, and targets only server-configured `INDEX0_BACKEND_API_URL` | **Confirmed** |
| **Logout Resilience** | BFF `/api/v1/auth/logout` clears all auth/CSRF cookies even when backend revocation fails, and returns non-2xx (`4xx`/`5xx`) whenever server-side revocation is not confirmed | **Confirmed** |
| **CLI / Extension Auth** | FastAPI endpoints preserve `Authorization: Bearer <jwt>` and direct `TokenResponse` compatibility | **Confirmed** |
| **Multi-Tenant Authorization** | Server-derived `actor_user_id`, active membership checks (`OWNER`/`ADMIN`/`MEMBER`), parent-organization row locks (`FOR UPDATE`), and cross-tenant isolation (`403` nonmember / `404` cross-tenant project) | **Confirmed** |
| **FastAPI CORS** | Explicit origin allowlist from `settings.APP_BASE_URL` (`allow_credentials=False`, no wildcards) | **Confirmed** |

### Production HTTPS Deployment Requirements
1. Serve `apps/web` behind TLS (`https://`) and set `INDEX0_COOKIE_SECURE=true`.
2. Set `INDEX0_ALLOWED_ORIGINS` (or `APP_BASE_URL`) explicitly to the deployed frontend HTTPS origin(s).
3. Keep `INDEX0_TRUST_PROXY=false` unless deployed behind a trusted reverse proxy that strips/overwrites client `X-Forwarded-Host` and `X-Forwarded-Proto` headers.
4. Keep `INDEX0_BACKEND_API_URL` pointed to the private/internal FastAPI backend URL (server-to-server).

---

## 4. Planned Security Controls (Not Yet Implemented)

| Control Area | Planned Approach | Status |
| :--- | :--- | :--- |
| **Refresh Token Rotation** | Single-use rotating refresh tokens with reuse detection | **Planned (Phase 3+)** |
| **Webhook Verification** | Cryptographic signature verification for GitHub webhooks (`GITHUB_WEBHOOK_SECRET`) | **Planned** |
| **Execution Sandbox Isolation** | Resource-limited Docker execution for untrusted repository code (`SANDBOX_*`) | **Planned / TBD** |
| **Approval Gates & Rate Limiting** | Human approval enforcement for code remediation; Redis rate limiting | **Planned / TBD** |

---

## 5. Secure Development Practices

1. **Never commit `.env`, API keys, JWT secrets, or GitHub private keys.** Check `git status --short` before staging commits.
2. **Never print or log secrets** in terminal output, application logs, or CI workflows.
3. **Keep `backend/uv.lock` and `pnpm-lock.yaml` updated cleanly** when intentionally changing dependencies.
4. **Verify URI encoding** when passwords with special characters are placed in connection URLs (`DATABASE_URL`, `DATABASE_TEST_URL`, `REDIS_URL`).
