# INDEX_0 — Metrics & Observability Plan

> Targets marked TBD are finalized in Phase 9 after baseline measurement. Baseline comparison is mandatory for V1.0.

> **Status:** Phase 0 Foundation Baseline  
> **Conventions:** Every metric, tool, or objective in this document is classified as **Currently Measurable (Phase 0)**, **Planned (Phase 1+)**, or **Target / TBD**.

---

## 1. Purpose and Scope

This document defines the engineering, infrastructure, quality, security, and operational metrics framework for **INDEX_0**. Defining metrics early ensures that build health, runtime reliability, analysis quality, security posture, and AI/remediation effectiveness are measured consistently and safely as the platform grows.

Metrics will evolve alongside the codebase: Phase 0 focuses strictly on build, dependency, configuration, and local container health checks, while Phase 1+ will introduce application telemetry, database/cache metrics, repository analysis quality benchmarks, and operational service-level objectives (SLOs) as those components are implemented.

---

## 2. Current Observability Status

The verified repository state at Phase 0 is:
- `backend/app/observability/` contains **no implementation** yet (empty directory scaffold).
- `infrastructure/monitoring/` contains **no implementation** yet (empty directory scaffold).
- **Prometheus, Grafana, OpenTelemetry exporters, and FastAPI instrumentation are not implemented.**
- `.env.example` contains configuration placeholders only (`OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317` and `PROMETHEUS_PORT=9090`); no telemetry collector or exporter is running or wired in code.
- `.github/workflows/ci.yml` defines CI validation jobs (`backend`, `monorepo`, `docker-compose`, `hygiene`), but CI measurements exist only when GitHub Actions executes on pushed commits or workflow dispatches.
- `backend/pyproject.toml` configures Ruff (`line-length = 100`, `target-version = "py311"`, rules `E`, `F`, `I`, `W`, `UP`, `B`, `SIM`) and Pytest (`testpaths = ["tests"]`, `addopts = "-v --cov=app --cov-report=term-missing"`), but `backend/app/` and `backend/tests/` contain zero Python files, and `apps/*` / `packages/*` contain zero `package.json` manifests.

**Configured Tooling vs. Active Measurement:** Having `.env.example` placeholders, CI workflows, and linter/test tool configs in Phase 0 means the *tooling configuration* exists—it does **not** mean active application telemetry, coverage baselines, or runtime monitoring exist yet.

---

## 3. Metric Classification

All metrics in this document use three explicit status labels:
- **Currently Measurable (Phase 0):** Can be observed or validated today using existing Phase 0 files, lockfiles, local Docker Compose services, or GitHub Actions runs.
- **Planned (Phase 1+):** Depends on application code, API endpoints, database schemas, workers, sandboxes, or monitoring components that have not been implemented yet.
- **Target / TBD:** Numeric thresholds, budgets, or service-level objectives that have not yet been decided or documented in verified project specifications.

*(Note: A metric may be **Planned (Phase 1+)** in terms of instrumentation while its numeric objective remains **Target / TBD**.)*

---

## 4. Phase 0 Metrics

| Metric | What It Measures | Collection Method | Status | Limitations |
| :--- | :--- | :--- | :--- | :--- |
| **GitHub Actions Workflow Pass/Fail & Duration** | Success/failure and execution duration of `backend`, `monorepo`, `docker-compose`, and `hygiene` jobs | GitHub Actions run logs and job summaries (`.github/workflows/ci.yml`) | **Currently Measurable (Phase 0)** | Available only once commits are pushed and workflows run on GitHub Actions; no local CI baseline exists yet |
| **Backend & Monorepo Lockfile Verification** | Whether `backend/uv.lock` (`uv sync --locked`) and `pnpm-lock.yaml` (`pnpm install --frozen-lockfile`) resolve deterministically | Local CLI execution or CI `backend` / `monorepo` jobs | **Currently Measurable (Phase 0)** | Verifies dependency resolution and lockfile sync, not runtime correctness |
| **Docker Compose Config Validation** | Syntactic and variable-interpolation validity of `infrastructure/docker/docker-compose.yml` | `docker compose -p index0 --env-file .env -f infrastructure/docker/docker-compose.yml config --quiet` (or CI placeholder check) | **Currently Measurable (Phase 0)** | Validates Compose schema only; does not test application connectivity |
| **Environment Hygiene & Git Exclusion** | Presence of `.env.example` and confirmation that `.env` is untracked and Git-ignored | `git ls-files --error-unmatch .env`, `git check-ignore -q .env`, and CI `hygiene` job | **Currently Measurable (Phase 0)** | Covers tracked repository state; does not scan file contents for accidental secrets |
| **Local PostgreSQL & Redis Container Health** | Liveness of `index0-postgres` (`pg_isready -U index0 -d index0`) and `index0-redis` (`redis-cli ping \| grep -qx PONG`) | `docker compose -p index0 -f infrastructure/docker/docker-compose.yml ps` / Docker healthcheck | **Currently Measurable (Phase 0)** | Measures container readiness only when Docker services are started locally; no application queries or hit rates exist |
| **Ruff & Pytest Tool Configuration Status** | Readiness of configured Python linter (`ruff --version`) and test runner (`pytest --version`) | `uv run` in `backend/` and conditional steps in `.github/workflows/ci.yml` | **Currently Measurable (Phase 0)** *(Config Only)* | Meaningful lint counts, test pass rates, and `--cov=app` coverage require Phase 1+ Python source and test files |

---

## 5. Planned Engineering and Application Metrics

All metrics below are **Planned (Phase 1+)** and are **not currently collected**. Numeric goals for these metrics remain **Target / TBD**.

### API Throughput, Latency & Reliability (**Planned (Phase 1+)**)
- Request throughput (requests per second by route group and HTTP method).
- Endpoint latency distribution (`p50`, `p95`, `p99`).
- API availability (percentage of non-5xx responses) and 4xx / 5xx error rates.

### Database & Cache Performance (**Planned (Phase 1+)**)
- **PostgreSQL:** SQLAlchemy connection-pool active/idle/wait counts, query execution latency, connection errors, and Alembic migration status.
- **Redis:** Cache hit/miss ratio, command latency, memory usage, and background worker queue depth/lag.

### Code Quality, Testing & Build Health (**Planned (Phase 1+)**)
- Pytest pass/fail counts, suite execution duration, and `pytest-cov` line/branch coverage trends on `backend/app/`.
- Ruff lint violation counts and TypeScript (`tsc`) / ESLint error counts across `apps/*` and `packages/*`.
- Turborepo task duration and local/remote build cache hit rates once JS/TS packages exist.

### Security & Vulnerability Posture (**Planned (Phase 1+)**)
- Dependency vulnerability counts by severity from Python and Node package audits (tooling **Target / TBD**).
- Static/secret scan findings and CI security check outcomes.
- Authentication failure rates, unauthorized access rejections, and invalid GitHub webhook signature counts.

### Repository Analysis & Evaluation Quality (**Planned (Phase 1+)**)
- Repository clone, parsing, and analysis duration.
- Scan completion vs. failure rate (broken down by language or failure reason).
- Detection precision, recall, and false-positive rate evaluated against `backend/tests/eval-corpus/`.

### AI Agent Performance, Token Usage & Cost (**Planned (Phase 1+)**)
- Agent task completion success rate and end-to-end latency.
- LLM API error, timeout, and retry rates.
- Prompt/completion token consumption and estimated provider cost per scan or code review.

### Human-Approved Remediation Effectiveness (**Planned (Phase 1+)**)
- Candidate patch acceptance rate vs. human rejection rate.
- Human edit rate prior to approval (how often proposed patches require manual changes).
- Post-apply rollback/revert rate and review-to-apply drift rejections (commit mismatch checks).

### Sandbox Execution Health & Resource Utilization (**Planned (Phase 1+)**)
- Sandbox container/microVM startup latency.
- Execution timeout rate (template config `SANDBOX_TIMEOUT_SECONDS=300` exists in `.env.example`, not as an SLA).
- CPU/memory utilization and OOM-kill/throttling events (template defaults `SANDBOX_MEMORY_LIMIT=2g`, `SANDBOX_CPU_LIMIT=2` in `.env.example`).
- Sandbox execution failure rates separated by repo test failures vs. sandbox infrastructure errors.

---

## 6. Service-Level Indicators and Objectives

- **Service-Level Indicator (SLI):** A quantitative measure of a specific aspect of service behavior (for example, the proportion of valid HTTP requests that succeed).
- **Service-Level Objective (SLO):** The target reliability or performance threshold defined for an SLI over a measurement window.

### Candidate Future SLIs (**Planned (Phase 1+)**)

| Candidate SLI | Proposed Measurement Definition | Status | Objective (SLO) |
| :--- | :--- | :--- | :--- |
| **API Availability** | Proportion of valid `/api/v1` requests returning non-5xx responses | **Planned (Phase 1+)** | **Target / TBD** |
| **API Latency** | Proportion of `/api/v1` requests completing within an agreed latency threshold | **Planned (Phase 1+)** | **Target / TBD** |
| **Repository Scan Completion** | Proportion of valid queued scans completing without internal system error within timeout | **Planned (Phase 1+)** | **Target / TBD** |
| **Analysis Quality (`eval-corpus`)** | Precision, recall, and false-positive benchmarks measured on `backend/tests/eval-corpus/` | **Planned (Phase 1+)** | **Target / TBD** |
| **Remediation Approval-Gate Adherence & Rollback Rate** | Proportion of remediation writebacks verified against an explicit human approval record, plus post-apply rollback frequency | **Planned (Phase 1+)** | **Target / TBD** *(Design requirement: automated writebacks must always require human approval; not yet implemented)* |

---

## 7. Collection and Review Strategy

### Phase 0 (Current)
- Use GitHub Actions job summaries and workflow run outcomes when CI executes (`.github/workflows/ci.yml`).
- Observe local Docker Compose healthcheck status (`pg_isready`, `redis-cli ping`) when containers are explicitly checked during development.
- Do **not** deploy Prometheus, Grafana, or a dedicated monitoring stack in Phase 0.

### Phase 1+ (Planned)
- Evaluate structured JSON logging in `backend/app/observability/`.
- Evaluate OpenTelemetry traces and metrics (`OTEL_EXPORTER_OTLP_ENDPOINT` placeholder in `.env.example`).
- Evaluate Prometheus metric scraping (`PROMETHEUS_PORT` placeholder in `.env.example`) and Grafana dashboards under `infrastructure/monitoring/`.
- Add instrumentation incrementally only when the corresponding FastAPI routes, DB sessions, workers, or sandboxes exist.
- Review build/test/quality metrics in pull requests and operational SLIs in periodic engineering reviews.

---

## 8. Privacy and Security

All telemetry, metrics, logs, and traces must follow these rules:
1. **No Secrets in Telemetry:** Never record `.env` secrets, credentials, `DATABASE_URL`, `DATABASE_TEST_URL`, `REDIS_URL`, JWTs, GitHub private keys, or LLM API keys in metrics, logs, or traces.
2. **No Source Code or Prompt Payloads in Metrics/Logs:** Do not emit raw repository source code, proprietary customer files, or full LLM prompts/responses in metric labels or unredacted operational logs.
3. **Avoid PII in Metric Labels:** Never place user emails, usernames, user IDs, or personal identifiers into metric labels.
4. **Low-Cardinality Labels Only:** Avoid unbounded label values (such as full URLs, file paths, repository slugs, or commit SHAs) on Prometheus/OTel metrics to prevent cardinality explosions and data leakage.
5. **Pre-Export Redaction:** Sanitize exception messages, HTTP headers, and OpenTelemetry span attributes before exporting telemetry.
6. **Access Control & Retention:** Restrict read/query access to future telemetry dashboards and enforce explicit retention policies (**Target / TBD**).
7. **Separate Operational Metrics from Security Audits:** Keep aggregate operational metrics (counts, latencies) separate from access-controlled security audit logs (e.g., who approved a remediation and when).

---

## 9. Initial Recommendations

A practical starting set as INDEX_0 transitions from Phase 0 into Phase 1:
1. Track CI workflow pass/fail status and job duration across `backend`, `monorepo`, `docker-compose`, and `hygiene`.
2. Verify lockfile sync (`uv sync --locked`, `pnpm install --frozen-lockfile`) and Compose syntax validation (`config --quiet`) on every PR.
3. Monitor local PostgreSQL (`index0-postgres`) and Redis (`index0-redis`) container health during integration testing.
4. Once Phase 1 application code exists, begin tracking `pytest` pass/fail counts, `pytest-cov` coverage trends on `app/`, Ruff lint counts, and basic FastAPI `/health` status/latency.
5. Introduce repository-analysis accuracy, AI token/cost, sandbox resource, and remediation acceptance metrics only after those subsystems are built.

---

## 10. Open Measurement Decisions (**Target / TBD**)

All decisions below remain **Target / TBD**:
1. Minimum Pytest coverage threshold (`--cov-fail-under` is currently unset in `backend/pyproject.toml`).
2. Numeric SLOs for API availability and `p50`/`p95`/`p99` latency.
3. Repository scan duration and background worker retry objectives.
4. Concrete monitoring and telemetry stack selection for `backend/app/observability/` and `infrastructure/monitoring/`.
5. LLM token and cost budgets and alerting thresholds.
6. `backend/tests/eval-corpus/` dataset composition and scoring methodology.
7. Dependency vulnerability scanning tools (`pip-audit`, `pnpm audit`, container scanners) and CVE remediation SLAs.
8. Retention periods for operational metrics, distributed traces, and security audit logs.

---

## 11. Review and Maintenance

This document must be reviewed and updated whenever any of the following occur:
- New FastAPI endpoints, client applications, or background workers are added.
- Database schemas, connection pools, `pgvector` extensions, or Redis queues/caches are introduced or modified.
- Observability instrumentation (`backend/app/observability/`) or monitoring manifests (`infrastructure/monitoring/`) are implemented.
- Repository ingestion, sandbox execution, AI agent orchestration, or external LLM integrations are added.
- Human-approved remediation workflows or CI quality gates change.
