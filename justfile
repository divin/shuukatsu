set dotenv-load := false

# Default: format, lint, type-check, and test the project.
default: fmt lint check test frontend-test

# Format the backend code.
fmt:
    cd backend && uv run ruff format .

# Lint the backend code and fix safe issues.
lint:
    cd backend && uv run ruff check --fix .

# Sort Python imports with Ruff.
isort:
    cd backend && uv run ruff check --select I --fix .

# Run non-mutating checks for the backend and Zola site.
check: frontend-check
    cd backend && uv run ruff format --check .
    cd backend && uv run ruff check .
    cd backend && uv run ty check .

# Run backend tests, building the Zola site required by the app test.
test: frontend-build
    cd backend && uv run pytest tests -q

# Run dependency-free frontend tests.
frontend-test: frontend-build
    cd frontend && node --test tests/

# Validate Zola templates and links.
frontend-check:
    zola --root frontend check --skip-external-links

# Build the static site.
frontend-build:
    zola --root frontend build

# Run a local instance, storing test data in .local-data/.
run: frontend-build
    cd backend && SHUUKATSU_DATA_DIR=.local-data uv run uvicorn shuukatsu.app:create_app --factory --host 0.0.0.0 --port 8000

# Install/update the locked Python environment.
sync:
    cd backend && uv sync

# Build the Docker image.
docker-build:
    docker build -t shuukatsu .

# Build and start the container with docker compose.
docker-run:
    docker compose up -d --build
