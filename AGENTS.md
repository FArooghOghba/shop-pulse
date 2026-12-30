# Agent Guide

## Project

ShopPulse is an e-commerce sales analytics platform and governed AI analytics
assistant. It ingests orders, refunds, and product price changes from a
FastAPI/PostgreSQL OLTP source, processes them through Bronze (Parquet on
S3-compatible storage) and Silver (DuckDB validation, quarantine, SCD Type 2),
and serves a denormalized ClickHouse Gold mart to a guarded `/ask` endpoint
using an OpenAI-compatible LLM client.

Runtime is Python 3.13 (uv-managed) to match the official Airflow 3.4.1 image
used in E2. Feature specs live in `specs/`; decisions live in `docs/adrs/`;
project rules live in `.specify/memory/constitution.md`. See ADR-001 for stack
boundaries and repository layout.

## Current Phase

E0 (foundation) is implemented. Next is E1 (OLTP + contracts). Do not add
Airflow, pipeline code, or LLM code until their epic spec exists.

## Verification

- Tests: `uv run pytest` (`-m "not integration"` for fast local runs)
- Quality gates: `uv run ruff check src tests`,
  `uv run ruff format --check src tests`, `uv run mypy src tests`
- Run everything local: `uv run pre-commit run --all-files` and `make check`
- Compose config: `docker compose config --quiet`
- Stack: `docker compose up -d --wait` / `docker compose down`

TDD is mandatory (Constitution Principle III): strict Red → Green. Write the
failing Given-When-Then test first, confirm it fails, stage and propose it as a
dedicated Red test commit, then implement and propose the Green change
separately. Never mix tests and implementation in one commit.

## Rules

- **Human-in-the-Loop (HITL):** complete only ONE atomic step at a time. Stage
  the files, show the staged diff, propose a conventional commit message, and
  PAUSE. Wait for the user's explicit `Approved` before committing or moving on.
  This applies to both Red test commits and Green implementation commits.
- Work one atomic task from `specs/<feature>/tasks.md` at a time; never bundle
  multiple tasks into one commit. Check off each completed task in `tasks.md`
  in its Green commit.
- **Architecture Notes:** whenever proposing implementation code, include a
  short note naming the SOLID principles and GoF design patterns used, or
  explicitly state that none apply.
- Record significant decisions in `docs/adrs/` before code depends on them.
- Keep task logic in `src/shop_pulse/`; Airflow DAGs stay thin orchestration.
- Never commit `.env` or real API keys.
- The AI layer may query only governed Gold marts using the read-only
  ClickHouse user with quotas; SQL must pass the AST validator.
- Keep v1 inside the approved cut line: no Kafka/CDC, clickstream, dashboards,
  or cloud deployment without a new ADR.
