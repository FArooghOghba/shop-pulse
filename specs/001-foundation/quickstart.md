# Quickstart Validation: 001-foundation

Prerequisites: `uv` 0.13+, Docker Engine with Compose v2, `make` (optional).

## 1. Bootstrap the Python environment

```bash
cp .env.example .env
uv sync --locked
uv run pre-commit install
```

Expected: Python 3.13 virtual environment created, `shop_pulse` importable,
pre-commit hook installed.

## 2. Run quality gates

```bash
make check
# or explicitly:
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src tests
uv run pytest -q
docker compose config --quiet
```

Expected: all commands exit 0; the package smoke test passes.

Run all pre-commit hooks:

```bash
uv run pre-commit run --all-files
```

Expected: all hooks pass (`Passed` or `Skipped`).

## 3. Start local infrastructure

```bash
docker compose up -d --wait
docker compose ps
```

Expected: `postgres`, `minio`, and `clickhouse` are `running` and `healthy`
(MinIO may take ~15 seconds on first start).

Endpoint checks:

```bash
curl -fsS http://127.0.0.1:9000/minio/health/live
curl -fsS http://127.0.0.1:8123/ping
```

Expected: MinIO health returns HTTP 200; ClickHouse ping returns `Ok.`.

Stop:

```bash
docker compose down
```

Named volumes (`shop-pulse-postgres-data`, `shop-pulse-minio-data`,
`shop-pulse-clickhouse-data`, `shop-pulse-clickhouse-logs`) persist until
explicitly removed with `docker compose down -v`.
