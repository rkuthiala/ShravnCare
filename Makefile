.PHONY: help dev stop logs api-logs migrate migrate-down test lint format clean

# Default target
help:
	@echo ""
	@echo "AarogyaVahan — Development Commands"
	@echo "────────────────────────────────────"
	@echo "  make dev          Start all services (postgres, redis, api, web, celery)"
	@echo "  make stop         Stop all services"
	@echo "  make logs         Tail logs from all services"
	@echo "  make api-logs     Tail API logs only"
	@echo "  make migrate      Run pending database migrations"
	@echo "  make migrate-down Rollback last migration"
	@echo "  make test         Run full test suite (api + web)"
	@echo "  make test-api     Run API tests only"
	@echo "  make test-web     Run web tests only"
	@echo "  make lint         Lint all code (ruff + eslint)"
	@echo "  make format       Auto-format all code (ruff + prettier)"
	@echo "  make clean        Remove build artifacts and caches"
	@echo "  make seed         Seed local database with development data"
	@echo "  make openapi      Regenerate OpenAPI spec + client SDKs"
	@echo ""

dev:
	docker compose up --build -d
	@echo "Services starting. API → http://localhost:8000/docs | Web → http://localhost:3000"

stop:
	docker compose down

logs:
	docker compose logs -f

api-logs:
	docker compose logs -f api celery-worker celery-beat

migrate:
	docker compose exec api alembic upgrade head

migrate-down:
	docker compose exec api alembic downgrade -1

migrate-create:
	@read -p "Migration name: " name; \
	docker compose exec api alembic revision --autogenerate -m "$$name"

test: test-api test-web

test-api:
	docker compose exec api pytest apps/api/tests -v --tb=short

test-web:
	cd apps/web && npm run test

lint:
	cd apps/api && ruff check .
	cd apps/web && npm run lint

format:
	cd apps/api && ruff format .
	cd apps/web && npm run format

seed:
	docker compose exec api python scripts/seed_dev.py

openapi:
	docker compose exec api python scripts/export_openapi.py
	cd apps/web && npm run generate-client
	cd apps/mobile && dart run build_runner build --delete-conflicting-outputs

clean:
	find apps/api -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find apps/api -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf apps/web/.next apps/web/dist apps/web/node_modules/.cache
	rm -rf apps/mobile/build
