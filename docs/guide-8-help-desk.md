# Reading guide 8: a real help desk

Companies already have a help desk. It is the program in which every request becomes a "ticket" that colleagues work
on. Nobody replaces it because of a new helper on the phone. So the copilot has to put its work there, and read
from there.

This follows one approved form until it is a ticket in HubSpot, and back again on the next call.

> **Not tried with a real account yet.** It was built from HubSpot's documentation, and tested against a small
> pretend HubSpot. The last part of this guide lists what still has to be checked.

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
has to be able to do, and nothing about how. Two classes can do them:

| Class | Keeps requests in | Used |
|---|---|---|
| [sandbox/helpdesk.py](../backend/src/call_copilot/sandbox/helpdesk.py) | Our own tables | In the demo, and without a key |
| [hubspot/helpdesk.py](../backend/src/call_copilot/hubspot/helpdesk.py) | A HubSpot account | With `COPILOT_HUBSPOT_KEY` |

The store (Shopify or our tables) and the help desk are two separate choices, because real companies mix them too.
Zendesk or Freshdesk would be a third class, and nothing else would change.

## 2. Our words and theirs

| Here | In HubSpot |
|---|---|
| Customer | Contact |
| Request, an approved form | Ticket |
| Earlier contact, a saved summary | Call |

HubSpot doesn't know which form a ticket came from, or what was promised. Like most help desks, it lets a company
add fields. [fields.py](../backend/src/call_copilot/hubspot/fields.py) lists ours, and the command
`connect-hubspot` adds them. It only adds what is missing, so you can run it as often as you like.

## 3. Never twice

Networks fail at bad moments: HubSpot makes the ticket, and the answer gets lost. We don't know if it worked. Trying
again could make two tickets, and not trying could make none.

The way out is a field called "Form". It holds the number of our draft, and HubSpot refuses two tickets with the same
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

A pretend service only knows what we believe about the real one. That is its weakness, and the reason for the list
below.

## Still to check with a real account

1. Does a free account offer service keys?
2. Which permission do calls need? HubSpot's list names some for contacts and tickets, and none for calls. If one is
   missing, the backend's window shows its name.
3. May we add fields of our own to calls?
4. Does it refuse a double the way we expect?
