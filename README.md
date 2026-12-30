# ShopPulse

An end-to-end e-commerce sales analytics platform with a governed AI analytics
assistant. Orders, refunds, and product price changes flow from a FastAPI +
PostgreSQL OLTP source through a Medallion pipeline into a ClickHouse Gold mart
that a guarded AI agent can query with natural-language questions.

> Status: **E0 (foundation) complete.** The repository, spec-kit governance,
> Python 3.13 toolchain, CI, and a lean local infrastructure stack are ready.
> Application and pipeline code arrive in E1–E6.

## Target Architecture (v1)

```mermaid
flowchart LR
    subgraph OLTP["OLTP source (E1)"]
        API["FastAPI + Pydantic contracts"] --> PG[(PostgreSQL)]
    end

    PG -->|"Airflow incremental extract (E2)"| BRONZE["Bronze: Parquet on S3-compatible storage (E2)"]
    BRONZE -->|"DuckDB validation, quarantine, SCD2 (E3)"| SILVER["Silver: cleaned Parquet + price history"]
    SILVER -->|"Airflow load (E4)"| GOLD["Gold: ClickHouse wide ReplacingMergeTree mart (E4)"]
    GOLD --> ASK["FastAPI POST /api/v1/ask + SQL guardrails (E5)"]
    ASK <--> LLM["OpenAI-compatible LLM"]
    ASK --> GOLD
```

**Scope guardrails:** v1 covers one vertical slice: orders, refunds, and
product price changes. Kafka/CDC, clickstream events, dashboards, and cloud
deployment are explicitly future work.

## Stack

| Layer | Technology |
|---|---|
| Runtime / tooling | Python 3.13, uv, Ruff, mypy strict, pytest, pre-commit, GitHub Actions |
| OLTP source | FastAPI, Pydantic v2, PostgreSQL 16 |
| Orchestration | Apache Airflow 3.4.1 (`python3.13` image, added in E2) |
| Bronze lake | Parquet in S3-compatible object storage (MinIO API) |
| Silver transform | DuckDB (Pandas vs DuckDB ADR in E3) |
| Gold warehouse | ClickHouse 26.12, denormalized wide mart, `ReplacingMergeTree` |
| AI analytics | FastAPI `/api/v1/ask`, OpenAI-compatible client (OpenAI, Groq, OpenRouter, Gemini-compatible endpoint) |

Python 3.13 is pinned because the official `apache/airflow:3.4.1-python3.13`
image runs Python 3.13. See [ADR-001](docs/adrs/0001-stack-and-layout.md).

## E0 Quickstart

Prerequisites: `uv` 0.13+, Docker Engine with Compose v2, and `make` (optional).

```bash
make setup          # copies .env.example -> .env, uv sync, installs pre-commit
make check          # ruff check, mypy --strict, pytest, compose config check
make up             # docker compose up -d --wait (postgres, minio, clickhouse)
make ps
curl -fsS http://127.0.0.1:9000/minio/health/live
curl -fsS http://127.0.0.1:8123/ping
make down
```

Without `make`:

```bash
cp .env.example .env
uv sync --locked
uv run pre-commit install
uv run pre-commit run --all-files
docker compose up -d --wait
docker compose down
```

Local services bind to `127.0.0.1` only:

| Service | Endpoint | Credentials / database |
|---|---|---|
| PostgreSQL | `127.0.0.1:5433` | `shoppulse` / `shoppulse_local_dev` / db `shoppulse` |
| MinIO API | `127.0.0.1:9000` | `shoppulse` / `shoppulse_local_dev` |
| MinIO console | `http://127.0.0.1:9001` | same as above |
| ClickHouse HTTP | `http://127.0.0.1:8123` | `shoppulse` / `shoppulse_local_dev` / db `shoppulse` |

Override any value in `.env`. These are local-only defaults, not secrets.

> **Local object storage note:** Upstream MinIO community container images are
> no longer published. E0 pins the archived Bitnami build
> `bitnamilegacy/minio:2025.7.23-debian-12-r5` for local development. All code
> talks to the S3 API, so swapping to another S3-compatible service is a
> Compose/config change. See ADR-001.

## Repository Layout

```text
.
├── .github/workflows/ci.yml
├── .specify/                      # constitution, templates, scripts
├── compose.yaml                   # local Postgres, MinIO-compatible S3, ClickHouse
├── docs/adrs/                     # architecture decision records
├── specs/001-foundation/          # E0 spec, plan, tasks, quickstart
├── src/shop_pulse/                # application and pipeline package (E1+)
├── tests/unit/                    # fast tests with no external services
├── AGENTS.md
├── Makefile
├── pyproject.toml
└── .pre-commit-config.yaml
```

## Roadmap

| Epic | Deliverable | Status |
|---|---|---|
| E0 | Repo, spec-kit, constitution, ADR-001, Compose skeleton, pyproject, pre-commit, CI | Done |
| E1 | OLTP schema, contracts, minimal FastAPI endpoints, deterministic data generator | Next |
| E2 | Thin Airflow DAG, Bronze Parquet in S3, idempotent date backfills, Airflow container | Planned |
| E3 | DuckDB Silver transforms, quarantine, deterministic SCD Type 2 price history | Planned |
| E4 | ClickHouse Gold wide mart, `ReplacingMergeTree`, backfill/dedupe tests, benchmark | Planned |
| E5 | Governed `/api/v1/ask` (OpenAI-compatible LLM, read-only ClickHouse user, quotas, AST validator, max 2 retries, audit log), 10-question golden eval | Planned |
| E6 | README polish, architecture/demo, benchmark and eval results, tagged release | Planned |

## Governance & Docs

- [Constitution](.specify/memory/constitution.md)
- [ADR-001: Runtime, Stack, Local Storage, and Repository Layout](docs/adrs/0001-stack-and-layout.md)
- [E0 Specification](specs/001-foundation/spec.md)
- [E0 Quickstart Validation](specs/001-foundation/quickstart.md)
- [Agent Guide](AGENTS.md)

## Future Work (Out of Scope for v1)

- Kafka/CDC with Debezium or outbox ingestion
- Clickstream events and funnel/attribution modeling
- Semantic/metrics layer and richer text-to-SQL evaluation
- Dashboards, cloud deployment, and multi-tenant auth
