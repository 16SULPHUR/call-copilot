# Call Copilot

Helps a human support person during a phone call. The AI never talks to the customer. It finds
information and fills in forms, and the person approves everything.

This is a learning project. It runs in a sandbox with two made-up companies, a home appliance shop and an internet
provider, so no real customer data or phone line is needed. Form filling and talking yourself need a key, and it is
free. A Shopify test store and a help desk in HubSpot or Zoho Desk are optional.

**What works now:**

1. **Caller lookup.** When the phone rings, the screen shows who is calling, why they are probably calling,
   and their orders, requests and earlier contact.
2. **Live transcript.** After you answer, you hear a Hinglish conversation and read along, line by line.
3. **Form filling.** The right form opens and fills in while the customer talks. Every value shows the words
   it came from. You correct it where needed, and nothing is saved until you approve.
4. **Voices.** Listen to a recorded call, or answer the phone yourself: you talk into your microphone, and
   Gemini plays the customer.
5. **A real store.** Customers and orders come from a Shopify test store, if you connect one.
6. **Call wrap-up.** When a call ends, the AI writes a short summary with what you promised. You correct and save
   it, and an open promise is shown when the customer calls again.
7. **Login and an open demo.** Your team signs in, and each person takes their own calls. Visitors can try
   everything without an account, in a small company of their own, with a guided tour.
8. **The pages around it.** A home page with what is still to do, past calls, customers, a quick search (Ctrl+K),
   shortcuts and dark mode.
9. **A real help desk.** Approved forms become tickets in HubSpot or Zoho Desk, if you connect one.
10. **Settings.** Forms, rules and outcomes belong to the company, not to the code. An admin adds a field, describes it
    for the AI in one sentence, and the next call uses it.
11. **Rules and actions.** The right policy appears when the customer asks about it, with the answer worked out. One
    click and one confirmation cancels an order, or switches an internet line back on.
12. **Connections.** Each company connects its own store and help desk on a page in the app, and sees what
    arrives there. The keys are saved
    encrypted.

To understand the code, read these in order:

- [Reading guide 1: caller lookup](docs/guide-1-caller-lookup.md)
- [Reading guide 2: live transcript](docs/guide-2-live-transcript.md)
- [Reading guide 3: form filling](docs/guide-3-form-filling.md)
- [Reading guide 4: voices](docs/guide-4-voices.md)
- [Reading guide 5: a real store](docs/guide-5-shopify.md)
- [Reading guide 6: call wrap-up](docs/guide-6-call-wrap-up.md)
- [Reading guide 7: login, the open demo and the new screens](docs/guide-7-login-and-screens.md)
- [Reading guide 8: a real help desk](docs/guide-8-help-desk.md)
- [Reading guide 9: a company is data](docs/guide-9-a-company-is-data.md)
- [Reading guide 10: rules and actions](docs/guide-10-rules-and-actions.md)
- [Reading guide 11: every company connects its own systems](docs/guide-11-connections.md)
- [Reading guide 12: online, on one small server](docs/guide-12-hosting.md)

More background:

- [Plan and design](docs/PLAN.md)
- [What existing products do](docs/RESEARCH.md)
- [How real support works, and how we could fit in](docs/RESEARCH-existing-systems.md)
- [Phone systems, and how we could listen in](docs/RESEARCH-phone-systems.md)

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
the day you run it. It also deletes the calls you made, and the forms and summaries you saved. Accounts stay. With a
Shopify store it takes up to 2 minutes.

Make an account for yourself. The command asks for your name, email and a password, and makes you an admin. It also
helps when you have forgotten your password:

```powershell
uv run --directory backend python -m call_copilot add-admin
```

You add everybody else on the Team page. To work for the internet provider, add `--company internet` at the end and use
another email address. Each account belongs to one company.

### Add a Gemini key, for form filling and talking yourself

Without a key everything else works: you can hear the recorded calls, and fill in the forms and summaries by hand.

1. Create a free key at https://aistudio.google.com/apikey.
2. Open your settings file. This command makes it first if it isn't there:

   ```powershell
   if (-not (Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }; notepad backend/.env
   ```

3. Find the line `# COPILOT_GEMINI_API_KEY=`, remove the `# ` in front, and paste your key after the `=`.
4. Save the file and restart the backend.

Treat the key like a password. Git ignores `backend/.env`, so the key stays on your computer. **Never put real
customer data into this app with a free key:** Google may use what it receives to improve its products.

### Connect a store or a help desk, if you want one

Without them, everything is kept in our own database, and all of the app works too. Admins connect them on the
**Connections** page, each company its own. Support people and visitors of the demo don't see that page.

First make the key that encrypts what you enter there. You do this once, and it is not shown to you:

```powershell
uv run --directory backend python -m call_copilot secret-key
```

It adds a line to `backend/.env`. Keep a copy of that file, because without this line the saved connections can't be
opened any more. Restart the backend, sign in as an admin, and open **Connections**. Each service lists its steps and
the permissions it needs there. In short:

**Shopify,** for customers and orders. Only for the appliance shop.

1. In Shopify's [developer dashboard](https://dev.shopify.com/dashboard), create a **development store** and an
   **app**. Give the app these permissions: read and write customers, orders and products. Under "Protected
   customer data", select name, email, phone and address. Then install the app in the store.
2. On the Connections page, enter the store's address, and the client ID and client secret from the app's Settings page.
3. Run the `reset` command above, if you want the demo customers, products and orders in the store. It also deletes
   the calls you made.

**Only ever use a test store.** `reset` deletes the demo customers it made and their orders. It refuses a store that
isn't a development store. With a store connected, the button **Cancel order** really cancels the order there and gives
the money back. In a test store, both are pretend.

**HubSpot,** for requests and earlier contact.

1. Create a free HubSpot account. In it, open **Development**, then **Keys** and **Service keys**, and create a key.
   Give it these eight permissions, and no more. Calls need none of their own:

   ```text
   crm.objects.contacts.read     crm.objects.contacts.write
   crm.objects.tickets.read      crm.objects.tickets.write
   crm.schemas.contacts.read     crm.schemas.contacts.write
   crm.schemas.tickets.read      crm.schemas.tickets.write
   ```

2. Paste the key on the Connections page. The extra fields that we need are added for you.

**Zoho Desk,** for requests. It is free for up to 3 people. Summaries of calls stay in our own database.

1. Sign up for [Zoho Desk](https://www.zoho.com/desk/), and open it once so that Zoho sets it up.
2. Open `api-console.zoho.in`, or `api-console.zoho.com` outside India. Choose **Self Client** and **Create**. Copy the
   client ID and the client secret.
3. On the tab **Generate Code**, paste the permissions from our Connections page, choose 10 minutes, and write any
   description. Click **Create** and choose your Zoho Desk.
4. Enter the code on the Connections page before the 10 minutes are over. It works only once. If something goes wrong,
   make a new one.

Zoho may send your customers an email when a ticket is made or closed. That depends on the notification settings in your
Zoho account. So only try it with made-up customers whose addresses end in `example.com`, such as the demo customers.

A connection can't be changed while somebody of the company is on the phone.

**Without the page.** The first team, which is the appliance shop, can also have its keys in `backend/.env`. What is
connected on the page wins.

- For Shopify, fill in `COPILOT_SHOPIFY_STORE`, `COPILOT_SHOPIFY_CLIENT_ID` and `COPILOT_SHOPIFY_CLIENT_SECRET`. Then
  run `reset`.
- For HubSpot, fill in `COPILOT_HUBSPOT_KEY`. Then add the extra fields. This is safe to run again:

  ```powershell
  uv run --directory backend python -m call_copilot connect-hubspot
  ```

Restart the backend after changing the file. To go back to our own tables, put a `#` in front of the lines and
disconnect on the page. If it was a store, run `reset` as well.

## Run

PostgreSQL must be running (the first command above). Then use two windows, because these are two
separate apps.

```powershell
uv run --directory backend python -m call_copilot serve
```

```powershell
cd frontend; npm run dev
```

Then open http://localhost:5173. Sign in, or click **Try the demo** to see what a visitor sees. The demo can be
switched off or limited in `backend/.env`. The example file lists the settings.

**To answer the phone yourself,** choose "You, with your microphone" and pick who calls. After you click
**Answer**, the browser asks for your microphone. Greet the customer first, and use a headset if you can,
because otherwise the customer may hear themselves. Your voice goes to Google, which may use it to improve its
products when your key is free, so don't mention anything private. This app doesn't store it.

**If you change a sample call,** its new lines are silent until you record them. This only makes what is
missing. Google allows about 10 calls a day for free:

```powershell
uv run --directory backend python -m call_copilot record
```

## Check

| Backend, in `backend/` | Frontend, in `frontend/` | What it checks |
|---|---|---|
| `uv run pytest` | `npm test` | It does what it should |
| `uv run mypy` | `npm run typecheck` | The pieces fit together |
| `uv run ruff check .` | `npm run lint` | Common mistakes |

Those checks never contact Gemini, Shopify, HubSpot or Zoho. To measure how often the AI is right, run this in `backend/`. It needs a
key, takes about 8 minutes, and asks 40 questions. With `--company internet` it only takes the calls to that company:

```powershell
uv run python -m evals --quick
```

The same for the summaries:

```powershell
uv run python -m evals --summaries
```

After changing what the backend sends or accepts, update the shared description of it, then the
frontend's types:

```powershell
uv run --directory backend python -m call_copilot contract
```

```powershell
cd frontend; npm run types; cd ..
```
