.PHONY: setup up down migrate lint test test-integration ingest ask eval report run

setup: ## Install dependencies and the git hooks
	uv sync
	uv run pre-commit install

up: ## Start Postgres with pgvector
	docker compose up -d --wait

down: ## Stop Postgres (data is kept in the volume)
	docker compose down

migrate: ## Create or update the database tables (needs DATABASE_URL)
	uv run alembic upgrade head

lint: ## Run every pre-commit check on all files
	uv run pre-commit run --all-files

test: ## Run the unit tests with coverage
	uv run pytest -m "not integration"

test-integration: ## Run the integration tests against Postgres (make up first; needs DATABASE_URL)
	uv run pytest -m integration --no-cov

ingest: ## Fetch, parse and index the corpus, then print the ingestion report (E=E0 for an experiment)
	uv run python -m verity_rag.ingest $(if $(E),--experiment $(E))

ask: ## Answer a question from the index: make ask Q="..." (E=E0 for an experiment)
	@uv run python -m verity_rag.ask $(if $(E),--experiment $(E)) "$(Q)"

eval report:
	@echo "make $@: not implemented yet (see #13)" && exit 1

run:
	@echo "make run: not implemented yet (see #25)" && exit 1
