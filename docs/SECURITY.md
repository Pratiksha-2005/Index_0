# INDEX_0 — Security Policy & Practices

> **Status:** Phase 0 Foundation  
> **Scope:** Documents confirmed Phase 0 security controls alongside planned application security measures. Threat modeling (`docs/THREAT_MODEL.md`) and observability metrics (`docs/METRICS.md`) will be covered in dedicated documents in later steps.

---

## 1. Confirmed Phase 0 Security Controls

### Environment Variables & Secret Hygiene
- **Git Exclusion:** `.gitignore` ignores `.env` and `.env.*` while explicitly preserving `!.env.example` and `!.env.*.example`.
- **Template Discipline:** `.env.example` contains only non-secret placeholders (`CHANGE_ME`, `CHANGE_ME_TO_A_STRONG_PASSWORD`, or empty values). Real credentials must reside only in local `.env` files or secret stores.
- **Private Key & Credential File Exclusions:** `.gitignore` excludes `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.crt`, `*.cer`, `*.der`, `*.jks`, `*.keystore`, `*.secrets`, and `*credentials*.json`.
- **Automated CI Hygiene Check:** `.github/workflows/ci.yml` includes a `hygiene` job verifying `.env.example` exists, `.env` is not tracked in Git (`git ls-files --error-unmatch .env` must fail), and `.env` is ignored by `.gitignore`.

### Database & Cache Hardening (Local Docker Compose)
- **No Hardcoded Secrets in Compose:** `infrastructure/docker/docker-compose.yml` reads `INDEX0_DB_PASSWORD` and `INDEX0_REDIS_PASSWORD` from environment interpolation rather than hardcoding credentials.
- **Redis Authentication:** `index0-redis` enforces `--requirepass ${INDEX0_REDIS_PASSWORD}` and passes health checks via `REDISCLI_AUTH` inside the container environment so the password is not exposed in `redis-cli` command-line arguments or logs.
- **Localhost Binding for Redis:** `index0-redis` binds host port `6379` strictly to `127.0.0.1:6379:6379`, preventing external LAN exposure.
- **Container & Network Isolation:** Services run on a dedicated Docker bridge network (`index0_network`) without host networking and with separate named volumes (`index0_postgres_data`, `index0_redis_data`).

### Dependency & Package Manager Controls
- **Safe pnpm Lifecycle Defaults:** Root `.npmrc` sets `enable-pre-post-scripts=false` so dependency pre/post lifecycle scripts are not enabled globally, and `node-linker=isolated` prevents undeclared phantom dependencies.
- **Locked Installations:** CI enforces deterministic installs via `pnpm install --frozen-lockfile` and `uv sync --locked`.

---

## 2. Planned Security Controls (Not Yet Implemented)

| Control Area | Planned Approach | Status |
| :--- | :--- | :--- |
| **Input Validation** | Strict Pydantic v2 schema validation on all FastAPI inputs and path/query parameters | **Planned** |
| **Authentication** | JWT access/refresh tokens (`python-jose[cryptography]`, `HS256` template config) and password hashing (`passlib[bcrypt]`) | **Planned / TBD** |
| **Authorization & Approval Gates** | Server-side RBAC/ownership checks and mandatory human approval before applying any code remediation | **Planned / TBD** |
| **Webhook Verification** | Cryptographic signature verification for inbound GitHub webhooks (`GITHUB_WEBHOOK_SECRET`) | **Planned** |
| **Execution Sandbox Isolation** | Containerized, resource-limited execution (`SANDBOX_TIMEOUT_SECONDS`, `SANDBOX_MEMORY_LIMIT`, `SANDBOX_CPU_LIMIT`, network/privilege restrictions) for untrusted repo code | **Planned / TBD** |
| **HTTP Security Headers & CORS** | Explicit CORS allowlists (`APP_BASE_URL`), rate limiting via Redis, and security headers | **Planned / TBD** |
| **Secrets Management in Production** | Cloud/platform secret manager injection and key rotation procedures | **TBD** |
| **Dependency & Vulnerability Scanning** | Automated dependency auditing (`pip-audit`, `pnpm audit`, Dependabot/Renovate, static analysis in CI) | **Planned / TBD** |

---

## 3. Secure Development Practices

1. **Never commit `.env`, API keys, JWT secrets, or GitHub private keys.** Always check `git status --short` before staging commits.
2. **Never print or log secrets** in terminal output, application logs, or CI workflows.
3. **Keep `backend/uv.lock` and `pnpm-lock.yaml` updated cleanly** when intentionally changing dependencies, and review lockfile diffs.
4. **Verify URI encoding** when passwords with special characters are placed in connection URLs (`DATABASE_URL`, `DATABASE_TEST_URL`, `REDIS_URL`).
5. **Report security issues privately** according to repository maintainer guidelines (disclosure contact/process **TBD**).
