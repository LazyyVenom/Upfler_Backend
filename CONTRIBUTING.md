# Contributing to UpFler Backend

Thanks for helping out. This repo is the API. For how it fits with the website and the mobile apps, and where to open issues, see the [project index](https://github.com/LazyyVenom/Upfler).

## Set up

Follow the [local setup in the README](README.md#local-setup): install uv, start Postgres, create `.env`, run the migrations and the seed, then start the API with `uv run uvicorn main:app --reload`.

## Branches

- Branch off `master` and keep one change per branch.
- Use a short prefix that says what the branch is: `feat/`, `fix/`, `chore/`, `docs/`, `refactor/`, for example `feat/habit-reminders` or `fix/streak-timezone`.

## Commits

- Short, plain, imperative subject lines, for example `Add habit reminders` or `Fix streak reset across time zones`.
- Keep each commit focused. Don't mix formatting-only changes with behavior changes.
- Never commit `.env` files, keys, tokens or real user data.

## Code style

- Ruff handles lint and formatting (line length 100, Python 3.13 target). Run `uv run ruff format .` before you commit.
- Keep the layering: routes in `app/routes/v1/` stay thin, business logic goes in `app/services/`, request and response models in `app/schemas/`, database models in `app/models/`.
- Any model change needs an Alembic migration in `alembic/versions/`. Keep a single migration head.
- Prefer clear names over comments. Don't leave commented-out code.
- Add or update tests in `tests/` for every behavior change.

## Before you open a pull request

Run the tests and lint, and make sure they all pass:

```sh
TEST_ADMIN_DATABASE_URL=postgresql://user:password@localhost:5432/postgres uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run alembic heads
```

## Pull requests

- Open the PR against `master`.
- Give it a short title and a description of what changed and why. Link the issue if there is one.
- Mention any new environment variable or migration in the description.
- Keep PRs small. Large changes are easier to review when split up.

## Reporting bugs and security issues

- Bugs and feature ideas: open an issue in this repo, or in the [index repo](https://github.com/LazyyVenom/Upfler/issues) if you're not sure which repo it belongs to.
- Security issues: don't open an issue. Follow [SECURITY.md](SECURITY.md).

By contributing, you agree that your contributions are licensed under the [AGPL-3.0](LICENSE).
