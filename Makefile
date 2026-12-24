.PHONY: setup check-env dev studio chat migrate index eval-rag eval-answers gen-types types-in-sync lint lint-backend lint-web test test-backend test-web

# local compose db by default; an env var you set wins (CI sets its own)
export DATABASE_URL ?= postgresql://pakka:pakka@localhost:5433/pakka

# relative to backend/ and web/ (uv/pnpm cd there); absolute paths break openapi-typescript on spaces
OPENAPI = ../contracts/openapi.json
SCHEMA = ../web/src/lib/api/schema.ts

setup:
	uv --directory backend sync
	pnpm --dir web install

check-env:
	uv --directory backend run python -m pakka.check_env

dev:
	docker compose -f infra/docker-compose.yml up -d --build
	pnpm --dir web dev

# LangGraph Studio on the F1 graph (backend/langgraph.json)
studio:
	uv --directory backend run langgraph dev

# talk to the F1 graph in the terminal: real LLMs, dev store, Postgres checkpoints
# PYTHONUTF8: piped output on Windows is cp1252, which can't print Hindi or ₹
chat:
	PYTHONUTF8=1 uv --directory backend run python -m pakka.chat

migrate:
	uv --directory backend run python -m pakka.db.migrate

# rebuild the knowledge index: docs/policies/ + dev-store products, embedded by Gemini
index: migrate
	uv --directory backend run python -m pakka.knowledge.index

# retrieval recall@5 / MRR on the real questions in backend/eval-data/retrieval.csv
eval-rag:
	PYTHONUTF8=1 uv --directory backend run python -m pakka.evals.retrieval

# real search + reply on the same questions -> backend/eval-results/answers.jsonl (PLAN 2.4)
eval-answers:
	PYTHONUTF8=1 uv --directory backend run python -m pakka.evals.answers

gen-types:
	uv --directory backend run python -m pakka.api.openapi "$(OPENAPI)"
	pnpm --dir web exec openapi-typescript "$(OPENAPI)" -o "$(SCHEMA)"

# regenerate into .types-check/ and fail if the committed files differ
types-in-sync:
	"$(MAKE)" gen-types OPENAPI=../.types-check/openapi.json SCHEMA=../.types-check/schema.ts
	git diff --no-index --ignore-cr-at-eol --exit-code contracts/openapi.json .types-check/openapi.json
	git diff --no-index --ignore-cr-at-eol --exit-code web/src/lib/api/schema.ts .types-check/schema.ts

# split per side so CI can run each on its own (.github/workflows/)
lint: types-in-sync lint-backend lint-web

lint-backend:
	uv --directory backend run ruff check .
	uv --directory backend run ruff format --check .
	uv --directory backend run mypy src tests

lint-web:
	pnpm --dir web lint
	pnpm --dir web typecheck

test: test-backend test-web

test-backend:
	uv --directory backend run pytest

test-web:
	pnpm --dir web test
