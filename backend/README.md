# Backend

Flask API for the reconciliation app. Everything the frontend calls lives under `/api`.

## Requirements

- Python 3.11
- PostgreSQL 14 or newer, running locally or reachable over the network

## Setup

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-dev.txt
copy .env.example .env
```

Then open `.env` and fill in two values:

```ini
SECRET_KEY=<random string, at least 32 characters>
DATABASE_URL=postgresql://user:password@127.0.0.1:5432/fmcg_rekon_db
```

Generate a secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Create the database, then run the migrations and the seed:

```powershell
flask --app run.py db upgrade
python seed.py
```

`seed.py` creates the eight divisions and one admin account. It can be run more
than once: existing rows are left alone. To set or reset the admin password:

```powershell
$env:SEED_ADMIN_PASSWORD = "your-new-password"
python seed.py
```

## Environment variables

| Variable | Required | Purpose |
|---|:-:|---|
| `FLASK_APP` | no | `run.py` (only needed if you call `flask` without `--app`) |
| `APP_ENV` | no | `development` or `production`. Production turns on the `Secure` cookie flag |
| `DATABASE_URL` | yes | PostgreSQL connection string |
| `SECRET_KEY` | yes | Signs the access token. Fails at startup when missing |
| `CLIENT_URL` | yes | Frontend origin allowed by CORS, e.g. `http://localhost:5173` |
| `SEED_ADMIN_PASSWORD` | no | Password used by `seed.py` when it creates or resets the admin |

## Running

```powershell
python run.py
```

The API listens on `http://localhost:5000`. `run.py` starts the Werkzeug
development server with `debug=True`; use gunicorn in production instead (see
[docs/RUNBOOK.md](../docs/RUNBOOK.md)).

Check that it is alive:

```powershell
curl.exe http://localhost:5000/api/status
```

## Tests

```powershell
python -m pytest -q
```

Run the command from the `backend` folder so that `app` is importable.

## Project layout

```
app/
  __init__.py       create_app(): config, extensions, blueprints, error handler
  config.py         settings read from the environment
  core/
    errors.py       ApiError and AuthError, turned into JSON by the error handler
    security.py     require_auth: validates the Bearer token, sets g.current_user
  models/
    user.py         AppUser, Division, UserDivision, AuthSession, AuthEvent
  routes/
    status.py       GET /api/status
    auth_routes.py  /api/auth/*
  services/
    auth_service.py     credential check, lockout, audit, access token
    password_service.py Argon2id hashing and password rules
    session_service.py  refresh token creation, rotation, revocation
migrations/         Alembic migrations; never edit the database by hand
seed.py             initial divisions and admin account
tests/              pytest tests
```

Rules for where code goes:

- `routes/` only reads the request, calls a service, and builds the response.
- `services/` holds the business rules and owns the database transaction.
- `models/` only describes tables and relationships.

## Troubleshooting

**`ModuleNotFoundError: No module named 'argon2.exception'`**
The module is `argon2.exceptions` (plural). If you see this, the file has been
edited incorrectly.

**`AttributeError: module 'jwt' has no attribute 'encode'`**
Two packages install a module named `jwt`: `PyJWT` (the one this project uses)
and `python-jwt`. When both are installed, the second one overwrites the first.
Fix it by rebuilding the environment:

```powershell
python -m pip uninstall -y jwt PyJWT
python -m pip install PyJWT==2.15.1
```

> The `venv` on the original development machine was patched by hand for this
> reason. Recreating the virtualenv from `requirements.txt` is the reliable fix.

**`flask` is not recognized**
Activate the virtualenv first, or run `python -m flask --app run.py ...`.

**Login returns 200 but the browser loses the session immediately**
The refresh cookie needs `supports_credentials=True` in CORS (already set) and
the request must include credentials on the frontend side. Over plain HTTP the
cookie name is `rt`; under HTTPS it becomes `__Secure-rt`, which browsers refuse
to store on an insecure connection.

**`flask db upgrade` fails because a table already exists**
The database was modified outside Alembic. For a development database, drop and
rebuild the schema:

```powershell
psql -U postgres -d fmcg_rekon_db -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
flask --app run.py db upgrade
python seed.py
```

**The admin account cannot log in after the hashing algorithm changed**
Re-run the seed with `SEED_ADMIN_PASSWORD` set; it replaces the stored hash.

**Wrong dates or times in the database**
Every timestamp column is timezone-aware and written in UTC. Convert to
`Asia/Jakarta` only in the UI.
