.PHONY: help install lint test dev down clean
.DEFAULT_GOAL := help

COMPOSE_PROJECT := index0
ENV_FILE := .env
COMPOSE_FILE := infrastructure/docker/docker-compose.yml

JS_WORKSPACE_PKGS := $(wildcard apps/*/package.json packages/*/package.json)

help:
	@echo "INDEX_0 Monorepo Task Runner"
	@echo ""
	@echo "Usage: make <target>"
	@echo ""
	@echo "Targets:"
	@echo "  install  Install JS/TS workspace and Python (uv) dependencies if present"
	@echo "  lint     Run linters across initialized JS/TS and Python workspaces"
	@echo "  test     Run test suites across initialized JS/TS and Python workspaces"
	@echo "  dev      Start Docker infrastructure and available dev servers"
	@echo "  down     Stop Docker Compose infrastructure services"
	@echo "  clean    Remove build and cache artifacts"

install:
	@if [ -f "package.json" ]; then \
		echo "[install] Installing pnpm workspace dependencies..."; \
		pnpm install; \
	else \
		echo "[install] Root package.json not found; skipping pnpm install."; \
	fi
	@if [ -f "backend/pyproject.toml" ]; then \
		echo "[install] Syncing backend Python dependencies with uv..."; \
		(cd backend && uv sync); \
	else \
		echo "[install] backend/pyproject.toml not found yet; skipping backend."; \
	fi
	@if [ -f "apps/cli/pyproject.toml" ]; then \
		echo "[install] Syncing CLI Python dependencies with uv..."; \
		(cd apps/cli && uv sync); \
	else \
		echo "[install] apps/cli/pyproject.toml not found yet; skipping CLI."; \
	fi

lint:
	@if [ -n "$(JS_WORKSPACE_PKGS)" ]; then \
		echo "[lint] Running Turborepo lint..."; \
		pnpm lint; \
	else \
		echo "[lint] No JS/TS workspace packages found yet; skipping pnpm lint."; \
	fi
	@if [ -f "backend/pyproject.toml" ]; then \
		echo "[lint] Running backend ruff check..."; \
		(cd backend && uv run ruff check .); \
	else \
		echo "[lint] backend/pyproject.toml not found yet; skipping backend lint."; \
	fi
	@if [ -f "apps/cli/pyproject.toml" ]; then \
		echo "[lint] Running CLI ruff check..."; \
		(cd apps/cli && uv run ruff check .); \
	else \
		echo "[lint] apps/cli/pyproject.toml not found yet; skipping CLI lint."; \
	fi

test:
	@if [ -n "$(JS_WORKSPACE_PKGS)" ]; then \
		echo "[test] Running Turborepo test..."; \
		pnpm test; \
	else \
		echo "[test] No JS/TS workspace packages found yet; skipping pnpm test."; \
	fi
	@if [ -f "backend/pyproject.toml" ]; then \
		echo "[test] Running backend pytest..."; \
		(cd backend && uv run pytest); \
	else \
		echo "[test] backend/pyproject.toml not found yet; skipping backend tests."; \
	fi
	@if [ -f "apps/cli/pyproject.toml" ]; then \
		echo "[test] Running CLI pytest..."; \
		(cd apps/cli && uv run pytest); \
	else \
		echo "[test] apps/cli/pyproject.toml not found yet; skipping CLI tests."; \
	fi

dev:
	@if [ -f "$(COMPOSE_FILE)" ]; then \
		if [ ! -f "$(ENV_FILE)" ]; then \
			echo "[dev] Error: $(ENV_FILE) not found. Copy .env.example to .env and configure secrets first." >&2; \
			exit 1; \
		fi; \
		echo "[dev] Starting Docker infrastructure from $(COMPOSE_FILE)..."; \
		docker compose -p $(COMPOSE_PROJECT) --env-file $(ENV_FILE) -f "$(COMPOSE_FILE)" up -d; \
	else \
		echo "[dev] No Docker Compose file found yet; skipping container startup."; \
	fi
	@if [ -f "backend/app/main.py" ] && [ -n "$(JS_WORKSPACE_PKGS)" ]; then \
		echo "[dev] Starting FastAPI backend and JS/TS dev servers..."; \
		trap 'kill 0' EXIT INT TERM; \
		(cd backend && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000) & \
		pnpm dev; \
	elif [ -f "backend/app/main.py" ]; then \
		echo "[dev] Starting FastAPI backend..."; \
		(cd backend && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000); \
	elif [ -n "$(JS_WORKSPACE_PKGS)" ]; then \
		echo "[dev] Starting JS/TS dev servers..."; \
		pnpm dev; \
	else \
		echo "[dev] No application entrypoints found yet; skipping dev servers."; \
	fi

down:
	@if [ -f "$(COMPOSE_FILE)" ]; then \
		echo "[down] Stopping Docker infrastructure from $(COMPOSE_FILE)..."; \
		if [ -f "$(ENV_FILE)" ]; then \
			docker compose -p $(COMPOSE_PROJECT) --env-file $(ENV_FILE) -f "$(COMPOSE_FILE)" down; \
		else \
			docker compose -p $(COMPOSE_PROJECT) -f "$(COMPOSE_FILE)" down; \
		fi; \
	else \
		echo "[down] No Docker Compose file found yet; nothing to stop."; \
	fi

clean:
	@echo "[clean] Removing build and cache artifacts..."
	@rm -rf .turbo coverage htmlcov playwright-report test-results \
		apps/*/.next apps/*/dist apps/*/build apps/*/.output apps/*/.wxt apps/*/.turbo \
		packages/*/dist packages/*/build packages/*/.turbo \
		backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache \
		apps/cli/.pytest_cache apps/cli/.mypy_cache apps/cli/.ruff_cache
	@find backend apps/cli -type d -name "__pycache__" -prune -exec rm -rf {} + 2>/dev/null || true
	@echo "[clean] Done."
