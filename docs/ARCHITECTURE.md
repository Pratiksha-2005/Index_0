# INDEX_0 — System Architecture

> **Status:** Phase 2 Web Control Plane & BFF Foundation Implemented  
> **Conventions:** This document separates **Confirmed (Implemented in Phases 0–2)** components from **Planned** and **TBD** components.

---

## 1. Monorepo Overview

INDEX_0 uses a unified monorepo rooted at `Index_0/` combining:
- **TypeScript / JavaScript workspaces** managed by `pnpm` (`9.15.9`) and orchestrated by `Turborepo` (`^2.3.0`, locked `2.11.14` in `pnpm-lock.yaml`).
- **Python backend & CLI directories** managed independently from Node via `uv` (`pyproject.toml` + `uv.lock`).
- **Infrastructure, CI, and documentation** co-located at the repository root.

### Top-Level Directory Layout

```text
Index_0/
├── .github/workflows/ci.yml      # Confirmed: Phase 0 GitHub Actions CI workflow
├── apps/
│   ├── web/                      # Confirmed: Next.js 15 web control plane + BFF
│   ├── extension/                # Planned: TypeScript browser extension (currently empty)
│   └── cli/                      # Planned: Python CLI application (currently empty)
├── backend/
│   ├── pyproject.toml            # Confirmed: Python 3.11+ / uv / Hatchling / Ruff / Pytest config
│   ├── .python-version           # Confirmed: Pinned to 3.13.9
│   ├── uv.lock                   # Confirmed: Locked backend dependency graph
│   ├── app/
│   │   ├── core/                 # Confirmed: App settings, logging, exceptions, password/JWT security
│   │   ├── api/v1/endpoints/     # Confirmed: FastAPI v1 health, auth, organization, and project routes
│   │   ├── db/                   # Confirmed: SQLAlchemy Base/sessions & lazy async Redis client
│   │   ├── modules/              # Confirmed: users, auth, organizations, projects modules
│   │   ├── agents/               # Planned: AI agent orchestration
│   │   ├── engines/              # Planned: Security, vulnerability & review engines
│   │   ├── workers/              # Planned: Asynchronous background workers
│   │   └── observability/        # Planned: Telemetry, tracing & metrics
│   ├── migrations/               # Confirmed: Alembic migrations (0001–0003)
│   └── tests/                    # Confirmed: Backend unit, API, CORS & tenant-isolation tests
├── packages/
│   ├── api-contracts/            # Planned: Shared API contracts (currently empty)
│   ├── shared-types/             # Planned: Shared TypeScript types (currently empty)
│   ├── eslint-config/            # Planned: Shared ESLint rules (currently empty)
│   └── tsconfig/                 # Planned: Shared TypeScript configs (currently empty)
├── infrastructure/
│   ├── docker/docker-compose.yml # Confirmed: Local PostgreSQL 16 + Redis 7 services
│   ├── compose/                  # Planned: Additional Compose definitions (currently empty)
│   ├── monitoring/               # Planned: Observability configs (currently empty)
│   ├── scripts/                  # Planned: Operational scripts (currently empty)
│   └── deployment/               # Planned: Deployment manifests (currently empty)
└── docs/
    └── ADR/                      # Planned: Architecture Decision Records (currently empty)
```

---

## 2. Architecture Diagram

```mermaid
flowchart TD
    subgraph Clients["Client Applications"]
        Web["apps/web (Next.js UI + BFF Proxy - Confirmed)"]
        Ext["apps/extension (TypeScript / WXT - Planned)"]
        CLI["apps/cli (Python CLI - Planned)"]
    end

    subgraph Packages["Shared Packages (Planned)"]
        Contracts["packages/api-contracts"]
        Types["packages/shared-types"]
    end

    subgraph Backend["backend/ (Python 3.13 / FastAPI)"]
        API["app/api/v1 (Health, Auth, Orgs, Projects - Confirmed)"]
        Core["app/core & app/modules (Security, Auth, Orgs, Projects - Confirmed)"]
        Engines["app/engines (Security & Review - Planned)"]
        Agents["app/agents (Orchestration & Remediation - Planned)"]
        Workers["app/workers (Async Jobs - Planned)"]
        DBLayer["app/db (SQLAlchemy + Redis - Confirmed)"]
    end

    subgraph Infra["infrastructure/docker/docker-compose.yml (Confirmed)"]
        PG["index0-postgres (pgvector/pg16, 5433:5432)"]
        RD["index0-redis (redis:7-alpine, 127.0.0.1:6379:6379)"]
    end

    Web -->|"Same-origin HttpOnly Cookie + CSRF -> Server BFF Bearer"| API
    Ext --> API
    CLI --> API
    Web -.-> Contracts
    Web -.-> Types
    Ext -.-> Contracts
    Ext -.-> Types
    API --> Core
    Core --> Engines
    Core --> Agents
    Core --> DBLayer
    Workers --> Engines
    Workers --> Agents
    Workers --> DBLayer
    DBLayer --> PG
    DBLayer --> RD
```

---

## 3. Component & Tooling Roles

### Implemented vs. Planned Status

| Component | Current Status | Role in INDEX_0 |
| :--- | :--- | :--- |
| **Root Monorepo (`package.json`, `pnpm-workspace.yaml`, `turbo.json`, `.npmrc`)** | **Confirmed** | Defines private workspace `index-0` (`pnpm@9.15.9`, Node `>=22`), Turborepo 2.x tasks (`build`, `lint`, `test`, `dev`), and Windows-safe pnpm defaults. |
| **Task Runners (`Makefile`, `make.ps1`)** | **Confirmed** | Cross-platform task runners (`install`, `lint`, `test`, `dev`, `down`, `clean`) that guard against uninitialized apps/configs. |
| **Backend Environment (`backend/pyproject.toml`, `backend/uv.lock`, `backend/.python-version`)** | **Confirmed** | Configures `index-0-backend` with `uv`, Hatchling, Python `3.13.9` (`requires-python >= 3.11`), Ruff, Pytest, FastAPI, SQLAlchemy, Alembic, `psycopg[binary]`, and `redis`. |
| **Local Data Infrastructure (`infrastructure/docker/docker-compose.yml`)** | **Confirmed** | Runs isolated `index0-postgres` (`postgres:16-alpine`) and `index0-redis` (`redis:7-alpine`) containers on `index0_network` with dedicated named volumes. |
| **CI Pipeline (`.github/workflows/ci.yml`)** | **Confirmed** | Validates backend `uv sync --locked`, root `pnpm install --frozen-lockfile`, Docker Compose syntax, and repository hygiene (`.env` untracked/ignored). |
| **FastAPI Application (`backend/app/*`, `backend/migrations/*`, `backend/tests/*`)** | **Confirmed (Phase 1)** | Implements `/health`, JWT/Redis auth, organizations, memberships, projects, tenant isolation, Alembic migrations (`0001`–`0003`), and explicit CORS; engines/agents/workers remain **Planned**. |
| **Next.js Website & BFF (`apps/web/`)** | **Confirmed (Phase 2)** | Next.js 15 App Router UI (`/register`, `/login`, `/dashboard`, `/dashboard/projects`) plus server-side BFF (`/api/v1/auth/*`, `/api/v1/[...path]`) using `HttpOnly` `SameSite=Lax` cookies, double-submit CSRF + `Origin` checks, and `INDEX0_BACKEND_API_URL`. |
| **Browser Extension (`apps/extension/`)** | **Planned** | TypeScript browser extension (`WXT_API_BASE_URL` placeholder in `.env.example`; `.wxt/` output in `turbo.json` and `.gitignore`). |
| **Python CLI (`apps/cli/`)** | **Planned** | Command-line interface for developer and CI workflows. |
| **Shared Packages (`packages/*`)** | **Planned** | Shared API contracts, TypeScript domain types, ESLint config, and TSConfig presets across JS/TS apps. |
| **Sandbox & Observability (`infrastructure/monitoring/`, `app/observability/`)** | **Planned / TBD** | Isolated code execution sandbox (`SANDBOX_*` env placeholders) and OpenTelemetry/Prometheus telemetry. |

### Tooling Responsibilities
- **pnpm (`9.15.9`):** Fast, strict content-addressable package manager for `apps/*` and `packages/*` with `node-linker=isolated` and `virtual-store-dir-max-length=120` in `.npmrc`.
- **Turborepo (`2.x`):** Orchestrates `build` (with `^build` upstream dependency ordering), `lint` (`^lint`), `test` (`^build`), and uncached persistent `dev` tasks across JS/TS packages.
- **uv (`0.13.13` locally):** Manages Python virtual environments (`backend/.venv`) and deterministic dependency locking (`backend/uv.lock`) without mixing Python packages into `node_modules`.
- **Docker Compose (`index0` project):** Provides reproducible local stateful services (`postgres` and `redis`) isolated from any other Docker projects on the host.

---

## 4. Architectural Decisions & Open Questions (TBD)

- **pgvector Enablement:** `.env.example` notes PostgreSQL + pgvector, while `infrastructure/docker/docker-compose.yml` currently uses `postgres:16-alpine`. Adding `pgvector` (e.g., switching image or installing extension) is **TBD**.
- **Worker Queue Framework:** Redis is provisioned (`index0-redis`); the exact Python worker library/protocol over Redis (e.g., ARQ, Celery, RQ, or custom streams) is **TBD**.
- **Sandbox Runtime Integration:** Container execution boundaries for autonomous code validation (`SANDBOX_IMAGE`, memory/CPU/timeout limits) are **TBD**.
- **Architecture Decision Records:** Future architectural decisions will be recorded in `docs/ADR/` (**Planned**).
