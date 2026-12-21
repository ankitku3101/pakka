.PHONY: setup dev lint test

setup:
	uv --directory backend sync
	pnpm --dir web install

dev:
	docker compose -f infra/docker-compose.yml up -d --build
	pnpm --dir web dev

lint:
	uv --directory backend run ruff check .
	uv --directory backend run ruff format --check .
	uv --directory backend run mypy src tests
	pnpm --dir web lint
	pnpm --dir web typecheck

test:
	uv --directory backend run pytest
	pnpm --dir web test
