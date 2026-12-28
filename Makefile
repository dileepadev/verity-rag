.PHONY: setup up down migrate lint test test-integration ingest ask check-golden golden-template page search find eval report ablations smoke calibration-sheet calibrate sweep modes baseline run upload-pages mcp web e2e injection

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

mcp: ## Serve the documents to Claude or an IDE over MCP, on stdin and stdout (needs the index: make ingest E=serving)
	@uv run python -m verity_rag.mcp_server

upload-pages: ## Copy the page images to Supabase Storage (needs SUPABASE_URL, SUPABASE_SECRET_KEY)
	uv run python -m verity_rag.upload_pages

ask: ## Answer a question from the index: make ask Q="..." (E=E0 for an experiment)
	@uv run python -m verity_rag.ask $(if $(E),--experiment $(E)) "$(Q)"

check-golden: ## Check the golden set (FILE=... for another file; quotes need data/parsed/)
	@uv run python -m verity_rag.evals check $(FILE)

golden-template: ## Write a blank golden file to OUT, labels empty: make golden-template OUT=.scratch/golden_v0.jsonl
	@uv run python -m verity_rag.evals template "$(OUT)"

page: ## Print one PDF page's parsed text, to copy a quote: make page DOC=employees-provident-fund-act PAGE=12 (CLEAN=1: after the layout cleanup)
	@uv run python -m verity_rag.evals page "$(DOC)" "$(PAGE)" $(if $(CLEAN),--clean)

search: ## Find a phrase in the parsed pages, ignoring case: make search W="fifty-five years"
	@uv run python -m verity_rag.evals search "$(W)"

find: ## List pages that may answer a question (needs the index): make find Q="..."
	@uv run python -m verity_rag.evals find "$(Q)"

eval: ## Evaluate a split of the golden set: make eval SPLIT=dev (E=E0 by default; resumes; RETRIEVAL=1: no LLM calls; REPEAT=2: the same run again)
	uv run python -m verity_rag.evals run --split $(or $(SPLIT),dev) --experiment $(or $(E),E0) $(if $(RETRIEVAL),--retrieval-only) $(if $(REPEAT),--repeat $(REPEAT))

report: ## Write the Markdown report of the latest run (or RUN=evals/out/[run-id])
	@uv run python -m verity_rag.evals report $(RUN)

ablations: ## Write evals/ablations.md from the reports' JSON summaries
	@uv run python -m verity_rag.evals ablations

smoke: ## The CI eval gate: retrieval on all of dev, answers on the smoke sample, checked against evals/thresholds.yaml
	uv run python -m verity_rag.evals run --split smoke $(if $(E),--experiment $(E))
	uv run python -m verity_rag.evals gate

calibration-sheet: ## Add eval runs' answers, unlabelled, to the judge calibration sheet: make calibration-sheet RUN="evals/out/[run-id] ..."
	uv run python -m verity_rag.evals calibration-sheet $(RUN)

calibrate: ## Judge the labelled answers in the calibration sheet and write the kappa report (HALF=measure: only the held-out half)
	uv run python -m verity_rag.evals calibrate $(if $(HALF),--half $(HALF))

sweep: ## Replay gate 1 thresholds on the latest dev run (RUN=evals/out/[run-id]) and write the PR curve (E8)
	uv run python -m verity_rag.evals sweep $(RUN)

modes: ## Compare fixed and agentic retrieval over their finished runs (E9; RUN="evals/out/[run-id] ..."). Each run first: make eval SPLIT=modes E=E9 REPEAT=2
	uv run python -m verity_rag.evals modes $(or $(RUN),evals/out/E9*-modes-*)

injection: ## Attack the served prompts with the prompt-injection test set (34 cases, fails if one works that is not a known gap)
	uv run python -m verity_rag.evals injection

baseline: ## Save the latest smoke run's metrics as evals/baseline.json (commit it with the change)
	cp evals/out/smoke/smoke.json evals/baseline.json

run: ## Serve the API on http://localhost:8000 (docs at /docs; needs the index and GROQ_API_KEY)
	uv run python -m verity_rag.api

web: ## Run the web app on http://localhost:3000 (make run first, for the API)
	cd web && npm install && npm run dev

e2e: ## Test the web app in a browser, against the API with scripted replies
	cd web && npm ci && npx playwright install chromium && npm run e2e
