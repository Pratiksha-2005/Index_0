# INDEX_0 — API Specification (Planned)

> **Status:** Planned (No API application code or endpoints exist yet in `backend/app/api/`.)  
> **Framework:** FastAPI (`fastapi` and `uvicorn[standard]` are configured in `backend/pyproject.toml`).

---

## 1. Current State vs. Planned API

- **Confirmed (Phase 0):**
  - Directory scaffold `backend/app/api/v1/endpoints/` exists.
  - `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `python-jose[cryptography]`, `passlib[bcrypt]`, `python-multipart`, and `httpx` are declared in `backend/pyproject.toml` and locked in `backend/uv.lock`.
  - `.env.example` defines `API_BASE_URL=http://localhost:8000` (backend) and `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` / `WXT_API_BASE_URL=http://localhost:8000` (clients).
- **Not Yet Implemented:**
  - `backend/app/main.py`, routers, schemas, dependencies, middleware, and endpoints do not exist yet.

---

## 2. Planned API Structure & Versioning

- **Versioning Strategy (Planned):** URL path versioning rooted at `/api/v1` (aligned with `backend/app/api/v1/endpoints/`).
- **OpenAPI / Contract Generation (Planned):** FastAPI will expose OpenAPI schema definitions, with shared client/server contracts intended for `packages/api-contracts/` (**Planned / TBD**).
- **Interactive Documentation (Planned):** FastAPI Swagger UI (`/docs`) and ReDoc (`/redoc`) availability in non-production environments (**TBD** on environment gating).

---

## 3. Planned Request, Response & Error Conventions

All details below are **Planned / TBD** until Phase 1 API implementation:

- **Media Type:** `application/json; charset=utf-8` (with `multipart/form-data` where file uploads are required, supported by `python-multipart`).
- **Validation:** Request payloads, query parameters, and response models will be validated via Pydantic v2 schemas (`pydantic`).
- **Naming Conventions:** JSON field casing (`snake_case` vs `camelCase` serialization aliases) and pagination envelope format (`limit`/`offset` vs cursor-based) are **TBD**.
- **Error Envelope:** Standardized structured error responses (e.g., error code, human-readable message, request/trace ID, and field validation details) are **TBD**.
- **Tracing & Correlation:** Request correlation IDs and OpenTelemetry trace propagation (`app/observability/`) are **TBD**.

---

## 4. Planned Authentication & Authorization

- **Authentication Mechanism (Planned):** JWT bearer authentication (`JWT_ALGORITHM=HS256`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30`, `JWT_REFRESH_TOKEN_EXPIRE_DAYS=7` in `.env.example`; `python-jose[cryptography]` and `passlib[bcrypt]` in `backend/pyproject.toml`).
- **OAuth / GitHub Integration (Planned):** GitHub App and OAuth placeholders (`GITHUB_APP_*`, `GITHUB_WEBHOOK_SECRET`) are present in `.env.example`; callback routes and webhook verification handlers are **Planned / TBD**.
- **Authorization Model:** Role-based or resource-scoped access control (especially around repository access and remediation approval gates) is **TBD**.

---

## 5. Planned Endpoint Domains (Not Implemented)

No endpoints are currently implemented. Planned functional domains aligned with the backend scaffold (`backend/app/`) include:
- **Health & Readiness:** Service, PostgreSQL, and Redis health checks (**Planned** for Phase 1).
- **Authentication & Sessions:** Login, token refresh, and user session management (**Planned / TBD**).
- **Repositories & Scans:** Repository registration, scan triggers, and status queries (**Planned / TBD**).
- **Findings, Reviews & Remediation:** Security findings, AI review results, and human-approval-gated patch workflows (**Planned / TBD**).
- **Webhooks:** Inbound GitHub webhook ingestion (**Planned / TBD**).
