# Call Copilot plan

_Version 12, 2026-12-26. Built so far: caller lookup ([guide 1](guide-1-caller-lookup.md)), the live transcript
([guide 2](guide-2-live-transcript.md)), form filling ([guide 3](guide-3-form-filling.md)), voices
([guide 4](guide-4-voices.md)), a real store ([guide 5](guide-5-shopify.md)), call wrap-up
([guide 6](guide-6-call-wrap-up.md)), login with the new screens ([guide 7](guide-7-login-and-screens.md)), a help desk
([guide 8](guide-8-help-desk.md)), settings and a second company ([guide 9](guide-9-a-company-is-data.md)), rules
and actions ([guide 10](guide-10-rules-and-actions.md)), and a Connections page with a second help desk, Zoho Desk
([guide 11](guide-11-connections.md)).
A real, free HubSpot account is connected since 25 December 2026. Next we choose between a side panel inside the help
desk, hosting on AWS and a real phone line._

## Goal

Help a human support person during a phone call. The AI never talks to the customer. It finds
information and fills in forms, and the person approves everything.

This is a learning project, built the way a production system would be. It runs in a sandbox: made-up
companies whose customers, orders and policies are the data the backend really works on.

## What we agreed

| Topic | Decision |
|---|---|
| Demo companies | One sells home appliances through its own website and stores. The other is an internet provider |
| Code layout | One repository, with a backend and a frontend that can be hosted separately |
| Backend | Python |
| Frontend | TypeScript and React |
| Sample calls | Hinglish |
| Comments in the code | They explain why and how |
| Pace | One functionality at a time |
| Hosting | AWS, later. Not part of the work below |
| Left out | Telegram, marketplace integrations, "what to say" suggestions |

## Rules

1. **The AI drafts, the person decides.** Nothing is saved without a click.
2. **Show the evidence.** Every filled field shows the words it came from.
3. **Empty beats wrong.** If the AI is unsure, the field stays empty.
4. **The person's edit wins.** Once someone changes a field, the AI leaves it alone.
5. **No AI where a database lookup works.**
6. **The AI never changes anything in the company's systems.** Only a person's click does, after a warning.

## An example

> **Customer:** Mixer grinder mangwaya tha, das din ho gaye, abhi tak nahi aaya.
> **Support person:** Sorry ma'am, main check karti hoon. Aapko delivery chahiye ya refund?
> **Customer:** Refund nahi, bas jaldi bhej dijiye.

| Complaint form | Filled in | Because the customer said |
|---|---|---|
| Product | The mixer grinder from the late order | "Mixer grinder mangwaya tha", and only one order matches |
| Topic | Late delivery | "abhi tak nahi aaya" |
| Customer wants | Fast delivery, not a refund | "Refund nahi, bas jaldi bhej dijiye" |
| Call back on | _Empty_ | Nobody mentioned a day |

Forms and notes are written in English so any colleague can read them. The evidence stays in the
customer's own words.

## Functionalities, in order

| # | Functionality | What the support person sees | What you learn from reading it |
|---|---|---|---|
| 1 | Caller lookup | Who is calling, their orders and open requests, while the phone rings | Data design, live updates, privacy |
| 2 | Live transcript | The conversation as text, played from written Hinglish calls | Streaming, ordering, repeatable tests |
| 3 | Form filling | The right form opens and fills in as people talk | Structured AI output, evidence, measuring accuracy |
| 4 | Call wrap-up | Summary, outcome and follow-up, ready to approve | Summarising, approval steps |
| 5 | Login and new screens | A sign-in page, an open demo, and pages around the call | Security: passwords, sessions, who may do what |
| 6 | Rules and actions | The right policy appears without searching, and one click cancels an order | Where an AI may decide and where it must not |
| 7 | Real voices (built before 4) | Sample calls you can hear, and calls you answer yourself | Streaming sound, speech to text, interruptions |
| 8 | Checklist and feedback | Required steps tick themselves; staff rate the help | Improving quality over time |

A real phone line is possible after that, but it costs money and needs business documents.

**Why login is on the list:** the app must not go online without it. Anyone could otherwise open it, read the
calls and use up the AI limit.

## Code layout

```
call-copilot/
  backend/                 Python. Hosted on its own.
    src/call_copilot/
      calls/               the life of a call, and who is calling
      forms/               the forms, and how the AI fills them in
      wrapup/              the summary after a call
      company/             how a company works: its forms, rules and words, as data
      policies/            the right rule at the right moment
      actions/             what one click may do in the company's system
      people/              accounts, passwords and who is signed in
      desk.py              everything one person needs to take calls
      overview.py          the numbers on the home page
      directory.py         the boundary to the company's data
      shopify/             the same company's data, from a Shopify store
      hubspot/             requests and earlier contact, in a HubSpot help desk
      zoho/                requests, in a Zoho Desk help desk
      connections/         which systems each company uses, and their keys, encrypted
      sandbox/             the made-up companies, their help desk, the sample calls and the open demo
      api/                 the web addresses the frontend uses
    migrations/            versioned database changes
    tests/
    evals/                 measures how often the AI is right
  frontend/                TypeScript and React. Hosted on its own.
    src/
      api/                 the only place that talks to the backend
      landing/             the page that explains the idea, with the moving flow
      platforms/           tickets and orders, drawn like Shopify, HubSpot and Zoho Desk
      people/              signing in, your account and the team
      shell/               the frame around every page: menu, search, shortcuts, tour
      home/ past/ customers/   the pages beside the call
      call/                the call screen
      form/                the form that fills itself in
      settings/            where an admin changes how the company works
      connections/         where an admin connects a store or a help desk
      wrapup/              the summary after a call
      sandbox/             the simulated phone
    tests/
  contract/                the shape of the data the two sides exchange
  docs/                    this plan, the research, and reading guides
```

What makes separate hosting work:

- **Neither side imports the other's code.** They only talk over the web.
- **Addresses are settings.** The frontend is told where the backend is. The backend is told which
  website may call it, and refuses the rest.
- **One source for data shapes.** The backend describes its data, and the frontend's types are generated
  from that. If the two stop matching, a check fails before anyone sees a broken screen.
- **Secrets stay in the backend.** The AI key never reaches the browser.

### Hosting on AWS, later

We don't build any of this now. The choices above already fit it:

| Part | Likely home on AWS |
|---|---|
| Frontend, which builds to plain files | S3 with CloudFront |
| Backend, packed as a container | ECS Fargate behind a load balancer, which supports live connections |
| PostgreSQL | RDS |
| Keys and passwords | Secrets Manager |

Login adds four things to remember then:

- **Both parts need addresses of the same site,** such as `app.example.com` and `api.example.com`. Browsers don't
  send the sign-in cookie to a backend on a different site.
- **The load balancer has to pass on the visitor's address,** and the backend has to trust only the load balancer
  for it. Otherwise all visitors look like one, and share one limit.
- **CloudFront has to answer every path with `index.html`,** because pages such as `/calls` only exist in the
  browser.
- **One copy of the backend.** Desks and limits on tries live in its memory.

## Tools

| Part | Choice | Why |
|---|---|---|
| Backend | Python 3.12, FastAPI | Handles live connections well and describes its own data shapes |
| Frontend | React and TypeScript, built with Vite | It builds to plain files that can be hosted anywhere |
| Database | PostgreSQL, using the one already on your laptop | Same database on your laptop and online, so nothing changes when we host |
| Live updates | WebSocket | Transcript lines and form changes must appear without refreshing |
| AI, from functionality 3 | Gemini, free tier | Your earlier decision. We pick the model by testing it on our sample calls |
| Tests | pytest for the backend, Vitest for the frontend | The usual choice for each |

**Why not Next.js:** its main strengths are pages that search engines can read and a server of its own.
This is a private screen, and Python is already our server. Next.js would add a second server to
understand and host.

Everything stays on F:, and Docker is not used. The project has its own database user, which can't change
the other databases on the same PostgreSQL.

You also have Redis. We don't need it yet. It becomes useful if we ever run more than one copy of the
backend, because live updates would then have to travel between the copies.

## How it fits together

```
 frontend (React)                      backend (Python)
 ┌────────────────┐   clicks    ┌──────────────┐     ┌────────────────────┐
 │ support        │ ──────────▶ │ call service │ ──▶ │ customer directory │ ──▶ company data
 │ person's       │             │              │     └────────────────────┘     (Shopify or sandbox)
 │ screen         │ ◀────────── │              │ ──▶ AI (from functionality 3)
 └────────────────┘ live updates└──────────────┘
```

The **customer directory** is the most important boundary. The rest of the backend asks it questions and
never touches the company's tables directly. That is why a Shopify store could take the place of our own tables.

When a form is approved, it becomes a real request in the company's data. Call again as the same
customer and it is there. That is what makes the demo work on real backend data and not a script.

**Company data:** customers, orders, items with warranty dates, requests (return, repair, complaint,
callback), earlier contacts and policies.
**Our data:** calls, transcript lines, form drafts and summaries until they are saved.

## Functionality 1: caller lookup

A panel of sample callers stands in for the phone. Clicking one makes the phone "ring".

| Sample caller | What it tests |
|---|---|
| Late order, already contacted us twice | The most urgent reason comes first |
| Refund overdue | Open requests with a due date |
| Water purifier just delivered | A likely question, not a problem |
| Repair visit tomorrow, warranty ending soon | Several facts at once |
| Two family members on one number | Choosing the right person |
| New number | Finding the customer by order number |
| Hidden number | No caller ID at all |

**Done when:**

- A known caller's name, orders, open requests and earlier contact appear while it is still ringing.
- The likely reason for the call is at the top, such as "Delivery is 4 days late". Plain rules, no AI.
- Numbers match however they are written: `+91 90000 00001`, `09000000001` or `9000000001`.
- If two customers share a number, no details show until the support person picks one.
- The screen reminds the person to confirm who is calling, because caller ID can be faked.
- Email is partly hidden, and the street address never leaves the backend.
- Refreshing the page or losing the connection doesn't lose the call.

**Built in four parts,** each with its own tests and its own commit, so you can read one change at a time:

1. Both apps start and talk to each other
2. The company's data and demo customers
3. Lookup and likely reasons
4. The live call screen

## Functionality 2: live transcript

Each sample caller has a written Hinglish conversation. After you answer, it is played line by line at normal
talking speed, your side included. (Since functionality 7 you hear it, too.)

**Done when:**

- Each line appears when it has been said, with the speaker and the time.
- Lines stay in order and none is lost or repeated, even if the backend restarts during the call.
- The newest line stays in view, unless the person scrolls up to read.
- The customer's details stay visible next to the conversation.
- Hanging up stops the conversation, and the transcript stays on the screen until the next call.

## Functionality 3: form filling

1. The customer says something new.
2. The backend sends the AI the conversation, what the customer bought, their open requests and the form so
   far. Names, numbers and addresses from the customer's record stay here.
3. The AI answers with changes only: the field, the value, and the words that support it.
4. **Our code checks each change** before showing it. Does the order belong to this customer? Is the value
   one of the allowed choices? Were those words really said? If any check fails, the change is dropped.
5. The person edits, approves or discards. An approved form becomes a request in the company's data.

| Form | Fields, besides notes |
|---|---|
| Return | Product, reason, refund or replacement, when to call back |
| Technician visit | Product, repair or installation, problem, day and time |
| Complaint | Topic, product if any, what the customer wants, when to call back |
| Call back | Reason, day and time |

**What changed while building it:**

- Order and item became one field, "product". As two fields they could contradict each other.
- "In warranty" is not a field. It is looked up and shown as a remark, because rule 5 says no AI where a
  lookup works.
- The visit form also covers installation, because that is what one of the sample callers needs.
- "Outcome" moved to functionality 4, where the whole call is summed up.
- After hanging up, the form can still be finished, and the next call waits until it is approved or discarded.
- The AI opens the first form of a call. For another one, the person picks it and the AI fills it in.

**Measuring:** 30 Hinglish calls, each with the correct form, go through the same code as a real call. Then we
count fields that are right, wrong and empty. Wrong is counted separately from empty, because it does more
harm. The results, and why we use `gemini-3.5-flash-lite`, are in
[guide 3](guide-3-form-filling.md#how-good-is-it).

## Functionality 4: call wrap-up

When an answered call ends, a summary opens. The AI writes it once, and the person corrects and saves it.

| Field | What goes in |
|---|---|
| Summary | Why they called and what came of it, in one to three sentences |
| Outcome | Solved, we have to follow up, the customer gets back to us, or not solved |
| What we promised | Only what the support person really promised |
| By when | The day it was promised for |

- **It opens without the AI,** so it also works by hand. No summary for a call in which the customer said
  nothing.
- **A saved summary goes to the company's data,** under "Earlier contact". When the customer calls again, an
  open promise is shown as a likely reason. A plain rule, no AI.
- **Same rules as the form:** the evidence is shown, the person's edit wins, and what is on the screen when
  you click is what gets saved. The same call can't be saved twice.
- **The next call waits** until the summary is saved or skipped, as it already does for the form.
- **One queue for the AI.** Form and summary take turns, because they share one free limit.
- **Measured like the forms:** the right outcome, the right promise and day, facts that must be in the
  summary, and claims that must not be. The results are in [guide 6](guide-6-call-wrap-up.md#how-good-is-it).

**What changed while building it:**

- A promise only counts if the AI can point to the support person's own words.
- A day only counts if somebody named it. Code checks this now, for the forms as well.
- The newest promise stays open until somebody ticks it off, a later call ends as solved, or 30 days have passed.

## Functionality 5: login and new screens

| Who | May do |
|---|---|
| Support person | Take calls, see their own past calls, look up customers |
| Admin | The same, see everyone's calls, and add, change or switch off people |
| Visitor of the demo | Everything a support person can, in a small company of their own, with recorded calls |

- **Email and password for the team.** An admin adds people and passes on a temporary password, which has to be
  replaced at the first sign-in. The very first admin is made with a command.
- **The demo needs no account.** Limits keep visitors from using up the free AI questions. Without questions left,
  the demo still works, and forms are filled in by hand.
- **The first page explains the idea** with a small call that plays by itself. A guided tour goes along with a
  visitor's first call.
- **The look:** black and white, big type, and one colour. Yellow means "the AI wrote this", everywhere.
- **Around the call:** a home page with what is still to do, past calls, customers, quick search and shortcuts.

**What changed while building it:**

- Several people can now take calls at the same time, each at their own desk.
- Promises can be ticked off on the home page.
- The words that the AI used are marked in the conversation, so checking a form takes a glance.

[Guide 7](guide-7-login-and-screens.md) explains the code.

## Real voices

Moved forward, because calls made of text didn't feel real. [Guide 4](guide-4-voices.md) explains the code.

1. **Voiced demo calls.** Gemini spoke every sentence of the sample calls once, and the recordings are saved.
   The phone rings, both people talk, and each line appears when it was said. The same every time.
2. **You answer the phone.** You talk into your microphone as the support person. Gemini plays the customer
   from a short role: who they are, what happened, their mood. Nothing is scripted. The copilot only gets the
   transcript, never the role, or filling in the form would be cheating.

The AI still never speaks for the support person. It plays a customer, and only in the sandbox. Sound passes
through our backend, which keeps the Gemini key, and is not stored.

**Tried on 24 December 2026, with the free key:**

| Question | Result |
|---|---|
| Does the key have speech models? | Yes, but only in version `v1beta` of Google's service. `v1` hides them |
| How much may we record? | Each speaking model allows 3 requests a minute and 10 a day. So a whole call is one request |
| Can Gemini play a customer? | Yes. `gemini-4-live` stayed in its role and answered after about 1 second |
| Which letters does the live transcript use? | Hindi letters, and we keep them. The hint `en-IN` made it translate instead |

**Left for later:** two real people in two browser tabs.

## A real store: Shopify

Customers, products and orders come from a Shopify development store, which is free and never sells anything for
real. [Guide 5](guide-5-shopify.md) explains the code. Without a store, our own tables are used, so the project
still runs without an account.

**What the real store answered on 25 December 2026:**

| Question | Result |
|---|---|
| May our app read phone numbers and names? | Yes. Someone is found by phone number in about half a second |
| May our app create orders with dates in the past? | Yes, at most five a minute |
| May two customers have the same phone number? | No. A shared number stays on their addresses, where we find it too |
| Can it hold service requests and earlier contact? | No. They stay in our own database, as a help desk |

[Medusa](https://medusajs.com) was the second choice. It isn't needed.

**Left for later:** reading orders created more than 60 days ago, which needs an extra permission from Shopify.

## One platform for many companies

Real companies already have systems, and each works differently.
[The research](RESEARCH-existing-systems.md) led to four steps:

| Step | What it means | State on 25 December 2026 |
|---|---|---|
| 1. A real help desk | Approved forms become HubSpot tickets | Done, and tried with a real, free HubSpot account |
| 2. Settings instead of code | An admin changes forms, outcomes, rules and the notes for the AI | Done |
| 3. A second company | An internet provider, only by describing it | Done |
| 4. Rules and actions | The right policy with the answer worked out, and one click to cancel an order | Done, and tried in the Shopify test store |

**What changed while building it:**

- The AI only points at a rule. The company writes the text, and our code works out whether it holds.
- No search with AI over documents. A company's rules fit into the question itself, so that would only add a step.
- Shopify cancels an order without a word when it can't give the money back. So we look whether it did.

## Connections: every company brings its own systems

Until now, the keys for Shopify and HubSpot were lines in `backend/.env`. Only we could change them, and they worked
for one company only. Now each company's admin connects its own store and help desk on a page in the app.

| Question | Decision | Why |
|---|---|---|
| Who may connect? | Admins. Not support people, and not visitors of the demo | The keys open the company's own systems |
| Where are the keys? | In our database, encrypted. The key that opens them, `COPILOT_SECRET_KEY`, is only in `backend/.env` | Whoever steals the database alone can't use them |
| Can the page show a key again? | No. It shows which account is connected, since when and by whom | What is never sent can't leak |
| When is a key checked? | Before it is saved, by asking the service itself | A typing mistake is noticed now and not during a call |
| What if somebody is on the phone? | The change has to wait. After it, all screens of that company connect again by themselves | A form must not end up in a different system from the one it started with |
| What if the secret key is lost? | The backend doesn't start, and says how to go on | Showing made-up customers instead would be worse |
| How do you see that it works? | The newest records of each system, for admins. Visitors of the demo see their own made-up ones as an example, and whether our test account works | Strangers must not read or fill real accounts |
| What about the lines in `backend/.env`? | They still work, for the first team. The page wins, and after disconnecting there they are used again | Nothing you set up is lost |
| Which address may a key go to? | Only the service's own. The person can't type a web address | Otherwise the page could be used to reach other machines from our server |

**How a company connects.** The admin makes a key in the service's own settings and pastes it. That works from a laptop.
A button such as "Connect with Zoho" needs an app registered with each service and a public web address, so it comes
with hosting.

### The second help desk: Zoho Desk

| Candidate | Free? | Can our app use it for free? |
|---|---|---|
| **Zoho Desk, chosen** | Free for 3 people, without an end | Yes, 5,000 requests. Popular in India |
| Freshdesk | 6 months for 2 people | No, its free plan has no access for apps |
| Jira Service Management | Free for 3 people | Yes, but it is made for a company's own staff more than for its customers |

Zoho's free edition has no fields of your own and no list of calls. HubSpot has both, and we store our own details there.
So for Zoho, our database remembers which ticket belongs to which form, and keeps the summaries of calls. Tickets
themselves live in Zoho. When a colleague closes one there, the support person sees that during the next call.

[Guide 11](guide-11-connections.md) explains the code.

## How the code will explain itself

- **Every file starts with** what it does and where it fits.
- **Comments say why** a choice was made and how the tricky parts work. They skip what the code already says.
- **Each functionality gets a reading guide** in `docs/`. It follows one call through the files in order, so
  you know where to start.

## What "production level" means here

**From the start:** automated tests, type checks, versioned database changes, settings outside the code,
logs without personal data, and clear errors on screen.

**Since functionality 5:** login, roles and limits on use. The app still only accepts connections from your
laptop, until we host it.

**Since rules and actions:** everything done with a click in the company's system is written down, with the time.

**Not planned:** signing up a new company on the website, and more than one backend server at a time.

## Known risks

| Risk | What we do |
|---|---|
| Real speech is misheard sometimes, and we haven't measured what that does to the forms | Check the form before approving. Later, an exam with spoken calls |
| Gemini's free tier has limits and may use what we send to improve Google's products | Fine for made-up customers. Never use real customer data on it |
| AWS charges for running servers and databases, even when idle | Work out the monthly cost and set a budget alert before creating anything |
