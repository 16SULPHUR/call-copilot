# Reading guide 1: caller lookup

This follows one call, from the phone ringing to the call ending, through the files in the order things
happen. Every file starts with a comment on what it does, so read that first and skip what you don't need.

Try it in the browser once before reading. The code is easier to follow when you have seen what it does.

## The whole trip

```
 1 You click "Sunita Rao"        frontend/src/sandbox/SimulatedPhone.tsx
        │  a web request
 2 Is this our own website?      backend/src/call_copilot/api/security.py
        │
 3 Work out who is calling       backend/src/call_copilot/calls/service.py
        │
 4 Send the call to the screen   backend/src/call_copilot/calls/updates.py
        │  the live connection
 5 Draw it                       frontend/src/call/CallScreen.tsx
```

Notice that the click and the screen are not directly connected. The click only tells the backend "a call
came in". The screen changes because the backend announces it. With a real phone line, step 1 would be
replaced and everything after it would stay the same.

## 1. The phone rings

| Read | Look for |
|---|---|
| [SimulatedPhone.tsx](../frontend/src/sandbox/SimulatedPhone.tsx) | Each button calls `ring` with that person's number |
| [backend.ts](../frontend/src/api/backend.ts) | `send`, the one function every request goes through. It turns failures into readable messages |
| [api/sandbox.py](../backend/src/call_copilot/api/sandbox.py) | The address that receives it. It exists only in the sandbox |

## 2. Is this our own website?

[api/security.py](../backend/src/call_copilot/api/security.py) explains a problem that is easy to miss: any
website open in your browser can send requests to a program on your computer.

## 3. Who is calling?

This is the main part. Start with `ring` in [calls/service.py](../backend/src/call_copilot/calls/service.py),
then open the others when `ring` uses them.

| Read | The idea to take away |
|---|---|
| [calls/phone.py](../backend/src/call_copilot/calls/phone.py) | Put data into one standard form **before** comparing it |
| [directory.py](../backend/src/call_copilot/directory.py) | A `Protocol` is a list of questions we may ask the company. `service.py` knows only this list, not where the answers come from |
| [sandbox/directory.py](../backend/src/call_copilot/sandbox/directory.py) | The made-up company's answers. For a real company, you would write another file like this one. [Guide 5](guide-5-shopify.md) does that for Shopify |
| [calls/reasons.py](../backend/src/call_copilot/calls/reasons.py) | "4 days late" is arithmetic, so it needs no AI. Rules that every company needs are small functions. The rest are in its profile, see [guide 9](guide-9-a-company-is-data.md) |
| [calls/tables.py](../backend/src/call_copilot/calls/tables.py) | Why the "one call at a time" rule is in the database and not in Python |

Two details in `service.py` are worth a second look:

- **`ring` picks a customer only when exactly one matches.** With two, a person decides. The same thinking
  will matter for form filling: when unsure, leave it empty.
- **`_open_call` locks the row** while changing it. Without that, two quick clicks could both answer the call.

## 4. Telling the screen

| Read | The idea to take away |
|---|---|
| `announce` in [calls/service.py](../backend/src/call_copilot/calls/service.py) | Two changes close together must not arrive in the wrong order |
| [calls/updates.py](../backend/src/call_copilot/calls/updates.py) | Each open screen has its own waiting line |
| `live` in [api/calls.py](../backend/src/call_copilot/api/calls.py) | A connection that stays open, so the backend can speak first |

**The most important choice here:** every message holds the complete call, never just what changed. It sends
a little more data, but a refreshed or reconnected page is right again after a single message. No code is
needed to work out what was missed.

## 5. Drawing it

| Read | The idea to take away |
|---|---|
| [live.ts](../frontend/src/api/live.ts) | How the page notices a broken connection and tries again, waiting longer each time |
| [App.tsx](../frontend/src/App.tsx) | The whole page |
| [CallScreen.tsx](../frontend/src/call/CallScreen.tsx) | Which parts to show for a known, shared, unknown or hidden number |
| The other files in [call/](../frontend/src/call) | One part of the screen each |

The frontend decides nothing about the call. When you click **Answer**, it asks the backend, and the screen
changes only when the backend announces the new state. So the screen can't claim something that didn't happen.

## Underneath

| Read | Why it exists |
|---|---|
| [config.py](../backend/src/call_copilot/config.py) | Everything that differs between your laptop and a server |
| [database.py](../backend/src/call_copilot/database.py) | The connection, and what "migrations" are |
| [sandbox/tables.py](../backend/src/call_copilot/sandbox/tables.py) | The company's tables. The copilot's own table is separate |
| [app.py](../backend/src/call_copilot/app.py) | Puts all the pieces together. Easiest to read last |

## Tests worth reading

Tests are a good second explanation, because each one states something that must be true.

- [test_calls.py](../backend/tests/test_calls.py): four calls arriving at the same moment, where only one may
  get through.
- [test_reasons.py](../backend/tests/test_reasons.py): each rule on both sides of its limit, such as due today
  and one day late.
- [App.test.tsx](../frontend/tests/App.test.tsx): the page loses its connection and recovers.

## Things to try

1. Ring as **Mehta family**. No details appear until you pick a person. Then open "Not Anil Mehta?".
2. Ring as **New number** and enter `ha 1002`, in lower case and with a space.
3. During a call, refresh the page. The call and its timer are still there.
4. During a call, stop the backend with Ctrl+C, then start it again. Don't touch the page.
5. Open the page in two windows and answer in one of them.

## What it doesn't do yet

These are deliberate, not forgotten:

- **No login.** That came later, see [guide 7](guide-7-login-and-screens.md). So did the frame around this page:
  App.tsx now decides who is looking, and [Workspace.tsx](../frontend/src/shell/Workspace.tsx) holds the call.
- **One call at a time, for one support person.** Every open window shows the same call.
- **Caller ID isn't proof.** It can be faked, which is why the screen asks the person to confirm.
- **Only one copy of the backend can run**, because the waiting lines in `updates.py` are in its memory.
