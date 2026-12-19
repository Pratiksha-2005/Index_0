# INDEX_0 — API Specification

> **Status:** Phase 1 & Phase 2 Core Implemented (`health`, `auth`, `organizations`, `projects`, and Next.js Web BFF)  
> **Frameworks:** FastAPI (`backend/`) and Next.js 15 App Router BFF (`apps/web/src/app/api/v1/`)

---

## 1. API Surfaces & Request Flow

INDEX_0 exposes a FastAPI REST API rooted at `/api/v1` (plus `/health` at root) and a same-origin Next.js BFF proxy for browser sessions:

- **Direct Backend API (CLI, Browser Extension, Automated API Clients):**
  - Base URL: `${API_BASE_URL}/api/v1` (default `http://localhost:8000/api/v1`)
  - Authenticates with standard `Authorization: Bearer <access_token>` headers.
- **Browser Web Control Plane (Next.js BFF Flow):**
  - Browser JS (`apps/web/src/lib/api.ts`) sends all requests to **same-origin** `/api/v1/*` with `withCredentials: true` and never reads or stores JWTs in JavaScript, `localStorage`, `sessionStorage`, or React state.
  - Dedicated Next.js auth route handlers (`/api/v1/auth/csrf`, `/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/auth/session`, `/api/v1/auth/refresh`, `/api/v1/auth/me`, `/api/v1/auth/logout`) and the strict allowlisted catch-all proxy (`/api/v1/[...path]`) forward requests server-to-server to `INDEX0_BACKEND_API_URL` (server-only env, fallback `NEXT_PUBLIC_API_BASE_URL`), translating `HttpOnly` access cookies into `Authorization: Bearer` headers.

---

## 2. Implemented Endpoints

### System
- `GET /health` — Backend liveness check returning `{"status": "ok"}`.

### Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/register` — Creates a user account (`is_active=True`, `is_verified=False`), rejects unknown/privileged fields, enforces bcrypt's 72-byte password cap, returns `201 Created` (`UserPublic`, never `hashed_password`).
- `POST /api/v1/auth/login` — FastAPI returns `TokenResponse` (`access_token`, `refresh_token`, `token_type="bearer"`). Next.js BFF validates both tokens, fetches `/auth/me`, sets `HttpOnly` cookies + a fresh CSRF cookie, and returns `200 OK` with `{"authenticated": true, "user": <UserPublic>}` (returning `502` if backend omits/malforms tokens on HTTP `200`).
- `POST /api/v1/auth/refresh` — FastAPI validates an unrevoked refresh token and returns `AccessTokenResponse` (`access_token`). Next.js BFF reads the `HttpOnly` `index0_refresh_token` cookie, exchanges it with FastAPI, updates `index0_access_token`, and returns `{"authenticated": true}` (`401` and clears cookies on invalid/revoked token).
- `POST /api/v1/auth/logout` — FastAPI revokes the `refresh_token` in Redis (and any valid un-expired `Bearer` `access_token`, while still revoking the valid `refresh_token` if the accompanying access token has already expired) and returns `204 No Content`. Next.js BFF always clears `index0_access_token`, `index0_refresh_token`, and `index0_csrf_token`; it returns `204` only when backend revocation succeeds (`2xx`) and returns `4xx`/`5xx` (`503` if unreachable) when server-side revocation could not be confirmed.
- `GET /api/v1/auth/me` — Returns authenticated active `UserPublic`.
- **BFF-only session helpers:**
  - `GET /api/v1/auth/csrf` — Issues `index0_csrf_token` if absent and returns `{"csrfReady": true}`.
  - `GET /api/v1/auth/session` — Restores browser session from cookies (transparently refreshing via `index0_refresh_token` if `index0_access_token` expired) and returns `{"authenticated": boolean, "user": UserPublic | null}`.

### Organizations & Memberships (`/api/v1/organizations`)
- `POST /api/v1/organizations` — Create organization + initial `OWNER` membership (`201`).
- `GET /api/v1/organizations` — List organizations where caller is an active member (`200`).
- `GET /api/v1/organizations/{organization_id}` — Get organization details (`OWNER`/`ADMIN`/`MEMBER`, `200`).
- `PATCH /api/v1/organizations/{organization_id}` — Update organization (`OWNER`/`ADMIN`, `200`).
- `GET /api/v1/organizations/{organization_id}/members` — List memberships (`OWNER`/`ADMIN`/`MEMBER`, `200`).
- `POST /api/v1/organizations/{organization_id}/members` — Add member (`OWNER` can add `ADMIN`/`MEMBER`; `ADMIN` can add `MEMBER` only, `201`).
- `PATCH /api/v1/organizations/{organization_id}/members/{user_id}` — Update role (`OWNER` only; cannot modify/demote `OWNER`, `200`).
- `DELETE /api/v1/organizations/{organization_id}/members/{user_id}` — Remove member (`OWNER` removes `ADMIN`/`MEMBER`; `ADMIN` removes `MEMBER` only; cannot remove `OWNER`, `204`).

### Projects (`/api/v1/organizations/{organization_id}/projects`)
- `POST /api/v1/organizations/{organization_id}/projects` — Create project (`OWNER`/`ADMIN`, `201`).
- `GET /api/v1/organizations/{organization_id}/projects` — List organization-scoped projects (`OWNER`/`ADMIN`/`MEMBER`, `200`).
- `GET /api/v1/organizations/{organization_id}/projects/{project_id}` — Retrieve organization-scoped project (`OWNER`/`ADMIN`/`MEMBER`, `200`).
- `PATCH /api/v1/organizations/{organization_id}/projects/{project_id}` — Update project (`OWNER`/`ADMIN`, `200`).
- `DELETE /api/v1/organizations/{organization_id}/projects/{project_id}` — Delete project (`OWNER`/`ADMIN`, `204`).

---

## 3. Request, Validation & Error Conventions

- **Media Type:** `application/json`
- **Validation:** Pydantic v2 schemas (`extra="forbid"` on auth, organization, and project mutations) on FastAPI; strict UUID/method allowlisting in the Next.js catch-all proxy (`/api/v1/[...path]`).
- **Error Envelope:** Custom domain exceptions (`INDEX0Error`) return `{"error": {"code": "...", "message": "..."}}`. Next.js BFF also emits `{"error": {"code": "...", "message": "..."}}` for CSRF (`403`), missing session (`401`), malformed JSON (`400`), disallowed proxy routes (`404`), malformed login token payloads (`502`), and backend outages (`503`).
- **CSRF Protection (Browser BFF):** All mutating BFF requests (`POST`, `PUT`, `PATCH`, `DELETE`) require same-origin `Origin` (or `Referer` fallback) matching server-configured `INDEX0_ALLOWED_ORIGINS` / `APP_BASE_URL` AND matching double-submit `index0_csrf_token` cookie + `X-CSRF-Token` header (`403` on failure).

---

## 4. Planned Endpoint Domains (Not Yet Implemented)

- **GitHub OAuth & Webhooks:** Callback routes and webhook handlers (`GITHUB_APP_*`, `GITHUB_WEBHOOK_SECRET`) (**Planned**).
- **Repositories & Scans:** Repository registration, scan triggers, and status queries (**Planned / Phase 3+**).
- **Findings, Reviews & Remediation:** Security findings, AI review results, and human-approval-gated patch workflows (**Planned / Phase 3+**).
- **Shared Contracts:** Generated TypeScript client contracts under `packages/api-contracts/` (**Planned**).
