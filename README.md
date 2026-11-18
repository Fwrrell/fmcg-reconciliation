# FMCG Reconciliation

Internal web application for tracking promotion claims across divisions. It replaces
the spreadsheet workflow with one database, so every number has an owner and a history.

- **Backend:** Flask 3, SQLAlchemy, PostgreSQL
- **Frontend:** React 19 + TypeScript (Vite)

## Repository layout

```
backend/            Flask API
  app/
    core/           shared building blocks (errors, auth guard)
    models/         SQLAlchemy tables
    routes/         HTTP endpoints
    services/       business rules
  migrations/       Alembic migrations
  tests/            pytest tests
frontend/           React application
docs/               architecture, API contract, workflow, runbook
```

## Quick start

### Backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-dev.txt
copy .env.example .env          # then fill SECRET_KEY and DATABASE_URL
flask --app run.py db upgrade
python seed.py
python run.py                   # http://localhost:5000
```

### Frontend

```powershell
cd frontend
bun install
bun run dev                     # http://localhost:5173
```

The frontend reads `VITE_API_URL` from `frontend/.env.local`
(default: `http://localhost:5000/api`).

## Documentation

| Document | Content |
|---|---|
| [backend/README.md](backend/README.md) | setup, environment variables, troubleshooting |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | layers, request flow, auth design, decisions |
| [docs/API.md](docs/API.md) | endpoint contract and error catalog |
| [docs/WORKFLOW.md](docs/WORKFLOW.md) | day-to-day loop, migrations, git conventions |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | operations: secrets, sessions, restore |

## Status

Implemented:

- Login with username or email, Argon2id hashing, account lockout
- Access token (15 min) + refresh token in an httpOnly cookie, with rotation
  and reuse detection
- `refresh`, `logout`, `me`
- Division context in the token, audit log in `auth_event`

Not implemented yet:

- Role permissions (the token currently carries an empty `perms` list)
- Admin user management, division switching
- Promotion, claim, and credit note modules

## Conventions

Commits use Conventional Commits in English, for example:

```
feat(auth): add refresh and logout endpoints
fix(seed): use argon2 for admin password hashing
```

Code style and the daily loop are described in [docs/WORKFLOW.md](docs/WORKFLOW.md).
