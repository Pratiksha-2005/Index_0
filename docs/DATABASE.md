# INDEX_0 — Database & Cache Infrastructure

> **Status:** Phase 0 Infrastructure Configured (Application Models & Migrations Pending)  
> **Security Note:** Never store or document real passwords or `.env` secrets in this file.

---

## 1. Confirmed Data Services (Phase 0)

Both stateful services are defined in `infrastructure/docker/docker-compose.yml` under the dedicated Docker Compose project **`index0`** and attached to the isolated bridge network **`index0_network`**.

### PostgreSQL (`postgres` service)

| Property | Confirmed Configuration |
| :--- | :--- |
| **Service Name** | `postgres` |
| **Container Name** | `index0-postgres` |
| **Image** | `postgres:16-alpine` |
| **Restart Policy** | `unless-stopped` |
| **Port Mapping** | `5433:5432` (host port `5433` -> container port `5432`) |
| **Primary Database** | `index0` (`POSTGRES_DB=index0`) |
| **Test Database** | `index0_test` (created locally for test runs; referenced by `DATABASE_TEST_URL` in `.env.example`) |
| **Database User** | `index0` (`POSTGRES_USER=index0`) |
| **Password Variable** | `INDEX0_DB_PASSWORD` (read from environment; never hardcoded) |
| **Persistent Volume** | `index0_postgres_data` mounted at `/var/lib/postgresql/data` |
| **Health Check** | `pg_isready -U index0 -d index0` (`interval: 10s`, `timeout: 5s`, `retries: 5`, `start_period: 10s`) |

### Redis (`redis` service)

| Property | Confirmed Configuration |
| :--- | :--- |
| **Service Name** | `redis` |
| **Container Name** | `index0-redis` |
| **Image** | `redis:7-alpine` |
| **Restart Policy** | `unless-stopped` |
| **Port Binding** | `127.0.0.1:6379:6379` (bound to localhost only on host) |
| **Persistence** | Append-Only File (AOF) enabled (`--appendonly yes`) |
| **Authentication** | `--requirepass ${INDEX0_REDIS_PASSWORD}` and `REDISCLI_AUTH: ${INDEX0_REDIS_PASSWORD}` |
| **Database Index** | `0` (default Redis database index for local dev templates) |
| **Persistent Volume** | `index0_redis_data` mounted at `/data` |
| **Health Check** | `redis-cli ping \| grep -qx PONG` (`interval: 10s`, `timeout: 5s`, `retries: 5`, `start_period: 10s`) |

---

## 2. Connection Configuration (No Secrets)

Connection strings are configured via environment variables in `.env` (ignored by Git) using the template in `.env.example`:

- **Backend SQLAlchemy + psycopg (`backend/pyproject.toml` includes `sqlalchemy` and `psycopg[binary]`):**
  - Primary DB URL format: `postgresql+psycopg://index0:<URL_ENCODED_PASSWORD>@localhost:5433/index0`
  - Test DB URL format: `postgresql+psycopg://index0:<URL_ENCODED_PASSWORD>@localhost:5433/index0_test`
  - *Note:* If a password contains URI-reserved characters (such as `@`, `:`, `/`, `#`, or `%`), percent-encode the password inside `DATABASE_URL` and `DATABASE_TEST_URL` while keeping the raw password in `INDEX0_DB_PASSWORD`.
- **Redis (`backend/pyproject.toml` includes `redis`):**
  - Host Windows applications: `redis://:<INDEX0_REDIS_PASSWORD>@localhost:6379/0`
  - Containers inside `index0_network`: `redis://:<INDEX0_REDIS_PASSWORD>@redis:6379/0`

### Host Environment Isolation
Port `5433` is used intentionally so INDEX_0 never collides with any other local PostgreSQL installation on default port `5432`. All volumes (`index0_postgres_data`, `index0_redis_data`) and networks (`index0_network`) are dedicated strictly to INDEX_0.

---

## 3. Planned Data Layer (Not Yet Implemented)

No SQLAlchemy models, database tables, Redis key schemas, or Alembic migrations exist yet. The following items are **Planned** or **TBD**:

- **ORM & Session Management (`backend/app/db/`):** SQLAlchemy declarative `Base`, engine/session lifecycle, and FastAPI dependency injection (**Planned**).
- **Schema & Domain Models:** Tables for users, repositories, scans, security findings, reviews, remediation proposals, and approval audit logs (**Planned / TBD** — no tables are finalized yet).
- **Migrations (`backend/migrations/`):** Alembic is installed in `backend/pyproject.toml`, but `alembic.ini` and `backend/migrations/env.py` have not been initialized yet (**Planned**).
- **Vector Storage (`pgvector`):** `.env.example` notes `PostgreSQL + pgvector`, while `infrastructure/docker/docker-compose.yml` currently uses `postgres:16-alpine`. Switching to a `pgvector`-enabled image or installing the extension, along with embedding dimensions and vector index types (e.g., HNSW / IVFFlat), is **TBD**.
- **Indexing & Query Performance:** Primary, composite, and vector indexing strategies will be defined alongside Phase 1/2 schema migrations (**TBD**).
- **Redis Key Namespaces & TTLs:** Caching, rate-limiting, session, and worker queue key structures are **TBD**.
- **Backup & Restore Strategy:** Automated logical backups (`pg_dump`), Redis AOF snapshot retention, and disaster-recovery procedures are **TBD**.
