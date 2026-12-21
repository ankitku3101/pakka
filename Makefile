.PHONY: setup dev gen-types types-in-sync lint test

# relative to backend/ and web/ (uv/pnpm cd there); absolute paths break openapi-typescript on spaces
OPENAPI = ../contracts/openapi.json
SCHEMA = ../web/src/lib/api/schema.ts

setup:
	uv --directory backend sync
	pnpm --dir web install

dev:
	docker compose -f infra/docker-compose.yml up -d --build
	pnpm --dir web dev

gen-types:
	uv --directory backend run python -m pakka.api.openapi "$(OPENAPI)"
	pnpm --dir web exec openapi-typescript "$(OPENAPI)" -o "$(SCHEMA)"

# regenerate into .types-check/ and fail if the committed files differ
types-in-sync:
	"$(MAKE)" gen-types OPENAPI=../.types-check/openapi.json SCHEMA=../.types-check/schema.ts
	git diff --no-index --ignore-cr-at-eol --exit-code contracts/openapi.json .types-check/openapi.json
	git diff --no-index --ignore-cr-at-eol --exit-code web/src/lib/api/schema.ts .types-check/schema.ts

lint: types-in-sync
	uv --directory backend run ruff check .
	uv --directory backend run ruff format --check .
	uv --directory backend run mypy src tests
	pnpm --dir web lint
	pnpm --dir web typecheck

test:
	uv --directory backend run pytest
	pnpm --dir web test
