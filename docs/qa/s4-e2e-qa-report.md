# QA Verification & Gate #2 Audit Report: Vercel Light Crawler (S1-S4)

- **Target Ticket**: `VERCEL-LIGHT-CRAWLER-QA`
- **Sub-Spec**: `.ai/sub-specs/SDD-SUB-20260917-VERCEL-LIGHT-CRAWLER-QA-verification.md`
- **Agent**: `agent-vercel-qa`
- **Role**: Testing / Independent QA Verifier
- **Date**: 2026-09-17
- **Scope**: Full End-to-End verification across all 4 slices (S1 Foundation, S2 Auth & Settings, S3 Crawler Adapter & Parity, S4 Web UI & Batch Worker)
- **Overall Verdict**: **PASS / APPROVED FOR GATE #2**

---

## 1. Executive Summary

This independent Quality Assurance audit conducted rigorous end-to-end verification across the complete **Vercel Light Crawler** application (`vercel-light/`). The evaluation spanned automated test execution, static code analysis, multi-tenant security verification, cryptographic audit, spreadsheet boundary enforcement, and data parity against established baseline contracts.

All 7 Acceptance Criteria for **Gate #2** were fulfilled with zero regressions:
- **Backend Test Suite**: **46/46 tests PASSED** (100% pass rate) across unit, integration, parity, security, and end-to-end suites in 25.15s.
- **Frontend Quality**: `npm run lint` reported **0 warnings and 0 errors**; `npm run build` compiled cleanly under Next.js 16.2.10 Turbopack.
- **Multi-Tenant Security & Isolation**: Verified strict account isolation. User A cannot view, tamper with, or decrypt User B's settings or proxy configurations.
- **Cryptographic Hygiene**: Credentials (`crawl_api_key`, `proxy_url`) are encrypted with AES-GCM at rest, masked in API reads (`/api/settings`), and never printed in logs or error responses.
- **4-Platform Parity**: TikTok, Facebook, Instagram, and Threads crawler adapters comply with the normalized 10-field schema and baseline engagement rate formulas.
- **Spreadsheet Limits**: Strict 4MB payload limits, 20-URL batch capping, and binary XLSX export formatting verified.
- **Secret & Path Leak Audit**: `sanitizer-engine pre-commit --no-redact` and deep source scans confirmed zero credential or local path leaks.

---

## 2. Gate #2 Acceptance Criteria Evaluation Matrix

| ID | Criterion | Status | Evidence |
| :--- | :--- | :---: | :--- |
| **AC-QA-1** | All backend Pytest tests pass 100% without failures or unhandled exceptions | **PASS** | 46/46 tests passed in 25.15s (`api/tests/` and `tests/`). |
| **AC-QA-2** | Next.js production build (`npm run build`) and lint (`npm run lint`) succeed with 0 errors | **PASS** | ESLint clean; Turbopack production build compiled routes `/` and `/_not-found` in 4.5s. |
| **AC-QA-3** | Two-account isolation confirms User A cannot read or modify User B's settings | **PASS** | `test_multi_tenant_isolation_boundary` and `test_strict_multi_tenant_isolation` verified distinct ciphertexts and masked outputs. |
| **AC-QA-4** | Four-platform social contract fixtures produce the expected 10-field normalized response schema | **PASS** | Contract tests verified TikTok ER, Facebook permalink rewrite, Instagram, and Threads quote-count aggregation. |
| **AC-QA-5** | Bounded browser concurrency (max 2) and batch limits (max 20 URLs, <= 4MB XLSX) are validated | **PASS** | Batch worker semaphore bounded to 2; XLSX auto-column detection caps at 20; 4MB+ payload returns 413. |
| **AC-QA-6** | `sanitizer-engine pre-commit --no-redact` passes with 0 leaks | **PASS** | Clean run with 0 secrets and 0 absolute machine path leaks detected. |
| **AC-QA-7** | Comprehensive QA report committed to `vercel-light/docs/qa/s4-e2e-qa-report.md` | **PASS** | Documented and tracked in Git repository. |

---

## 3. Detailed Verification Evidence

### 3.1. Automated Backend Test Suite (Pytest)

Command:
```bash
PYTHONPATH=. /tmp/vercel-light-s1-venv/bin/python3 -m pytest -v api/tests/ tests/
```

Test Results Breakdown (46 Tests):
- **Authentication & Cryptography (`api/tests/test_auth_settings.py` - 15 tests)**:
  - `test_password_hash_and_verification`: PBKDF2-HMAC-SHA256 password hashing.
  - `test_password_salting_uniqueness`: Verifies unique random salt per user.
  - `test_jwt_create_and_decode`: JWT creation, payload claims, signature validation.
  - `test_jwt_expiration_rejected`: Expired tokens return 401.
  - `test_jwt_tampered_signature_rejected`: Signature tampering returns 401.
  - `test_jwt_malformed_token`: Malformed base64 segments rejected.
  - `test_crypto_round_trip`: AES-GCM 256-bit encryption/decryption round-trip.
  - `test_crypto_handles_empty_values`: Empty string handling without errors.
  - `test_mask_secret_rules`: Masking rules (`****` + last 4 characters).
  - `test_format_secret_field`: Masked representation formatting.
  - `test_register_flow`: User registration, email format validation, duplicate prevention.
  - `test_login_and_logout_flow`: Session cookie issuance, invalid credential checks, logout cookie clearing.
  - `test_me_unauthenticated`: Unauthenticated identity checks return 401.
  - `test_settings_masked_read_and_encrypted_update`: Validates settings PUT and GET masking.
  - `test_strict_multi_tenant_isolation`: Validates isolation between two tenants.

- **Crawler Adapters & Data Parity (`api/tests/test_crawler_parity.py` - 16 tests)**:
  - `test_crawler_routes_require_authentication`: All crawler routes enforce 401 without cookie.
  - `test_unsupported_url_domain_returns_400`: Non-social domains return 400.
  - `test_tiktok_parity_and_er_calculation`: TikTok ER formula `(likes + comments + shares) / views * 100`.
  - `test_facebook_parity_and_permalink_rewrite`: Facebook video/reel URL normalization and metrics.
  - `test_instagram_parity`: Instagram shortcode parsing and metrics extraction.
  - `test_threads_parity_with_quote_count_aggregation`: Threads post extraction with quote counts added to shares.
  - `test_per_user_proxy_and_fallback_to_direct_on_failure`: Injects user proxy, falls back to direct on tunnel error.
  - `test_fallback_provider_invoked_when_native_fails`: Apify/crawl fallback key invocation.
  - `test_multi_tenant_isolation_proxy_does_not_leak`: Tenant A proxy not accessible by Tenant B.
  - `test_safe_error_normalization_without_raw_html_or_secrets`: Sanitized error messages.
  - `test_timeout_enforcement_returns_safe_ok_false`: 55-second Vercel serverless safety cutoff.
  - `test_extract_urls_from_xlsx_auto_detection_and_deduplication`: Header/column detection and deduplication.
  - `test_extract_urls_capped_at_20`: Batch limit enforcement at 20 items.
  - `test_extract_urls_oversized_file_rejected_413`: Rejects spreadsheets > 4MB with 413.
  - `test_extract_urls_corrupted_file_returns_400`: Rejects non-zip/corrupt binary files with 400.
  - `test_export_rows_to_xlsx_integrity`: Verifies binary spreadsheet structure and cell values.

- **Foundation & Database Scaffolding (`api/tests/test_foundation.py` & `tests/test_s1_foundation_qa.py` - 11 tests)**:
  - `test_health_returns_a_non_sensitive_readiness_payload`: `/api/health` returns `{"status": "ok"}`.
  - `test_health_endpoint_asgi_dispatch`: Direct ASGI request handling returns HTTP 200.
  - `test_app_routes_contain_health_and_approved_endpoints`: Verifies exact approved API route surface.
  - `test_database_url_normalization_accepts_postgresql_and_psycopg_urls`: Normalizes `postgresql://` to `postgresql+psycopg://`.
  - `test_database_url_normalization_rejects_non_postgres`: Rejects MySQL, SQLite, MongoDB URLs with `ValueError`.
  - `test_database_engine_uses_null_pool_without_connecting`: Ensures `NullPool` is configured.
  - `test_env_example_has_no_secrets`: Confirms `.env.example` has no values.
  - `test_requirements_bounded_and_pinned`: Pin consistency and exclusion of heavy packages.

- **End-to-End QA Integration (`tests/test_e2e_crawler_qa.py` - 4 tests)**:
  - `test_full_e2e_crawler_workflow`: Full journey from registration -> authenticated me -> encrypted settings PUT -> masked settings GET -> DB ciphertext assertion -> mocked single URL crawl -> binary XLSX export.
  - `test_multi_tenant_isolation_boundary`: Cross-tenant read/write isolation with distinct ciphertexts.
  - `test_spreadsheet_batch_and_safety_limits`: 25 URL cap to 20, 4MB rejection, corrupt file 400.
  - `test_unauthenticated_barrier`: Confirms 401 across all protected routes.

---

### 3.2. Frontend Validation

#### Linting
```text
$ npm run lint
> vercel-light@0.1.0 lint
> eslint
(Exit 0: Clean scan, 0 errors, 0 warnings)
```

#### Production Build (Turbopack)
```text
$ npm run build
> vercel-light@0.1.0 build
> next build

▲ Next.js 16.2.10 (Turbopack)

  Creating an optimized production build ...
✓ Compiled successfully in 4.5s
  Finished TypeScript in 5.0s    ✓ Finished TypeScript in 5.0s 
  Collecting page data using 4 workers in 605ms    ✓ Collecting page data using 4 workers in 605ms 
✓ Generating static pages using 4 workers (3/3) in 889ms
  Finalizing page optimization in 45ms    ✓ Finalizing page optimization in 45ms 

Route (app)
┌ ○ /
└ ○ /_not-found

○  (Static)  prerendered as static content
```

### 3.3. Database Migration DDL Scaffolding

Command:
```bash
DATABASE_URL='postgresql://usr:pwd@host/db' alembic upgrade head --sql
```

Output:
```sql
BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

CREATE TABLE users (
    id VARCHAR(36) NOT NULL, 
    email VARCHAR(255) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    salt VARCHAR(64) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE user_settings (
    id VARCHAR(36) NOT NULL, 
    user_id VARCHAR(36) NOT NULL, 
    crawl_api_url VARCHAR(512), 
    crawl_api_key_encrypted TEXT, 
    proxy_url_encrypted TEXT, 
    version INTEGER DEFAULT '1' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX ix_user_settings_user_id ON user_settings (user_id);

INSERT INTO alembic_version (version_num) VALUES ('0001') RETURNING alembic_version.version_num;

COMMIT;
```

---

### 3.4. Security, Secret Hygiene & Sanitizer Scan

- `sanitizer-engine pre-commit --no-redact` passed with exit code 0.
- Deep scan over `api`, `app`, `components`, `lib`, `tests`, `docs`, `migrations`, and config files:
  ```text
  ✅ No secrets or path leaks found.
  ```
- No hardcoded secrets, test credentials, or absolute system paths (`/media/linhnx/...`) are present in source files.

---

## 4. Production Release Checklist & Operational Guidance

1. **Environment Variables**:
   Set in Vercel project settings (Preview and Production):
   - `DATABASE_URL`: Connection string to serverless Postgres (Neon / Supabase).
   - `JWT_SECRET`: High-entropy 32+ byte string for signing session JWTs.
   - `SETTINGS_ENCRYPTION_KEY`: High-entropy 32+ byte string for AES-GCM settings encryption.

2. **Vercel Project Configuration**:
   - **Root Directory**: `vercel-light`
   - **Framework**: Next.js
   - **Build Command**: `npm run build`

3. **Database Migration Execution**:
   Run explicitly prior to serving production traffic:
   ```bash
   cd vercel-light
   DATABASE_URL='postgresql://...' alembic upgrade head
   ```

4. **External Deployment Prerequisite**:
   - The local container environment does not have the `vercel` CLI installed/authenticated. `vercel build` must be validated in CI/CD or via Vercel Preview Deployments.
