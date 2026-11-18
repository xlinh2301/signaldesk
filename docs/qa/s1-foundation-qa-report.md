# QA Verification Report: Vercel Light Crawler Foundation (S1)

- **Target Ticket**: `VERCEL-LIGHT-CRAWLER-S1`
- **Sub-Spec**: `.ai/sub-specs/SDD-SUB-20260917-VERCEL-LIGHT-CRAWLER-S1-foundation.md`
- **Agent**: `agent-vercel-qa`
- **Role**: Testing / Independent QA Verifier
- **Date**: 2026-09-17
- **Overall Verdict**: **PASS** (Ready for merge; 1 external deployment prerequisite recorded)

---

## 1. Executive Summary

This independent QA audit validated the **S1 Foundation Slice** for the Vercel Light Crawler under `vercel-light/`. All acceptance criteria defined in `SDD-SUB-20260917-VERCEL-LIGHT-CRAWLER-S1-foundation.md` were evaluated and verified through automated tests, static checks, dependency boundary analysis, and secret scans.

- **Python Foundation & ASGI Tests**: 11/11 tests PASSED (including 3 baseline foundation tests and 8 independent QA verification tests).
- **Node & Next.js Build**: `npm run lint` PASSED cleanly (0 warnings/errors); `npm run build` PASSED (Next.js 16.2.10 Turbopack produced static routes `/` and `/_not-found`).
- **Dependency Boundary**: Verified strictly isolated. Heavy AI, video rendering (`imageio-ffmpeg`), document parsers (`pypdf`, `python-docx`, `openpyxl`), and schedulers (`apscheduler`) remain excluded. `yt-dlp==2024.12.13` pin matches backend exactly.
- **Database Engine & Migration Scaffold**: Verified `NullPool` serverless configuration, explicit PostgreSQL URL normalization (`postgresql://` -> `postgresql+psycopg://`), strict rejection of non-PostgreSQL URLs, and offline Alembic DDL generation without database connection at import.
- **Secret Hygiene & Operations**: `.env.example` contains only empty variable names (`DATABASE_URL`, `JWT_SECRET`, `SETTINGS_ENCRYPTION_KEY`). `sanitizer-engine pre-commit --no-redact` and path scan passed with 0 leaks. `docs/OPERATIONS.md` provides accurate runbooks.
- **External Release Blocker**: The host environment lacks the authenticated `vercel` CLI, so `vercel build` could not be executed locally. As mandated by the sub-spec, no fictitious credentials were created.

---

## 2. Acceptance Criteria Evaluation Matrix

| ID | Criterion | Status | Evidence |
| :--- | :--- | :---: | :--- |
| **AC-S1-1** | `vercel-light/` can be selected as Root Directory and builds as Next.js app | **PASS** | `npm run build` completed in 3.0s using Turbopack; static routes generated. |
| **AC-S1-2** | `api/index.py` exports FastAPI `app`; `/api/health` returns non-sensitive payload | **PASS** | `health()` returns `{"status": "ok"}`; ASGI request directly returns HTTP 200 `{"status":"ok"}`. |
| **AC-S1-3** | `vercel.json` sets 60s for `api/index.py` and includes future extractor sources | **PASS** | Validated `functions."api/index.py".maxDuration = 60` and `includeFiles = ["api/light/extractors/**"]`. |
| **AC-S1-4** | `requirements.txt` excludes heavy dependencies and includes no secrets | **PASS** | Only 6 bounded packages (`fastapi`, `SQLAlchemy`, `psycopg[binary]`, `alembic`, `curl-cffi`, `yt-dlp`). |
| **AC-S1-5** | Postgres URL normalization accepts `postgresql://` and `postgresql+psycopg://`; uses `NullPool` | **PASS** | Verified URL normalization and `isinstance(engine.pool, NullPool)`; invalid dialects raise `ValueError`. |
| **AC-S1-6** | Migration tooling exists but no migration runs at app import/startup | **PASS** | `api/index.py` imports without engine or database call. Alembic offline SQL upgrade succeeds; missing env raises `RuntimeError`. |
| **AC-S1-7** | No existing file outside `vercel-light/` modified (except approved session evidence) | **PASS** | `git diff --name-only` confirmed only `vercel-light/` and session artifacts were touched. |
| **AC-S1-8** | Lint, build, Python test, and Vercel build evidence recorded | **PASS** | Full terminal transcripts and test outputs recorded below. Missing `vercel` CLI documented as external blocker. |

---

## 3. Verification Details & Test Evidence

### 3.1. Python Foundation & ASGI Verification
Both the unit tests in `vercel-light/api/tests/test_foundation.py` and QA tests in `vercel-light/tests/test_s1_foundation_qa.py` passed:

```text
============================= test session starts ==============================
platform linux -- Python 3.12.3, pytest-9.1.1, pluggy-1.6.0 -- /tmp/vercel-light-s1-venv/bin/python3
rootdir: @/vercel-light
collected 11 items

api/tests/test_foundation.py::test_health_returns_a_non_sensitive_readiness_payload PASSED [  9%]
api/tests/test_foundation.py::test_database_url_normalization_accepts_postgresql_and_psycopg_urls PASSED [ 18%]
api/tests/test_foundation.py::test_database_engine_uses_null_pool_without_connecting PASSED [ 27%]
tests/test_s1_foundation_qa.py::test_health_function_returns_ok PASSED   [ 36%]
tests/test_s1_foundation_qa.py::test_health_endpoint_asgi_dispatch PASSED [ 45%]
tests/test_s1_foundation_qa.py::test_app_routes_strictly_bounded_to_health PASSED [ 54%]
tests/test_s1_foundation_qa.py::test_database_url_normalization_success PASSED [ 63%]
tests/test_s1_foundation_qa.py::test_database_url_normalization_rejects_non_postgres PASSED [ 72%]
tests/test_s1_foundation_qa.py::test_database_engine_uses_nullpool_without_connecting PASSED [ 81%]
tests/test_s1_foundation_qa.py::test_env_example_has_no_secrets PASSED   [ 90%]
tests/test_s1_foundation_qa.py::test_requirements_bounded_and_pinned PASSED [100%]

============================== 11 passed in 0.72s ==============================
```

### 3.2. Next.js Lint & Build
- **Lint**:
  ```text
  $ npm run lint
  > vercel-light@0.1.0 lint
  > eslint
  (Clean: 0 errors, 0 warnings)
  ```
- **Build**:
  ```text
  $ npm run build
  > vercel-light@0.1.0 build
  > next build

  ▲ Next.js 16.2.10 (Turbopack)

    Creating an optimized production build ...
  ✓ Compiled successfully in 3.0s
    Finished TypeScript in 3.2s
    Collecting page data using 4 workers in 655ms
  ✓ Generating static pages using 4 workers (3/3) in 512ms
    Finalizing page optimization in 39ms

  Route (app)
  ┌ ○ /
  └ ○ /_not-found
  ```

### 3.3. Dependency Boundary Audit
- **Python (`requirements.txt`)**:
  - `fastapi==0.117.1`
  - `SQLAlchemy==2.0.46`
  - `psycopg[binary]==3.3.3`
  - `alembic==1.18.4`
  - `curl-cffi==0.14.0`
  - `yt-dlp==2024.12.13` (strict match with `backend/requirements.txt:26`)
  - Excluded: `imageio-ffmpeg`, `apscheduler`, `reportlab`, `python-docx`, `pypdf`, `openpyxl`, `passlib`, `bcrypt`, `uvicorn`.
- **Node (`package.json`)**:
  - `next: 16.2.10`, `react: 19.2.4`, `react-dom: 19.2.4`
  - Excluded: Tailwind, Lucide, Markdown renderers, and product UI widgets.

### 3.4. Database Engine & Alembic Scaffolding
- **URL Normalization**:
  - `postgresql://usr:pwd@host/db` -> `postgresql+psycopg://usr:pwd@host/db`
  - `postgresql+psycopg://usr:pwd@host/db` -> unchanged
  - Non-PostgreSQL URLs (`sqlite://`, `mysql://`, `http://`, empty) trigger explicit `ValueError: DATABASE_URL must use a PostgreSQL URL`.
- **Serverless Connection Management**:
  - `NullPool` is explicitly enforced for all engines in `api/light/db.py` and `migrations/env.py`.
- **Alembic Scaffold**:
  - `alembic upgrade head --sql` executed from `vercel-light/` generates clean DDL without connecting to a live database.
  - Running migrations without `DATABASE_URL` safely halts with `RuntimeError: DATABASE_URL is required to run migrations`.

### 3.5. Security & Secret Hygiene
- **Pre-commit Scan**: `sanitizer-engine pre-commit --no-redact` returned exit code 0.
- **Source Leak Scan**: `sanitizer-engine scan` across all `vercel-light/` sources confirmed `✅ No secrets or path leaks found.`
- **Configuration Check**: `vercel-light/.env.example` contains only variable keys without dummy or real values.

---

## 4. Release Blocker & Operator Runbook

1. **Vercel CLI & Project Linking**:
   - `vercel build` cannot be run in this container environment because the `vercel` CLI is not installed and no authentication tokens are pre-configured.
   - **Operator Action**: In CI/CD or deployment environment, link the project to Vercel and configure `Root Directory = vercel-light`.
2. **Preview Validation**:
   - Before accepting S2/S3 crawler PRs, run a Vercel Preview deployment to confirm `curl-cffi` binary wheels and `yt-dlp` bundle smoothly within the 250MB serverless zip limit.
