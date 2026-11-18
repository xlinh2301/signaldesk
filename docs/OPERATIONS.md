# Vercel Light Crawler operations

## Deploy the foundation

Create or link a Vercel project and set its **Root Directory** to
`vercel-light`. The Next.js shell and `/api/*` Function then share one origin;
the browser must use relative `/api` paths. No CORS configuration or public API
URL environment variable belongs in this foundation.

Configure these Vercel environment-variable names for Preview and Production:

- `DATABASE_URL`
- `JWT_SECRET`
- `SETTINGS_ENCRYPTION_KEY`

Values are created in Vercel or the managed Postgres provider. Do not commit
them, add them to `.env.example`, or print them in logs.

`DATABASE_URL` must be a PostgreSQL connection URL (`postgresql://` or
`postgresql+psycopg://`). Vercel Preview and Production reject missing or
non-PostgreSQL values with HTTP `502`; they never fall back to SQLite or
in-memory storage. This prevents registration and settings from appearing to
work while writing to ephemeral, schema-less function storage.

## Database lifecycle

Before serving Preview or Production traffic, an operator runs the explicit
Alembic migration against the intended managed PostgreSQL database:

```bash
cd vercel-light
DATABASE_URL='postgresql://…' alembic upgrade head
```

Run the migration once per target database after setting the real Vercel
environment value; the placeholder above is documentation only. The release
operator must verify that `users` and `user_settings` exist before enabling
registration. No secret values are supplied or modified by this repository.

The FastAPI application does not create an engine, connect to Postgres, run
Alembic, or create tables during import/startup. Its request handlers use the
serverless `NullPool` database factory. SQLite is retained only for local/test
execution outside Vercel, where tests explicitly create their schema and
override the database dependency.

## Local checks

```bash
cd vercel-light
python -m pytest -q api/tests/test_foundation.py
npm install
npm run lint
npm run build
vercel build
```

`vercel build` requires an installed, authenticated Vercel CLI and linked
project access. A missing login/project is an external release blocker; do not
invent credentials. Preview deployment must bundle-validate `curl-cffi` and
`yt-dlp` before crawler code is accepted.

## Rollback boundary

This is additive and does not touch the Fly, desktop, `backend/`, or
`frontend/` deployments. Roll back by promoting the preceding Vercel deployment.
Do not run database changes automatically as a build or rollback side effect.
