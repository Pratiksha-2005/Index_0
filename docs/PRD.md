# INDEX_0 — Product Requirements Document (PRD)

> **Status:** Phase 0 Foundation (Baseline Draft)  
> **Project:** INDEX_0  
> **Conventions:** Sections are explicitly labeled **Confirmed**, **Planned**, or **TBD** to distinguish verified Phase 0 capabilities from upcoming work.

---

## 1. Project Overview & Purpose

**INDEX_0** is an autonomous software engineering intelligence platform designed to help engineering teams inspect repositories, detect security vulnerabilities, perform intelligent code reviews, and propose controlled code remediations gated by human approval.

At the current **Phase 0** stage, only the monorepo scaffold, root tooling, local PostgreSQL/Redis Docker infrastructure, backend Python (`uv`) environment, and CI validation workflow exist. Application services and product features are **Planned**.

---

## 2. Problem Statement & Intended Users

### Problem Statement (Planned Context)
Modern software teams face growing codebases, recurring security vulnerabilities, and high code-review load. Traditional static analyzers generate noisy alerts without contextual remediation, while fully autonomous code-editing bots risk introducing regressions or unsafe changes without human oversight. INDEX_0 aims to combine static/semantic analysis, AI agent orchestration, and strict human-in-the-loop approval before any remediation is applied.

### Intended Users (Planned)
- **Software Engineers:** Receive contextual pull-request reviews, vulnerability explanations, and reviewable remediation patches.
- **Application Security & Platform Engineers:** Audit codebases, enforce security rules, inspect findings, and approve or reject automated fixes.
- **Engineering Leads / Maintainers:** Track repository health, review governance, and remediation status across projects (specific role definitions and RBAC matrices are **TBD**).
- **CLI / CI Users:** Run local analysis and checks from developer terminals or CI pipelines via the Python CLI.

---

## 3. Product Goals & Non-Goals

### Product Goals (Planned)
1. **Multi-Surface Developer Experience:** Provide a Next.js web control plane (`apps/web`), browser extension (`apps/extension`), and Python CLI (`apps/cli`) backed by a unified FastAPI API (`backend/`).
2. **Code Security Analysis & Vulnerability Detection:** Analyze source repositories to surface security issues and quality findings with clear evidence.
3. **Intelligent Code Review:** Orchestrate AI agents and analysis engines to produce actionable review feedback.
4. **Controlled Remediation with Human Approval:** Generate candidate fixes inside isolated execution sandboxes and require explicit human approval before applying or proposing changes.
5. **Reproducible Local & CI Foundation (Confirmed in Phase 0):** Maintain isolated local infrastructure (PostgreSQL 16 + Redis 7), reproducible lockfiles (`pnpm-lock.yaml`, `backend/uv.lock`), and automated CI checks.

### Non-Goals
- **Unattended Production Auto-Merging:** INDEX_0 will not silently commit or merge autonomous code changes without explicit human approval.
- **Replacing Version Control Hosts:** INDEX_0 integrates with external Git hosting workflows (e.g., GitHub App/OAuth placeholders in `.env.example`); it does not replace Git repositories.
- **Additional Non-Goals:** Formal enterprise multi-tenancy, billing, and self-hosted air-gapped packaging details are **TBD**.

---

## 4. Requirements

### Functional Requirements (Planned)
| Area | Capability | Status |
| :--- | :--- | :--- |
| **Authentication & Access** | User/session authentication (JWT configuration placeholders exist in `.env.example`; GitHub App/OAuth integration planned) | **Planned / TBD** |
| **Repository Ingestion** | Connect and index target repositories for analysis and semantic search | **Planned** |
| **Security & Vulnerability Analysis** | Run static/engine-driven security scanning and vulnerability detection (`backend/app/engines/`) | **Planned** |
| **Intelligent Code Review** | Generate structured review findings via orchestrated AI agents (`backend/app/agents/`) | **Planned** |
| **Controlled Remediation** | Propose diffs/patches in sandboxed runs (`SANDBOX_*` placeholders in `.env.example`) gated by human approval | **Planned** |
| **Background Execution** | Execute asynchronous indexing, scan, and agent jobs via Redis-backed workers (`backend/app/workers/`) | **Planned** |
| **Client Interfaces** | Web dashboard (`apps/web`), browser extension (`apps/extension`), and Python CLI (`apps/cli`) | **Planned** |

### Non-Functional Requirements
- **Human-in-the-Loop Safety:** All automated remediation actions must require explicit approval before repository mutation (**Planned**; exact approval workflow states are **TBD**).
- **Credential & Secret Hygiene:** Real credentials must never be committed to Git; `.env` is ignored via `.gitignore` and `.env.example` holds placeholders only (**Confirmed**).
- **Container & Service Isolation:** Local PostgreSQL (`index0-postgres`, port `5433`) and Redis (`index0-redis`, port `6379` on `127.0.0.1`) run in isolated Docker volumes and networks (**Confirmed**).
- **Observability:** OpenTelemetry (`OTEL_EXPORTER_OTLP_ENDPOINT`) and Prometheus (`PROMETHEUS_PORT`) placeholders exist in `.env.example`; instrumentation and dashboards under `backend/app/observability/` and `infrastructure/monitoring/` are **Planned**.
- **Performance, Availability & Retention Targets:** Latency SLAs, scan timeouts beyond the `SANDBOX_TIMEOUT_SECONDS=300` template default, and data retention policies are **TBD**.

---

## 5. Scope & Milestones

| Phase | Scope | Status |
| :--- | :--- | :--- |
| **Phase 0 — Foundation** | Monorepo directory scaffold, root `pnpm`/Turborepo config, Python `uv` backend environment, isolated PostgreSQL & Redis Docker Compose setup, GitHub Actions CI workflow, and core Phase 0 documentation | **In Progress / Completing Step 7** |
| **Phase 1 — Backend Core & Data Layer** | FastAPI application bootstrap, typed settings, SQLAlchemy models, Alembic migrations, PostgreSQL + Redis connectivity, health endpoints, and baseline tests | **Planned** |
| **Phase 2+ — Engines, Agents & Clients** | Analysis engines, AI agent orchestration, human-approved remediation workflows, Next.js web app, browser extension, and Python CLI | **Planned / TBD** |

---

## 6. Open Product Decisions (TBD)

- Exact supported programming languages and rule engines for initial launch (**TBD**).
- Supported LLM providers beyond the `openai` / `anthropic` placeholders in `.env.example` (**TBD**).
- Vector embedding dimensions, pgvector container image migration strategy, and retrieval model (**TBD**).
- User roles, organization/workspace tenancy model, and approval policy granularity (**TBD**).
- Browser extension target browsers and distribution channels (**TBD**).

---

## 7. Phase 1 Scope (Backend Foundation)

| Component | Path | Purpose | Status |
| :--- | :--- | :--- | :--- |
| **Core Settings & Config** | `backend/app/core/config.py` | Typed `pydantic-settings` loading `.env` for app, DB, Redis, and JWT | **Planned** |
| **FastAPI Entrypoint** | `backend/app/main.py` | Application factory, lifespan management, CORS, and `/api/v1` router | **Planned** |
| **Health & Readiness Endpoints** | `backend/app/api/v1/endpoints/` | Liveness and PostgreSQL/Redis readiness probes | **Planned** |
| **Database Layer & Alembic** | `backend/app/db/`, `backend/alembic.ini`, `backend/migrations/env.py` | SQLAlchemy engine/sessions, `Base` metadata, and schema migrations | **Planned** |
| **Redis Client Helper** | `backend/app/db/` | Authenticated Redis connection pool and health checks | **Planned** |
| **Baseline Test Suite** | `backend/tests/conftest.py`, `backend/tests/` | Async `pytest` + `httpx` client fixtures against `index0_test` | **Stub Created (Phase 0)** / **Planned** |

---

## 8. Testing Requirements

| Test Type | Tooling | Scope | Target Phase |
| :--- | :--- | :--- | :--- |
| **Unit Tests** | `pytest` + `pytest-asyncio` | Settings, utilities, schemas, engines, and agent logic | **Phase 1+** |
| **Backend API Tests** | `pytest` + `httpx` (`backend/tests/`) | `/api/v1` routes, auth, validation, PostgreSQL (`index0_test`) & Redis | **Phase 1+** |
| **Website E2E Tests** | Playwright (`apps/web/e2e/`) | Next.js user journeys and human-approval UI workflows | **Phase 2+** |
| **Browser Extension E2E** | BrowserMCP (dev) / Playwright (CI) | Extension popup, content messaging, and API integration | **Phase 2+** |
| **Security & Secret Scans** | Semgrep / Trivy / Gitleaks (via MCP & CI) | SAST, container/dependency CVEs, and secret-hygiene verification | **Phase 1+** |
| **Sandbox Tests** | Isolated Docker containers | Untrusted repository execution bounds and timeout/memory enforcement | **Phase 2+** |
| **Performance & Evaluation** | `backend/tests/eval-corpus/` & benchmarks | Latency baselines (`p50`/`p95`/`p99`) and detection precision/recall | **Phase 2+ / Phase 9** |

---

## 9. Definition of Done (Phase 0)

- [x] Monorepo directory scaffold (`apps/`, `backend/`, `packages/`, `infrastructure/`, `docs/`, `.github/workflows/`) created.
- [x] Root configuration (`package.json`, `pnpm-workspace.yaml`, `turbo.json`, `.npmrc`, `.gitignore`, `.env.example`, `Makefile`, `make.ps1`) created and `pnpm-lock.yaml` generated.
- [x] Backend Python `uv` environment (`backend/pyproject.toml`, `backend/.python-version`, `backend/uv.lock`, `backend/.venv/`) configured and locked.
- [x] Isolated Docker Compose (`infrastructure/docker/docker-compose.yml`) configured for `index0-postgres` (`pgvector/pgvector:pg16`, port `5433`) and `index0-redis` (`redis:7-alpine`, `127.0.0.1:6379`) with `pgvector` enabled and Lumora isolated.
- [x] GitHub Actions CI workflow (`.github/workflows/ci.yml`) and baseline documentation (`docs/*.md`, root `AGENTS.md`) validated.
- [ ] Initial Phase 0 baseline committed to Git on `main`.

---

## 10. Definition of Done (Phase 1)

- [ ] `backend/app/main.py` and `backend/app/core/config.py` implemented with strict Pydantic v2 settings validation.
- [ ] SQLAlchemy engine/sessions, `backend/alembic.ini`, and `backend/migrations/env.py` configured and initial migration applied to `index0` and `index0_test`.
- [ ] Authenticated Redis client and `/api/v1` health/readiness endpoints verified live against `index0-postgres` and `index0-redis`.
- [ ] Real `pytest` + `httpx` tests passing with `uv run ruff check .` and `uv run pytest` exiting `0` in CI.
