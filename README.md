# UpFler Backend

> **This repo has moved.** UpFler now lives in one repo: [LazyyVenom/Upfler](https://github.com/LazyyVenom/Upfler), in the [`backend`](https://github.com/LazyyVenom/Upfler/tree/main/backend) folder. Please open issues and pull requests there.

The API behind [UpFler](https://upfler.com), a social habit tracker. It serves the website, the iPhone and Android apps and the Apple Watch companion, and runs in production at `https://api.upfler.com`.

For the big picture (what UpFler is, how the repos fit together, and a quickstart for the whole stack) see the project index: [LazyyVenom/Upfler](https://github.com/LazyyVenom/Upfler).

## Tech stack

- Python 3.13, managed with [uv](https://docs.astral.sh/uv/)
- FastAPI and Uvicorn
- SQLAlchemy 2 with PostgreSQL (psycopg2)
- Alembic for migrations
- Pydantic v2 and pydantic-settings for request models and configuration
- PyJWT and bcrypt for auth, Authlib and google-auth for Google sign-in, Sign in with Apple
- PostHog and OpenTelemetry for analytics, error tracking, logs and metrics (optional)
- pytest and Ruff for tests and lint

## Prerequisites

- [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs Python 3.13 for you if needed, see `.python-version`)
- PostgreSQL 15 or newer. The easiest way is the `docker-compose.yml` in the [index repo](https://github.com/LazyyVenom/Upfler), which starts Postgres on `localhost:5432` with database `upfler`, user `user` and password `password`.

## Local setup

1. Clone the repo and install dependencies:

   ```sh
   git clone https://github.com/LazyyVenom/Upfler_Backend.git
   cd Upfler_Backend
   uv sync
   ```

2. Start Postgres. From a clone of the index repo:

   ```sh
   docker compose up -d
   ```

3. Create your env file:

   ```sh
   cp .env.example .env
   ```

   Then edit `.env`:

   - `ENVIRONMENT=development` is already set. Allowed values are `development`, `test` and `production`.
   - Set `SECRET_KEY` and `SESSION_SECRET_KEY` to two different random values, for example with `openssl rand -hex 32`. In production the app refuses to start while a secret still holds the `<generate: ...>` placeholder, or if both keys are the same.
   - Keep `DATABASE_URL=postgresql://user:password@localhost:5432/upfler` if you use the compose file.
   - Keep `DEBUG=true` for local work. With `DEBUG` off, the session cookie is HTTPS only.
   - `EMAIL_SIGNUP_ENABLED=true` lets you register accounts with a username and password. It defaults to off when unset, so in production only Google and Apple sign-in can create accounts.
   - `AUTO_HIDE_REPORT_THRESHOLD` is how many reports from established accounts (at least 3 days old, with a habit log or a post) hide a post or comment until a moderator reviews it.
   - `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` and `GOOGLE_REDIRECT_URL` must be present, but can stay as in `.env.example` unless you want to test Google sign-in with your own OAuth client. `WEB_GOOGLE_REDIRECT` and `MOBILE_GOOGLE_REDIRECT` are where the API sends the browser or app after Google sign-in; the example values point at the local website dev server and the mobile app's URL scheme.
   - `CORS_ORIGINS` is a comma separated list. The default `http://localhost:5173` matches the website dev server. `*` is refused in production.
   - `TRUSTED_HOSTS` is a comma separated list of host names the API answers to. `*` is fine locally; production requires explicit hosts.
   - Leave `POSTHOG_API_KEY` empty to turn analytics, error tracking, logs and metrics off.
   - Leave the `APPLE_TEAM_ID`, `APPLE_KEY_ID` and `APPLE_PRIVATE_KEY` values empty. If you set one, you must set all three.

4. Run the migrations:

   ```sh
   uv run alembic upgrade head
   ```

5. Seed the reference data (levels, categories, avatars, pet species, quotes, habit and tracker units):

   ```sh
   uv run python -m app.db.seed
   ```

6. Optionally seed demo data. The first command creates a `demo` user with habits, tasks, focus sessions, learnings, pets and posts, plus a few other users. The second adds more social users, posts and follows.

   ```sh
   uv run python -m seed_data.seed_demo
   uv run python -m seed_data.seed_social
   ```

   Set `DEMO_PASSWORD` and `SOCIAL_SEED_PASSWORD` in your shell to pick the passwords. If you don't, a random password is created and printed to the terminal. Both seeds refuse to run when `ENVIRONMENT=production`.

7. Start the API:

   ```sh
   uv run uvicorn main:app --reload
   ```

   The API listens on `http://127.0.0.1:8000`. Interactive docs are at `http://127.0.0.1:8000/docs` (turned off when `ENVIRONMENT=production`) and a health check is at `/health`.

### Pointing a client at your local API

- Website: set `VITE_API_BASE_URL=http://127.0.0.1:8000` in the website's `.env`. See [Upfler_ReactWeb](https://github.com/LazyyVenom/Upfler_ReactWeb).
- Mobile app: run it with `--dart-define=API_BASE_URL=http://localhost:8000` on the iOS simulator, or `http://10.0.2.2:8000` on the Android emulator. See [Upfler_Mobile](https://github.com/LazyyVenom/Upfler_Mobile).

## Tests and lint

The tests need a running Postgres. Each run creates a temporary database and drops it at the end, so the tests connect as a user that can create databases. Point `TEST_ADMIN_DATABASE_URL` at that server's `postgres` database:

```sh
TEST_ADMIN_DATABASE_URL=postgresql://user:password@localhost:5432/postgres uv run pytest -q
```

Lint and format:

```sh
uv run ruff check .
uv run ruff format --check .
```

Check that migrations have a single head:

```sh
uv run alembic heads
```

To add a migration after changing a model:

```sh
uv run alembic revision --autogenerate -m "Describe the change"
```

## Project structure

```text
main.py              FastAPI app, middleware and router registration
alembic/             migration environment and versions
app/
  configs/           settings (pydantic-settings) and logging
  core/              auth dependencies, security, rate limiting, request guards, observability
  db/                engine, session and the reference data seed
  models/            SQLAlchemy models
  schemas/           Pydantic request and response models
  routes/v1/         API routes (auth, habits, tasks, focus, learnings, social, pets, rewards, ...)
  services/          business logic used by the routes
  utils/             small helpers (dates, mentions, usernames)
seed_data/           reference data and the demo and social seeds
tests/               pytest suite
```

## Contributing and security

- Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.
- Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). Please don't open public issues for them.

## License

UpFler Backend is licensed under the [GNU Affero General Public License v3.0](LICENSE) (`AGPL-3.0-only`).
