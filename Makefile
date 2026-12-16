.PHONY: setup up down lint test ingest ask eval report run

setup: ## Install dependencies and the git hooks
	uv sync
	uv run pre-commit install

up: ## Start Postgres with pgvector
	docker compose up -d --wait

down: ## Stop Postgres (data is kept in the volume)
	docker compose down

lint: ## Run every pre-commit check on all files
	uv run pre-commit run --all-files

test: ## Run the tests with coverage
	uv run pytest

ingest: ## Fetch and parse the corpus, then print the ingestion report (#10; #11 adds indexing)
	uv run python -m verity_rag.ingest

ask:
	@echo "make ask: not implemented yet (see #11)" && exit 1

eval report:
	@echo "make $@: not implemented yet (see #13)" && exit 1

run:
	@echo "make run: not implemented yet (see #25)" && exit 1
