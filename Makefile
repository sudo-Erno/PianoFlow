.PHONY: dev lint test typecheck build up down logs config
dev:        ; ./scripts/dev.sh
lint:       ; cd backend && uv run ruff check .
test:       ; cd backend && uv run pytest -q && cd ../frontend && npx vitest run
typecheck:  ; cd frontend && npm run typecheck
build:      ; cd frontend && npm run build
config:     ; docker compose config -q
up:         ; docker compose up -d --build
down:       ; docker compose down
logs:       ; docker compose logs -f --tail=100
