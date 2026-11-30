UV := uv run

all: fmt lint test build

fmt:
	@$(UV) ruff format .
	@$(UV) ruff check --fix .

lint:
	@$(UV) ruff format --check --diff .
	@$(UV) ruff check .
	@$(UV) ty check .

test: run-dependencies
	@$(UV) pytest . -vvv

build:
	@docker build .

reset-migrations:
	@$(UV) alembic downgrade base
	@$(UV) alembic upgrade head

run-migrations:
	@$(UV) alembic upgrade head

run-dependencies:
	@docker compose --file compose.yml up --detach

run: run-migrations run-dependencies
	@FASTAPI_OTEL_AUTO_CONFIGURE=true \
		OTEL_SERVICE_NAME=my-api \
		OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318 \
		$(UV) fastapi run

run-monitoring:
	@docker compose --file monitoring/compose.yml up --detach

bump-version:
	@uv version --bump=patch
	@uv version --short > VERSION

K6_IMAGE := grafana/k6:1.4.0
K6_ENV := -e BASE_URL -e K6_ISSUER -e K6_CLIENT_ID -e K6_CLIENT_SECRET

perf-smoke:
	@docker run --rm --network host \
		-v $(PWD)/tests/performance:/scripts:ro \
		$(K6_ENV) \
		$(K6_IMAGE) run /scripts/smoke.js

perf-load:
	@docker run --rm --network host \
		-v $(PWD)/tests/performance:/scripts:ro \
		$(K6_ENV) \
		$(K6_IMAGE) run /scripts/load.js
