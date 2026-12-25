# Reading guide 8: a real help desk

Companies already have a help desk. It is the program in which every request becomes a "ticket" that colleagues work
on. Nobody replaces it because of a new helper on the phone. So the copilot has to put its work there, and read
from there.

This follows one approved form until it is a ticket in HubSpot, and back again on the next call.

> **Tried with a real, free account on 25 December 2026.** It was built from HubSpot's documentation and a small
> pretend HubSpot first. The last part of this guide tells what the real one did differently.

## The whole trip

```
 1 You approve a form             backend/src/call_copilot/forms/service.py
        │
 2 "File this for this person"    backend/src/call_copilot/directory.py          (HelpDesk)
        │
 3 Find or add the contact        backend/src/call_copilot/hubspot/helpdesk.py   (_find_contact)
        │
 4 Make the ticket, only once     the same file                                  (file_request)
        │  a colleague works on it, in HubSpot
 5 The customer calls again       the same file                                  (history)
        │
 6 "Return, in progress"          frontend/src/call/History.tsx
```

## 1. The boundary moved

Read `HelpDesk` in [directory.py](../backend/src/call_copilot/directory.py). It is a list of eight things a help desk
has to be able to do, and nothing about how. Three classes can do them:

| Class | Keeps requests in | Used |
|---|---|---|
| [sandbox/helpdesk.py](../backend/src/call_copilot/sandbox/helpdesk.py) | Our own tables | In the demo, and when nothing is connected |
| [hubspot/helpdesk.py](../backend/src/call_copilot/hubspot/helpdesk.py) | A HubSpot account | When an admin has connected it |
| [zoho/helpdesk.py](../backend/src/call_copilot/zoho/helpdesk.py) | A Zoho Desk account | When an admin has connected it |

The store (Shopify or our tables) and the help desk are two separate choices, because real companies mix them too.
An admin connects them on the Connections page, or for the first team with a line in `backend/.env`.
[Guide 11](guide-11-connections.md) tells how that works, how Zoho Desk differs, and how to add another one.

## 2. Our words and theirs

| Here | In HubSpot |
|---|---|
| Customer | Contact |
| Request, an approved form | Ticket |
| Earlier contact, a saved summary | Call |

HubSpot doesn't know which form a ticket came from, or what was promised. Like most help desks, it lets a company
add fields. [fields.py](../backend/src/call_copilot/hubspot/fields.py) lists ours. They are added when you connect
HubSpot on the page, or by the command `connect-hubspot`. Only what is missing is added, so you can do it as often as
you like.

## 3. Never twice

Networks fail at bad moments: HubSpot makes the ticket, and the answer gets lost. We don't know if it worked. Trying
again could make two tickets, and not trying could make none.

The way out is a field called "Copilot form". It holds the number of our draft, and HubSpot refuses two tickets with the same
value there. So we simply try again, and if it is refused, we fetch the ticket that already exists. Many payment
systems do the same, and call it an "idempotency key".

## 4. When HubSpot is slow or down

- **The call still starts.** You see the customer, and a note that the requests are missing.
- **An approved form isn't lost.** It stays open with a message, and you click Approve again.
- **At most 100 questions in 10 seconds** are allowed. [client.py](../backend/src/call_copilot/hubspot/client.py)
  waits and tries again when it is told to slow down.
- **HubSpot's search is a few seconds behind.** Something you just ticked off would come back for a moment.
  `TickedOff` remembers it until the search has caught up.

## Tests worth reading

[pretend_hub.py](../backend/tests/pretend_hub.py) is a HubSpot in 240 lines. It keeps tickets, refuses doubles and can
be told to break. [test_hubspot.py](../backend/tests/test_hubspot.py) uses it, so no test needs an account.

A pretend service only knows what we believe about the real one. That is its weakness. So before you trust it, try the
real one once, as we did here.

## What the real HubSpot taught us

| We wondered | The answer |
|---|---|
| Does a free account offer service keys? | Yes |
| Which permission do calls need? | None of their own. The ones for contacts are enough |
| May we add fields of our own to calls? | Yes |
| Does it refuse a double? | Yes, for tickets, calls and contacts |
| How far is the search behind? | Up to about 6 seconds in our try |

Two things were different from what we believed, and both are corrected:

1. **Every label must be unique.** HubSpot has a field of its own with the label "Form", so it refused ours, and the
   command only said "HubSpot isn't responding". Now all our labels start with "Copilot", and the backend's window
   shows HubSpot's own name for the problem.
2. **"Ticket owner" is a list without choices.** The settings page offered it for linking, but nobody could have picked
   anything. Lists without choices are left out now.

The pretend HubSpot now refuses a label that is taken, and answers a double with the same code as the real one.
