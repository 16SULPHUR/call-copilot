# Call Copilot

Helps a human support person during a phone call. The AI never talks to the customer. It finds
information and fills in forms, and the person approves everything.

This is a learning project. It runs in a sandbox: a made-up home appliance company, so no real customer
data, phone line or API key is needed.

- [Plan and design](docs/PLAN.md)
- [What existing products do](docs/RESEARCH.md)

## Set up once

You need [uv](https://docs.astral.sh/uv/), Node.js and a running PostgreSQL.

Create the project's own database user and databases. It asks for your PostgreSQL admin password.

```powershell
psql -h localhost -p 5433 -U postgres -f backend/setup_database.sql
```

Install the backend and the frontend:

```powershell
uv sync --project backend
```

```powershell
npm --prefix frontend install
```

Create the tables and the demo customers:

```powershell
uv run --directory backend python -m call_copilot reset
```

Run that last command again whenever the demo dates look old. They are counted from the day you run it.


## Run

Two windows, because these are two separate apps.

```powershell
uv run --directory backend python -m call_copilot serve
```

```powershell
npm --prefix frontend run dev
```

Then open http://localhost:5173.

## Check

| Backend, in `backend/` | Frontend, in `frontend/` | What it checks |
|---|---|---|
| `uv run pytest` | `npm test` | It does what it should |
| `uv run mypy` | `npm run typecheck` | The pieces fit together |
| `uv run ruff check .` | `npm run lint` | Common mistakes |

After changing what the backend sends or accepts, update the shared description of it, then the
frontend's types:

```powershell
uv run --directory backend python -m call_copilot contract
```

```powershell
npm --prefix frontend run types
```
