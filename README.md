# Call Copilot

Helps a human support person during a phone call. The AI never talks to the customer. It finds
information and fills in forms, and the person approves everything.

This is a learning project. It runs in a sandbox: a made-up home appliance company, so no real customer
data or phone line is needed. Only form filling needs a key, and it is free.

**What works now:**

1. **Caller lookup.** When the phone rings, the screen shows who is calling, why they are probably calling,
   and their orders, requests and earlier contact.
2. **Live transcript.** After you answer, a written Hinglish conversation is played line by line.
3. **Form filling.** The right form opens and fills in while the customer talks. Every value shows the words
   it came from. You correct it where needed, and nothing is saved until you approve.

To understand the code, read these in order:

- [Reading guide 1: caller lookup](docs/guide-1-caller-lookup.md)
- [Reading guide 2: live transcript](docs/guide-2-live-transcript.md)
- [Reading guide 3: form filling](docs/guide-3-form-filling.md)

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
the day you run it. It also deletes the calls you made and the forms you approved.

### Add a Gemini key, for form filling

Without a key everything else works, and you can fill in the forms by hand.

1. Create a free key at https://aistudio.google.com/apikey.
2. Open your settings file. This command makes it first if it isn't there:

   ```powershell
   if (-not (Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }; notepad backend/.env
   ```

3. Find the line `# COPILOT_GEMINI_API_KEY=`, remove the `# ` in front, and paste your key after the `=`.
4. Save the file and restart the backend.

Treat the key like a password. Git ignores `backend/.env`, so the key stays on your computer. **Never put real
customer data into this app with a free key:** Google may use what it receives to improve its products.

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

Those checks never contact Gemini. To measure how often the AI is right, run this in `backend/`. It needs a
key, takes about 4 minutes, and asks 30 questions:

```powershell
uv run python -m evals --quick
```

After changing what the backend sends or accepts, update the shared description of it, then the
frontend's types:

```powershell
uv run --directory backend python -m call_copilot contract
```

```powershell
cd frontend; npm run types; cd ..
```
