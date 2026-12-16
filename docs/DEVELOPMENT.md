# INDEX_0 — Development Guide

> **Status:** Phase 0 Foundation  
> **Primary Dev OS Documented:** Windows (PowerShell), with POSIX `Makefile` equivalents noted where applicable.

---

## 1. Prerequisites

Verified tools used in Phase 0:
- **Git**
- **Node.js `>=22`** (configured in `package.json` `engines.node` and enforced by `engine-strict=true` in `.npmrc`)
- **pnpm `9.15.9`** (pinned via `packageManager` in `package.json`)
- **Python `3.13.9`** (`backend/.python-version`; `backend/pyproject.toml` supports `>=3.11`)
- **uv** (Python package and virtual environment manager)
- **Docker Desktop** (with Docker Compose v2 for local PostgreSQL and Redis)

---

## 2. Repository Structure

| Path | Purpose | Phase 0 Status |
| :--- | :--- | :--- |
| `apps/web/` | Next.js web application | Empty scaffold |
| `apps/extension/` | Browser extension (TypeScript) | Empty scaffold |
| `apps/cli/` | Python CLI | Empty scaffold |
| `backend/` | FastAPI backend (`pyproject.toml`, `.python-version`, `uv.lock`, `.venv/`) | Configured & locked; `app/` and `tests/` empty |
| `packages/` | Shared workspaces (`api-contracts`, `shared-types`, `eslint-config`, `tsconfig`) | Empty scaffolds |
| `infrastructure/docker/` | `docker-compose.yml` for `index0-postgres` and `index0-redis` | Configured |
| `.github/workflows/ci.yml` | GitHub Actions CI pipeline | Configured |
| `docs/` | Project documentation (`PRD`, `ARCHITECTURE`, `DATABASE`, `API`, `SECURITY`, `DEVELOPMENT`) | Configured |

---

## 3. Environment Setup

1. Copy `.env.example` to `.env` at the repository root (if `.env` does not already exist):
   ```powershell
   Copy-Item .env.example .env
   ```
2. Update `.env` locally with strong credentials (never commit `.env`):
   - Set `INDEX0_DB_PASSWORD` and update `DATABASE_URL` and `DATABASE_TEST_URL` to match (URL-encoding special characters if needed, on port `5433`).
   - Set `INDEX0_REDIS_PASSWORD` and update `REDIS_URL` to `redis://:<password>@localhost:6379/0`.

---

## 4. Installing Dependencies

### Root JS/TS Workspace (`pnpm`)
From the repository root (`Index_0/`):
```powershell
pnpm install
```
Verify installed root tools (`turbo` and `typescript`):
```powershell
pnpm exec turbo --version
pnpm exec tsc --version
pnpm list -r
```
*(Note: While `apps/*` and `packages/*` have no `package.json` files yet, `pnpm list -r` displays only the root `index-0` package.)*

### Python Backend (`uv`)
From `backend/`:
```powershell
cd backend
uv sync --locked
```
Verify the backend Python environment and dev tools:
```powershell
uv run python --version
uv run ruff --version
uv run pytest --version
uv tree
```

### Root Task Runners (`make.ps1` / `Makefile`)
On Windows, `.\make.ps1 <task>` provides `install`, `lint`, `test`, `dev`, `down`, and `clean` (mirroring `Makefile`). Currently in Phase 0, `.\make.ps1 lint` and `.\make.ps1 test` safely skip uninitialized JS/TS packages and backend source/test files.
Docker Compose is at `infrastructure/docker/docker-compose.yml`. Container names use `index0-*` prefix. Postgres port is `5433` (`5432` reserved for Lumora).

---

## 5. Local PostgreSQL & Redis (Docker Compose)

Always pass `-p index0`, `--env-file .env`, and `-f infrastructure/docker/docker-compose.yml` from the repository root:

1. **Validate Compose configuration (without printing secrets):**
   ```powershell
   docker compose -p index0 --env-file .env -f infrastructure/docker/docker-compose.yml config --quiet
   ```
2. **Start PostgreSQL and Redis:**
   ```powershell
   docker compose -p index0 --env-file .env -f infrastructure/docker/docker-compose.yml up -d
   ```
3. **Check container health:**
   ```powershell
   docker compose -p index0 -f infrastructure/docker/docker-compose.yml ps
   ```
   - PostgreSQL (`index0-postgres`) is exposed on `localhost:5433` (database `index0`, user `index0`; `index0_test` used for testing).
   - Redis (`index0-redis`) is exposed on `127.0.0.1:6379` (AOF enabled, password auth required).
4. **Stop containers when needed (preserves volumes):**
   ```powershell
   docker compose -p index0 -f infrastructure/docker/docker-compose.yml down
   ```

---

## 6. Validation Commands

### Monorepo & Lockfile Checks
```powershell
pnpm install --frozen-lockfile
git check-ignore -v .env
```

### Backend Checks (`backend/`)
```powershell
cd backend
uv sync --locked
uv run ruff check .   # Once Python files exist in backend/
uv run pytest         # Once test files exist in backend/tests/
```

---

## 7. Common Windows & Phase 0 Notes

- **GNU `make` on Windows:** `make` is not installed by default on Windows; use `.\make.ps1 <task>` in PowerShell.
- **Cross-drive `uv` hardlink warning:** If the `uv` cache is on `C:` and the repo is on `E:`, `uv sync` logs a benign hardlink warning and falls back to copying files.
- **Empty Phase 0 scaffolds:** `pytest` exits with code `5` when no tests exist yet, and `apps/*` / `packages/*` cannot be built or linted until Phase 1 manifests are created.
