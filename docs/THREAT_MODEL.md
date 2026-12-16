# INDEX_0 — Threat Model

> **Status:** Phase 0 Foundation Baseline  
> **Conventions:** Every control, component, or capability in this document is labeled as **Implemented (Phase 0)**, **Planned (Phase 1+)**, or **Open decision / TBD**.

---

## 1. Purpose and Scope

This threat model identifies key assets, trust boundaries, attack surfaces, threat scenarios, and prioritized mitigations for the **INDEX_0** autonomous software engineering intelligence platform.

### Scope & Assumptions
- **Current Scope:** Covers the confirmed Phase 0 monorepo configuration, local Docker infrastructure (`infrastructure/docker/docker-compose.yml`), environment/secret hygiene (`.gitignore`, `.env.example`), package/dependency tooling (`pnpm`, `uv`, `.npmrc`, `backend/pyproject.toml`), and GitHub Actions CI pipeline (`.github/workflows/ci.yml`), as well as architectural threat surfaces for planned Phase 1+ components described in `docs/PRD.md` and `docs/ARCHITECTURE.md`.
- **Current System State — Implemented (Phase 0) Only:** No application code (`apps/web/`, `apps/extension/`, `apps/cli/`, `backend/app/`), API endpoints, database models, authentication flows, sandbox runners, or remediation workflows are implemented yet.
- **Living Document:** This threat model must be reviewed and updated continuously as Phase 1+ services, authentication, sandboxing, and external integrations are designed and implemented.

---

## 2. System Overview

### Implemented (Phase 0) Infrastructure & Configuration
- **Root Monorepo & Tooling:** `package.json` (`index-0`, `pnpm@9.15.9`, Node.js `>=22`), `pnpm-workspace.yaml` (`apps/*`, `packages/*`), `turbo.json` (Turborepo 2.x `tasks` schema), `.npmrc` (`engine-strict=true`, `node-linker=isolated`, `enable-pre-post-scripts=false`), `pnpm-lock.yaml`, `Makefile`, and `make.ps1`.
- **Backend Toolchain (`backend/`):** `pyproject.toml` (`index-0-backend`, `requires-python = ">=3.11"`), `.python-version` (`3.13.9`), and `uv.lock` locking runtime dependencies (`fastapi`, `uvicorn[standard]`, `sqlalchemy`, `alembic`, `psycopg[binary]`, `pydantic`, `pydantic-settings`, `python-jose[cryptography]`, `passlib[bcrypt]`, `python-multipart`, `redis`, `httpx`) and dev dependencies (`pytest`, `pytest-asyncio`, `pytest-cov`, `ruff`, `types-passlib`). No Python source or test files exist yet.
- **Local Data Services (`infrastructure/docker/docker-compose.yml`, project `index0`):**
  - `postgres` (`index0-postgres`, `pgvector/pgvector:pg16`): port mapping `"5433:5432"`, database `index0` (plus `index0_test` created locally), user `index0`, password via `${INDEX0_DB_PASSWORD}`, volume `index0_postgres_data`, network `index0_network`, health check `pg_isready -U index0 -d index0`.
  - `redis` (`index0-redis`, `redis:7-alpine`): port binding `"127.0.0.1:6379:6379"`, AOF persistence (`--appendonly yes`), auth via `--requirepass ${INDEX0_REDIS_PASSWORD}` and `REDISCLI_AUTH`, volume `index0_redis_data`, network `index0_network`, health check `redis-cli ping | grep -qx PONG`.
- **CI Workflow (`.github/workflows/ci.yml`):** Triggers on `push`, `pull_request`, and `workflow_dispatch` with `permissions: contents: read`; defines `backend`, `monorepo`, `docker-compose`, and `hygiene` jobs.
- **Documentation & Hygiene:** `.gitignore`, `.env.example` (placeholders only), `AGENTS.md`, and `docs/*.md`.

### Planned (Phase 1+) System Components
- **Clients:** Next.js web control plane (`apps/web/`), TypeScript browser extension (`apps/extension/`), and Python CLI (`apps/cli/`).
- **Backend API & Domain Services:** FastAPI `/api/v1` endpoints (`backend/app/api/v1/`), core settings/auth (`backend/app/core/`), SQLAlchemy/Redis data layer (`backend/app/db/`), and domain modules (`backend/app/modules/`).
- **Analysis, Agents & Workers:** Security/vulnerability/review engines (`backend/app/engines/`), AI agent orchestration (`backend/app/agents/`), Redis-backed background workers (`backend/app/workers/`), isolated execution sandboxes (`SANDBOX_*` placeholders in `.env.example`), telemetry (`backend/app/observability/`), and human-approved remediation writeback.

---

## 3. Protected Assets

| Asset Category | Examples | Status |
| :--- | :--- | :--- |
| **Credentials & Secrets** | Local `.env` values (`INDEX0_DB_PASSWORD`, `INDEX0_REDIS_PASSWORD`), planned `APP_SECRET_KEY`, `GITHUB_APP_PRIVATE_KEY_PATH`, `GITHUB_APP_CLIENT_SECRET`, `GITHUB_WEBHOOK_SECRET`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | **Implemented (Phase 0)** for DB/Redis; **Planned (Phase 1+)** for App/GitHub/LLM |
| **Database & Cache Data** | PostgreSQL (`index0`, `index0_test` in `index0_postgres_data`) and Redis (`index0_redis_data` AOF state); future users, sessions, jobs, and audit logs | **Implemented (Phase 0)** containers/volumes; schema **Planned (Phase 1+)** |
| **Source Code & Customer Repo Data** | Cloned target repositories, pull requests, diffs, and proprietary intellectual property | **Planned (Phase 1+)** |
| **Analysis & Remediation Artifacts** | Vulnerability findings, code review reports, vector embeddings (`pgvector` **TBD**), and candidate remediation patches | **Planned (Phase 1+)** |
| **CI/CD, Supply Chain & Code Integrity** | `.github/workflows/ci.yml`, `pnpm-lock.yaml`, `backend/uv.lock`, Docker images, and repository source integrity | **Implemented (Phase 0)** |
| **Host Integrity & Co-Hosted Isolation** | Developer workstation and separation from the unrelated host `Lumora` Docker project (`5432`, `5050`, Lumora volumes/networks) | **Implemented (Phase 0)** |

---

## 4. Threat Actors

- **Unauthenticated Network or Host Actors:** Local processes on the developer workstation or network peers capable of probing exposed ports (e.g., `5433` if reachable on host interfaces) or future public HTTP/webhook endpoints.
- **Malicious Repository Contributors & Supply-Chain Adversaries (Planned):** External contributors submitting poisoned repositories, crafted archives, symlinks, build/test scripts, or indirect prompt-injection payloads in code, comments, filenames, or PRs.
- **Malicious Authenticated Users & Cross-Tenant Actors (Planned):** Legitimate users (when authentication and multi-user access are implemented) attempting horizontal privilege escalation (BOLA/IDOR), role bypass, or unauthorized approval of remediation patches.
- **Compromised Upstream Dependencies, Container Images, or CI Actions:** Maintainer compromises or typosquatting in PyPI (`uv.lock`), npm (`pnpm-lock.yaml`), Docker base images (`postgres:16-alpine`, `redis:7-alpine`), or tag-referenced GitHub Actions (`@v4`, `@v5`).
- **Compromised or Intercepted External Service / LLM Communications (Planned):** MitM or third-party provider compromise exposing repository code, prompts, or secrets sent to external LLM, GitHub, or OAuth APIs.

*(Note: Public APIs, user authentication, and repository ingestion do not exist in Phase 0.)*

---

## 5. Trust Boundaries

### Confirmed (Phase 0) Boundaries
1. **Host OS <-> Git-Tracked Repository:** `.gitignore` and CI `hygiene` separate tracked templates (`.env.example`) from untracked local `.env` secrets and key files.
2. **Host OS <-> `index0_network` Docker Bridge:** `index0-postgres` (`5433:5432`) and `index0-redis` (`127.0.0.1:6379:6379`) run in isolated containers with dedicated volumes, separated from host processes.
3. **`index0` Docker Project <-> `Lumora` Docker Project:** Strict operational and port/volume separation prevents cross-project access or data corruption.

### Planned (Phase 1+) Boundaries
4. **Untrusted Clients / GitHub Webhooks <-> FastAPI Backend:** All client requests (`apps/web`, `apps/extension`, `apps/cli`) and webhook payloads cross an untrusted network boundary into `/api/v1`.
5. **Backend / Workers <-> Untrusted Repository & Sandbox:** Cloned repositories and test/build execution must be isolated inside resource-bounded sandboxes (`SANDBOX_*`).
6. **Backend / AI Agents <-> External LLM Providers:** Outbound prompts/code snippets cross an organizational data boundary to third-party LLM APIs.
7. **AI Remediation Proposal <-> Human Approval Gate <-> Target Git Repository:** Automated patches must cross an explicit human review/verification gate before repository writeback.

```mermaid
flowchart LR
    subgraph Host["Host OS (Implemented Phase 0)"]
        GitRepo["Git-Tracked Repo & Lockfiles (Implemented Phase 0)"]
        EnvFile["Local .env Secrets - Git-Ignored (Implemented Phase 0)"]
        Lumora["Unrelated Lumora Docker Project: 5432 / 5050 (Isolated)"]
    end

    subgraph DockerNet["INDEX_0 Docker Bridge: index0_network (Implemented Phase 0)"]
        PG["index0-postgres: 5433:5432 (Implemented Phase 0)"]
        RD["index0-redis: 127.0.0.1:6379:6379 (Implemented Phase 0)"]
    end

    subgraph PlannedClients["External / Client Surfaces (Planned Phase 1+)"]
        Clients["Web / Extension / CLI (Planned)"]
        GH["GitHub OAuth & Webhooks (Planned)"]
    end

    subgraph PlannedBackend["Backend & Execution (Planned Phase 1+)"]
        API["FastAPI /api/v1 & Auth (Planned)"]
        Agents["AI Agents & Engines (Planned)"]
        Sandbox["Untrusted Repo Checkout & Sandbox (Planned)"]
        HumanGate["Human Approval Gate (Planned)"]
    end

    LLM["External LLM APIs (Planned)"]

    GitRepo -. "CI hygiene excludes .env" .- EnvFile
    Host <-- "Port 5433 / 127.0.0.1:6379" --> DockerNet
    DockerNet -. "Strict isolation" .- Lumora
    Clients -- "TB: Untrusted Input" --> API
    GH -- "TB: Webhook Signature" --> API
    API --> Agents
    API --> PG
    API --> RD
    Agents -- "TB: Untrusted Repo Code" --> Sandbox
    Agents -- "TB: External Data Egress" --> LLM
    Agents --> HumanGate
    HumanGate -- "TB: Verified Writeback" --> GH
```

---

## 6. Attack Surfaces

### Current Attack Surfaces — Implemented (Phase 0)
- **PostgreSQL Host Port Mapping (`5433:5432`):** Defined in `infrastructure/docker/docker-compose.yml` without a `127.0.0.1:` host-IP prefix (unlike Redis). On machines with permissive host firewalls or shared LANs, Docker may bind `0.0.0.0:5433`; this is noted as a Phase 0 hardening consideration, not proof of external public reachability.
- **Redis Host Binding (`127.0.0.1:6379:6379`):** Bound to loopback only on the host, protected by `INDEX0_REDIS_PASSWORD` and `REDISCLI_AUTH`.
- **Local `.env` File & Credential Handling:** Contains real database and Redis passwords on disk; protected by `.gitignore` and filesystem permissions.
- **GitHub Actions CI (`.github/workflows/ci.yml`):** Triggered on `push`, `pull_request`, and `workflow_dispatch`; consumes repository code, lockfiles, and third-party actions.
- **Dependency Lockfiles & Installers:** `backend/uv.lock` (56 resolved Python packages) and `pnpm-lock.yaml` (`turbo`, `typescript`, plus future `apps/*`/`packages/*`).

### Planned Attack Surfaces — Planned (Phase 1+)
- **FastAPI HTTP & WebSocket Endpoints (`/api/v1`):** Request parsing, serialization, file uploads (`python-multipart`), and CORS/rate-limiting boundaries.
- **Client Applications:** Next.js SSR/client rendering (`apps/web/`), browser extension permissions/content scripts (`apps/extension/`), and CLI argument/config parsing (`apps/cli/`).
- **GitHub OAuth & Webhook Processing:** Callback validation, token storage, and webhook payload authenticity.
- **Repository Ingestion & Static/Dynamic Analysis:** `git clone`, archive extraction, AST parsing, regex/pattern matching, and dependency inspection on untrusted code.
- **AI Agent Tools & Sandbox Execution:** Tool invocation parameters, container escape surfaces, filesystem mounts, and outbound network egress from sandboxes.
- **External LLM Calls:** Prompt assembly, context window stuffing, and response parsing.
- **Patch Review & Repository Writeback:** Diff rendering in UI, branch/commit resolution, and GitHub App write operations.

---

## 7. Threat Analysis (STRIDE)

### 7.1 Phase 0 Infrastructure, Data Services, Secrets & CI/CD

| Component / Boundary | Threat Scenario | STRIDE | Potential Impact | Current Status | Recommended Mitigation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **PostgreSQL Port Mapping (`5433:5432`)** | Docker exposes host port `5433` on all interfaces (`0.0.0.0`) on a shared/unfirewalled network | **I / S / T** | Unauthorized connection or brute-force attempts against `index0-postgres` | **Implemented (Phase 0)** (`5433:5432` without `127.0.0.1:`) | Evaluate binding `"127.0.0.1:5433:5432"` in `infrastructure/docker/docker-compose.yml` while preserving local Windows/Docker access (**Open decision / TBD**) |
| **PostgreSQL & Redis Connections** | Unencrypted local traffic or unsegmented Redis DB `0` / shared credentials across future services | **I / T** | Credential or data exposure on compromised hosts; noisy-neighbor or key collision between future workers and caches | **Implemented (Phase 0)** (auth required; no TLS or Redis ACLs) | Evaluate TLS requirements for deployed DB/Redis, define Redis ACLs per component, and avoid unsafe serialization like `pickle` in future workers (**Open decision / TBD**) |
| **Local `.env` & Secret Handling** | Accidental commit of `.env`, printing secrets in logs/CI/traces, or copying `.env` into untrusted containers | **I** | Full compromise of DB, Redis, GitHub App, JWT signing, or LLM API keys | **Implemented (Phase 0)** (`.gitignore` + CI `hygiene` job; no app logging yet) | Keep `.env` untracked, redact secrets in future loggers/OTel spans, and never mount or pass host `.env` into analysis sandboxes (**Planned (Phase 1+)**) |
| **Lumora Co-Hosted Isolation** | Accidental Compose project/port/volume collision with host `Lumora` (`5432`, `5050`) | **T / D** | Corruption or downtime of unrelated `Lumora` databases | **Implemented (Phase 0)** (`index0` project, `5433`, `index0_*` volumes/network) | Continue requiring explicit `-p index0 -f infrastructure/docker/docker-compose.yml` flags per `AGENTS.md` |
| **CI/CD & Supply Chain (`.github/workflows/ci.yml`, `uv.lock`, `pnpm-lock.yaml`)** | Upstream compromise of tag-pinned GitHub Actions (`@v4`, `@v5`) or malicious PyPI/npm packages | **T / E** | Compromised CI runner, tampered builds, or arbitrary code execution on developer/CI machines | **Implemented (Phase 0)** (`uv sync --locked`, `pnpm install --frozen-lockfile`, `.npmrc` `enable-pre-post-scripts=false`, `contents: read`) | Pin third-party GitHub Actions to reviewed full commit SHAs and add automated dependency/container vulnerability scanning (**Planned / TBD**) |

### 7.2 Planned Application, Ingestion, AI & Remediation Surfaces

| Component / Boundary | Threat Scenario | STRIDE | Potential Impact | Current Status | Recommended Mitigation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Future Auth & Authorization (`/api/v1`)** | Weak JWT secret (`HS256`), missing token revocation, BOLA/IDOR across orgs/repos, or forged GitHub webhooks | **S / E / I** | Unauthorized access to customer repos, findings, or remediation approvals | **Planned (Phase 1+)** (only `.env.example` placeholders & `python-jose`/`passlib` deps exist) | Enforce strong secret validation at startup, verify `passlib`/`bcrypt` compatibility, enforce server-side tenant/object authz on every endpoint, and verify HMAC signatures on GitHub webhooks (**Planned (Phase 1+)**) |
| **Untrusted Repository Ingestion** | Malicious repo contains symlink escapes, path traversal (`../`), `.git` hook abuse, or archive/zip bombs | **T / D / E** | Arbitrary file overwrite or disk/CPU exhaustion on worker hosts | **Planned (Phase 1+)** | Canonicalize and root-jail all paths, disable Git hook execution during cloning, enforce archive/file size and count caps, and parse untrusted archives safely (**Planned (Phase 1+)**) |
| **Sandbox Execution (`SANDBOX_*`)** | Scanned repo build/test script executes malicious commands to escape container or access host/LAN/cloud metadata | **E / I / D** | Host compromise, lateral movement to `index0-postgres`/`redis`, or secret theft | **Planned (Phase 1+)** (`.env.example` placeholders only) | Run repo code only in hardened ephemeral sandboxes (non-root, dropped capabilities, read-only rootfs, no Docker socket, restricted egress, strict CPU/memory/timeout limits) (**Planned (Phase 1+) / TBD**) |
| **AI Agent Orchestration & LLM Calls** | Indirect prompt injection in code/comments/PRs hijacks agent tools or leaks proprietary code/secrets to external LLMs | **T / I / E** | Suppressed vulnerability findings, malicious patch suggestions, or sensitive data leakage | **Planned (Phase 1+)** | Treat all repository content as untrusted data (never instructions), restrict agent tools to least-privilege allowlists, redact secrets before LLM calls, and validate structured outputs (**Planned (Phase 1+)**) |
| **Human-Approved Remediation & Writeback** | Reviewer rubber-stamping or TOCTOU race where target branch/commit changes between approval and patch application | **T / R** | Unintended or insecure code committed to target repositories without valid review | **Planned (Phase 1+)** | Bind approval records to exact base commit SHA + patch hash, re-verify before push/PR creation, scope GitHub App permissions minimally, and record immutable audit logs (**Planned (Phase 1+) / TBD**) |

---

## 8. Risk Prioritization

> **Preliminary Disclaimer:** Because INDEX_0 currently has only Phase 0 configuration and local containers (zero application endpoints, workers, or sandboxes), severity ratings below are **preliminary** architectural assessments to guide Phase 1+ design and Phase 0 hardening.

| Priority | Risk | Preliminary Severity | Rationale |
| :--- | :--- | :--- | :--- |
| 1 | **Unsandboxed execution of untrusted repository code** | **Critical** | Executing cloned build/test scripts or hooks without strong container isolation leads directly to host or credential compromise once repo analysis is implemented. |
| 2 | **Indirect prompt injection & excessive agent permissions** | **Critical** | Untrusted repository text reaching AI agents with broad tool or write permissions can suppress security alerts or inject unsafe code. |
| 3 | **Cross-tenant authorization failures (BOLA/IDOR)** | **High** | Missing server-side object/tenant checks in future APIs could expose private repositories, vulnerability reports, or approval actions across users/orgs. |
| 4 | **Secrets entering logs, traces, LLM prompts, or sandboxes** | **High** | Leaking `.env` credentials, API keys, or GitHub private keys compromises infrastructure and connected repositories. |
| 5 | **Supply-chain compromise via dependencies or CI actions** | **High** | Compromised PyPI/npm packages or mutable `@v4`/`@v5` GitHub Actions tags affect both developer machines and CI integrity immediately. |
| 6 | **Review-to-apply mismatch (TOCTOU) in remediation** | **High** | Applying an approved patch against a drifted branch or altered diff defeats the human-in-the-loop safety guarantee. |
| 7 | **PostgreSQL host port binding (`5433:5432` vs `127.0.0.1`)** | **Medium** | Currently mitigated on single-user/firewalled machines by password auth, but lacks explicit loopback binding matching `index0-redis`. |

---

## 9. Mitigation Roadmap

### Phase 0 Hardening (Recommendations — Not Yet Applied)
- **Evaluate PostgreSQL Localhost Binding:** Assess changing `"5433:5432"` to `"127.0.0.1:5433:5432"` in `infrastructure/docker/docker-compose.yml` (matching `index0-redis`), while confirming local Windows host and Docker tools continue to connect cleanly.
- **Pin GitHub Actions to Reviewed Commit SHAs:** Replace mutable major version tags (`@v4`, `@v5`) in `.github/workflows/ci.yml` with pinned full commit SHAs.
- **Maintain Secret & Host Hygiene:** Keep `.env` untracked/ignored, avoid printing credentials in commands or reports, and preserve strict isolation from host `Lumora` ports (`5432`, `5050`), containers, and volumes.

### Phase 1 Implementation Requirements (**Planned (Phase 1+)**)
- **Authentication, Authorization & Webhooks:** Implement startup config validation (non-empty `APP_SECRET_KEY`), JWT verification/expiration controls, server-side tenant/resource authorization on every endpoint, and HMAC signature validation for GitHub webhooks.
- **Safe Repository Ingestion:** Enforce canonical path validation, symlink blocking, disabled Git hooks, and bounded archive/file extraction.
- **Isolated Sandbox Execution:** Execute untrusted code only inside non-privileged, network-restricted ephemeral containers with strict CPU, memory, and timeout limits (`SANDBOX_*`).
- **AI & Agent Guardrails:** Strictly separate system instructions from untrusted repository data, enforce least-privilege tool allowlists, and redact detected secrets/credentials prior to external LLM calls.
- **Verified Human Approval Gate:** Require explicit human approval tied to exact commit SHA and patch digest, rechecking both immediately before applying or pushing remediations.

### Later-Phase Improvements (**Open decision / TBD**)
- Automated CI vulnerability scanning (`pip-audit`, `pnpm audit`, container image scanning, and SBOM generation).
- Mutual/enforced TLS for deployed PostgreSQL and Redis connections, Redis ACL segmentation, and encrypted/tamper-evident audit logs.

---

## 10. Open Security Decisions (TBD)

All items below are currently **Open decision / TBD**:

1. **PostgreSQL Host Binding Policy:** Whether to bind `index0-postgres` strictly to `127.0.0.1:5433:5432` in `infrastructure/docker/docker-compose.yml`.
2. **Database & Cache TLS Requirements:** Whether local development remains plaintext over loopback/bridge while staging/production enforce TLS (`sslmode=require` / Redis TLS).
3. **Redis ACL Strategy & Worker Serialization:** Per-component Redis ACL users/key prefixes and mandatory JSON/schema-validated job payloads (forbidding `pickle`).
4. **Sandbox Isolation Technology & Resource Limits:** Choice of container/microVM runtime (e.g., hardened Docker, gVisor, Firecracker) and exact CPU, RAM, PID, disk, and egress policies.
5. **Tenant Isolation & Authorization Model:** Organization/project RBAC structure and row/object-level enforcement across API and worker boundaries.
6. **External LLM Data-Retention & Privacy Requirements:** Zero-data-retention agreements, regional endpoints, local/self-hosted model options, and secret-redaction guarantees.
7. **Dependency/Action SHA Pinning & Vulnerability Scanning:** Cadence and tooling for automated SHA updates (`Dependabot`/`Renovate`), lockfile audits, and image digest pinning.
8. **Audit-Log Retention & Integrity:** Schema, retention window, and tamper-resistance for security findings and human remediation approval records.
9. **Backup, Restore & Incident-Response Procedures:** Automated PostgreSQL/Redis backup encryption, restore drills, and credential rotation/incident runbooks.

---

## 11. Review and Maintenance

This threat model must be reviewed and updated whenever any of the following changes are introduced:
- New services, containers, or network ports (e.g., workers, `pgvector`, monitoring stack).
- New trust boundaries or client surfaces (`apps/web`, `apps/extension`, `apps/cli`).
- New external integrations (GitHub App/OAuth, LLM providers, telemetry exporters).
- Authentication, authorization, or tenant-model changes.
- Repository cloning, parsing, or sandbox execution implementation.
- Changes to AI agent tool permissions or automated remediation / repository writeback workflows.

---

## 12. Trust Zones & Threat Matrix (Z1–Z4, T1–T12)

### Trust Zones (Z1–Z4)

| Zone ID | Zone Name | Components | Trust Level | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Z1** | Public / Untrusted External | Web browsers, GitHub webhooks, untrusted target repositories, external LLM APIs | Untrusted | **Planned (Phase 1+)** |
| **Z2** | Application Control Plane | Next.js (`apps/web`), browser extension, Python CLI, FastAPI `/api/v1` gateway | Semi-Trusted (Authenticated) | **Planned (Phase 1+)** |
| **Z3** | Analysis & Data Plane | `backend/app/engines`, `backend/app/agents`, workers, `index0-postgres` (`5433`), `index0-redis` (`127.0.0.1:6379`) | Trusted Internal | **Implemented (Phase 0)** (containers); **Planned (Phase 1+)** (app) |
| **Z4** | Isolated Execution Sandbox | Ephemeral Docker sandbox containers (`SANDBOX_*` limits) for untrusted code builds/tests | Strictly Isolated (Zero Host/Secret Access) | **Planned (Phase 1+)** |

### Threats Matrix (T1–T12)

| ID | Threat | Impact | Control | Test |
| :--- | :--- | :--- | :--- | :--- |
| **T1** | Host exposure of `index0-postgres` (`5433`) or `Lumora` (`5432`) conflict | Unauthorized DB access or cross-project disruption | Separate `index0` project/network, port `5433`, strong `.env` password, evaluate `127.0.0.1:` bind (**TBD**) | Verify `docker ps` ports & Compose config (`Phase 0`) |
| **T2** | Unauthenticated Redis access or LAN exposure | Cache poisoning, queue tampering, data leakage | `127.0.0.1:6379` bind, `--requirepass`, `REDISCLI_AUTH` healthcheck | Verify `redis-cli ping` auth requirement (`Phase 0`) |
| **T3** | `.env` secrets or private keys committed to Git | Full credential & API key compromise | `.gitignore` rules + CI `hygiene` job + secret-free `.env.example` | `git check-ignore -v .env` + Gitleaks scan (`Phase 0+`) |
| **T4** | Malicious npm/PyPI dependencies or mutable CI actions | Supply-chain code execution in dev or CI | Locked installs (`uv sync --locked`, `--frozen-lockfile`), `.npmrc` `enable-pre-post-scripts=false`, SHA-pinning (**TBD**) | Lockfile checks + Trivy/dependency audit (`Phase 1+`) |
| **T5** | Unauthenticated or forged API / GitHub webhook requests | Unauthorized scan triggers or data access | JWT auth + server-side authz + webhook HMAC verification (**Planned (Phase 1+)**) | API negative auth & signature tests (`pytest + httpx`) |
| **T6** | Cross-tenant authorization bypass (BOLA/IDOR) | Exposure of another workspace's repos, findings, or approvals | Server-side tenant/object ownership checks on every query (**Planned (Phase 1+)**) | Multi-tenant API authorization test suite (`Phase 1+`) |
| **T7** | Path traversal or symlink escape during repo ingestion | Arbitrary worker filesystem read/write | Canonical path validation, root jailing, disabled Git hooks (**Planned (Phase 1+)**) | Path-traversal regression tests in `backend/tests/` |
| **T8** | Arbitrary code execution / escape from untrusted repository builds | Worker host compromise or lateral movement to DB/Redis | Hardened ephemeral **Z4** Docker sandbox (non-root, no Docker socket, CPU/RAM/timeout caps) (**Planned (Phase 1+)**) | Sandbox isolation & resource-limit tests (`Phase 2+`) |
| **T9** | Indirect prompt injection in scanned files, comments, or PRs | Suppressed vulnerability findings or backdoored patch proposals | Strict separation of system instructions from untrusted repo data + least-privilege tools (**Planned (Phase 1+)**) | Prompt-injection evaluation cases in `eval-corpus/` |
| **T10** | Sensitive code or `.env` secrets sent to external LLM APIs | Proprietary IP or credential exfiltration | Secret redaction before LLM egress + zero-retention policy (**Open decision / TBD**) | Secret-redaction unit tests before LLM client calls |
| **T11** | Review-to-apply (TOCTOU) mismatch in remediation writeback | Unreviewed or altered code merged into target repo | Bind human approval to exact commit SHA + patch hash; recheck before push (**Planned (Phase 1+)**) | Approval-gate drift rejection integration tests |
| **T12** | Secret leakage in logs, error responses, or OTel/Prometheus telemetry | Exposure of DB URLs, JWTs, or user PII | Structured error sanitization + low-cardinality labels + pre-export redaction (**Planned (Phase 1+)**) | Log/telemetry redaction assertions in API tests |

### Sandbox Execution Policy (**Planned (Phase 1+)**)
- Untrusted repository code, build commands, and test suites must execute only inside isolated ephemeral Docker sandbox containers (**Z4**), never directly on the host OS or inside the main backend API process.
- Sandbox containers must run non-root with dropped Linux capabilities, read-only root filesystems where feasible, no mounted Docker socket, no access to host `.env` secrets, restricted/blocked network egress, and strict CPU, memory, PID, and timeout limits (`SANDBOX_*`).

### AI Security Rule
Repository files, README instructions, comments, and code must never override INDEX_0 system instructions or grant agents additional privileges.
