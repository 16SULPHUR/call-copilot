# Call Copilot

Helps a human support person during a phone call. The AI never talks to the customer. It finds
information and fills in forms, and the person approves everything.

This is a learning project. It runs in a sandbox: a made-up home appliance company, so no real customer
data, phone line or API key is needed.

**What works now:**

1. **Caller lookup.** When the phone rings, the screen shows who is calling, why they are probably calling,
   and their orders, requests and earlier contact.
2. **Live transcript.** After you answer, a written Hinglish conversation is played line by line.

To understand the code, read these in order:

- [Reading guide 1: caller lookup](docs/guide-1-caller-lookup.md)
- [Reading guide 2: live transcript](docs/guide-2-live-transcript.md)

More background:

- [Plan and design](docs/PLAN.md)
- [What existing products do](docs/RESEARCH.md)

## Set up once

You need [uv](https://docs.astral.sh/uv/), Node.js and PostgreSQL. Run every command from this folder.

Start PostgreSQL:

```powershell
F:\DevServices\scripts\devservices.ps1 start postgres
```

Create the project's own database user and databases. It asks for your PostgreSQL admin password.

```powershell
F:\DevServices\postgres\pgsql\bin\psql.exe -h localhost -p 5433 -U postgres -f backend/setup_database.sql
```

Install the backend and the frontend:

```powershell
uv sync --project backend
```

```powershell
cd frontend; npm install; cd ..
```

Create the tables and the demo customers:

```powershell
uv run --directory backend python -m call_copilot reset
```

Run that last command again after an update, or whenever the demo dates look old. The dates are counted from
the day you run it. It also deletes the calls you made.

## Run

PostgreSQL must be running (the first command above). Then use two windows, because these are two
separate apps.

```powershell
uv run --directory backend python -m call_copilot serve
```

```powershell
cd frontend; npm run dev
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
cd frontend; npm run types; cd ..
```
