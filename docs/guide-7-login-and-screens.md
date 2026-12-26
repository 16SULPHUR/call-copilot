# Reading guide 7: login, the open demo and the new screens

This follows one sign-in, from the password you type to your own desk with your own calls. Then it shows how a
stranger can try everything without an account, and how the new screens work.

Try it once before reading: open the app, click **Try the demo** and follow the tour. Then leave the demo, sign
in, and look at the same pages as an admin.

## The whole trip

```
 1 You type email and password     frontend/src/people/SignIn.tsx
        │
 2 Not too many tries?             backend/src/call_copilot/people/throttle.py
        │
 3 Is it right?                    backend/src/call_copilot/people/passwords.py
        │
 4 You get a secret                backend/src/call_copilot/people/sessions.py    (open)
        │  the browser keeps it in a cookie
 5 Every click: who is this?       backend/src/call_copilot/api/signed_in.py
        │
 6 Your own desk                   backend/src/call_copilot/desk.py
        │
 7 Your own page                   frontend/src/shell/Workspace.tsx
```

## 1. Passwords

Read [passwords.py](../backend/src/call_copilot/people/passwords.py). We never store a password, only a "hash": a
result that can't be turned back. Three details are worth a look:

- **Slow on purpose.** Argon2 needs a tenth of a second and 46 MB for one try. You don't notice. Somebody who
  stole the database and wants to try a billion passwords does.
- **An unknown email takes just as long as a wrong password,** and gets the same message. Otherwise a stranger
  could find out who works here.
- **Length beats symbols.** Ten characters is the only real rule. "Three random words" is easier to remember and
  harder to guess than `Password1!`.

[throttle.py](../backend/src/call_copilot/people/throttle.py) stops guessing: five wrong tries for one account from
one internet address, then a break of 15 minutes. The account itself isn't locked. If it were, anybody could lock
you out by typing your email with a wrong password.

## 2. The cookie

After signing in, the browser gets a long random secret in a cookie, and sends it along with every request. See
`_start` in [session.py](../backend/src/call_copilot/api/session.py) for its settings:

| Setting | What it prevents |
|---|---|
| `httponly` | A script on the page reading the secret |
| `samesite="lax"` | Another website clicking around in our app with your cookie |
| `secure`, once we are online | The secret travelling without encryption |

**The address matters.** The browser only keeps this cookie if the page and the backend are the same website. On
your laptop both are `localhost`. With the backend at `127.0.0.1`, which is the same computer but another name, the
browser throws the cookie away without a word: signing in succeeds, and the next request says you are signed out.
See [.env.development](../frontend/.env.development).

The database only has a fingerprint of the secret. So a stolen copy of the database can't be used to sign in.

**Why not a JWT?** That is a signed ticket that needs no lookup, and many tutorials use it. But it stays valid until
it runs out. Here an admin can switch somebody off, and their next click already fails. One small lookup per click
is a good price for that.

## 3. Who may do what

Read [signed_in.py](../backend/src/call_copilot/api/signed_in.py). The check isn't an `if` at the top of every
function. It is in the types of the arguments:

| A function that asks for | Is open to |
|---|---|
| `TheirDesk` or `SignedIn` | Anybody who is signed in |
| `Admin` | Admins only |
| none of these | Everybody. That is only signing in, and the name of the company |

Without a `Desk` there is nothing to work with, so it is hard to forget the check. And a test asks every address in
the app as a stranger, and expects a no: `test_a_stranger_gets_in_nowhere`.

A support person sees their own past calls, and an admin sees everyone's. That rule exists once, as `visible_to` in
[history.py](../backend/src/call_copilot/calls/history.py). The home page and the search use it, too.

**The live connection needs its own check.** It can stay open for days, so somebody who was switched off would keep
listening. That's why `_keep_checking` looks again every 30 seconds.

## 4. One desk per person

This was the biggest change. Until now the app had one phone, one call and one AI that listened. With a login,
several people work at the same time.

We could have taught every class to tell people apart. Instead, [desk.py](../backend/src/call_copilot/desk.py)
builds the whole set once per person. `CallService` stayed as simple as it was, and a mistake in it can't mix up
two people. The set is cleared away when you have been gone for five minutes. Nothing is lost then, because
everything that matters is in the database.

Only the AI is shared, because there is only one free account. See
[shared.py](../backend/src/call_copilot/forms/shared.py): everybody's questions wait in one queue.

## 5. The demo without an account

Read [visitors.py](../backend/src/call_copilot/sandbox/visitors.py). Each visitor gets a whole company of their own,
with customers, open requests and a week of past calls. That is what the word **workspace** means in the code: the
team has one, and each visitor has one. A workspace is thrown away after a day, with everything in it.

What keeps strangers from using up your free AI questions:

| Limit | Normally | Setting |
|---|---|---|
| New demos per hour, from one internet address | 10 | `COPILOT_DEMO_PER_HOUR` |
| Demos at the same time | 200 | `COPILOT_DEMO_VISITORS` |
| Questions to the AI per visitor | 60 | `COPILOT_DEMO_AI_PER_VISITOR` |
| Questions per day, all visitors together | 200 | `COPILOT_DEMO_AI_PER_DAY` |

There is also a trick that costs nothing: visitors mostly ring the same sample callers. The same question on the
same day has the same answer, so it is asked once and remembered. When the limit is reached, the demo still works.
Only the forms stay empty, and the page says why.

Visitors only get recorded calls. Talking yourself uses much more of the free account, so that is for the team.

## 6. The screens

Start with [App.tsx](../frontend/src/App.tsx). It decides who is looking. Then read
[Workspace.tsx](../frontend/src/shell/Workspace.tsx), the frame around every page. The phone rings on every page,
because the call lives in the frame and not in a page.

| What you see | Where | What is interesting |
|---|---|---|
| The page that explains the idea | [landing/](../frontend/src/landing/) | A small call plays by itself, and `Flow.tsx` shows the way of a call through the whole system. `useSteps.ts` is their clock: it stands still while nobody can see it. No backend and no AI needed |
| The guided tour | [Tour.tsx](../frontend/src/shell/Tour.tsx) | It doesn't count steps. It looks at the call and says what fits, so it can't get out of step |
| Words marked in yellow | [evidence.ts](../frontend/src/call/evidence.ts) | The same quotes as in guide 3, now shown where they were said |
| Home | [overview.py](../backend/src/call_copilot/overview.py) | Counting and sorting, no AI |
| The bars of the week | [WeekChart.tsx](../frontend/src/home/WeekChart.tsx) | A real table underneath, so a screen reader can read it out |
| Shortcuts | [shortcuts.ts](../frontend/src/shell/shortcuts.ts) | A key looks for its button and clicks it. So it can never do more than the button |
| Quick search | [Palette.tsx](../frontend/src/shell/Palette.tsx) | One field for pages, customers and calls |
| Going from page to page | [router.ts](../frontend/src/router.ts) | 40 lines. Libraries do this too, but we have a handful of pages |
| "This page broke" | [Mishap.tsx](../frontend/src/shell/Mishap.tsx) | A mistake in one page can't take a running call with it |

**One rule about colour:** yellow belongs to the AI. Whatever is yellow was written by the AI, or is what it is
based on. Everything else is black and white. Green and red are only for answering and hanging up, and for
warnings. In the chart we use black instead of green, because many colour-blind people can't tell green from red.

Every colour is defined once, in [base.css](../frontend/src/styles/base.css), with a light and a dark version.

**Promises can be ticked off now.** Guide 6 said that nobody does that, so the app had to guess. On the home page
you can. The guess is still there for whoever forgets.

## Tests worth reading

- [test_people.py](../backend/tests/test_people.py): guessing passwords, old cookies, and what happens the moment
  somebody is switched off.
- [test_demo.py](../backend/tests/test_demo.py): visitors never meet, and the limits hold.
- [People.test.tsx](../frontend/tests/People.test.tsx): the same from the screen's side.
- [Shell.test.tsx](../frontend/tests/Shell.test.tsx): `test("the tour always fits what is happening")` is the whole
  tour in a few lines.

## Things to try

1. Click a field in a form, or point at it. The words it came from stand out in the conversation.
2. Open the demo in a private window next to your own account. Ring in both, and nothing gets mixed up.
3. Add a colleague on the Team page, sign in as them in a private window, then switch them off. Their screen goes
   to the sign-in page within 30 seconds.
4. Press **Ctrl+K**, type three letters of a customer's name and press Enter.
5. Take a whole call without the mouse: **A**, **Shift+X**, **Ctrl+Enter**.
6. Set `COPILOT_DEMO_AI_PER_DAY=0`, restart, and look at the demo without the AI.

## What it doesn't do yet

- **No "forgot password" email.** An admin gives you a new temporary password. Sending email needs another service.
- **No second step when signing in,** such as a code on your phone. Bigger companies ask for that.
- **A call can't be handed over** to a colleague, and an admin can't listen in.
- **The limits on tries are in memory.** A restart forgets them. With several backends side by side, they would
  move to Redis.
- **Past calls are kept forever,** except those in the demo. A real company needs a rule for when to delete them.
