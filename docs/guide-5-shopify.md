# Reading guide 5: a real store

This follows one question, "who is calling?", from our backend to a Shopify store and back. It builds on
[guide 1](guide-1-caller-lookup.md).

Look at both sides before reading:

1. Open your store at https://admin.shopify.com, then **Customers** and **Orders**. You see Sunita Rao and
   order HA1001.
2. Ring as **Sunita Rao** in our app. The same order appears, and this time it came from Shopify.

## What lives where

| In Shopify | In our database |
|---|---|
| Customers, products, orders | Service requests and earlier contact: the "help desk" |
| | Calls, transcripts and form drafts |

Shopify is made for selling. It has no place for "technician comes on Tuesday". Many companies therefore use a
shop system and a separate help desk, and so do we. An approved form goes to the help desk, never to Shopify.

## The whole trip

```
 calls/service.py          "who has this number?"
        │
 directory.py              the list of questions (a Protocol)
        │
        ├── sandbox/directory.py      our own tables, when no store is connected
        │
        └── shopify/directory.py      turns Shopify's answers into our own types
                 │         │
                 │         └── sandbox/helpdesk.py    requests and earlier contact
                 │
            shopify/client.py  ◄──►  your Shopify store
```

`calls/service.py` didn't change at all. That is what the boundary in `directory.py` was for: guide 1 said a
real company would only need another file like `sandbox/directory.py`, and now there is one.

## 1. Talking to Shopify

Read [client.py](../backend/src/call_copilot/shopify/client.py).

- **Keys and passes.** Our two keys are exchanged for a pass that works for one day. Only the pass travels with
  each question. If someone copied it, it would soon be worthless.
- **One question lists everything it wants.** This style is called GraphQL. We ask for the city but not for the
  street, so the street never even reaches our backend.
- **What people type is sent separately from the question.** Otherwise a clever order number could change the
  question itself.
- **It gives up after 5 seconds,** because someone is waiting on the phone.

## 2. Turning answers into our own types

Read [directory.py in shopify/](../backend/src/call_copilot/shopify/directory.py), starting with
`find_by_phone`.

| Read | The idea to take away |
|---|---|
| `_find_by_phone` | A search may return near misses, so we compare the numbers ourselves before showing anyone's details |
| `find_by_order_number` | Only letters and digits get through, because `*` means "anything" in Shopify's search |
| `_status` | Two systems use different words. Shopify's "fulfilled" means handed over, not delivered |
| `Memory` | Why the transcript doesn't stutter, and what happens when Shopify stops responding |

**`Memory` is worth a second look.** Every spoken line sends the whole call to the screen again. Without it,
each line would wait half a second for Shopify. So answers are kept for a minute. If Shopify disappears during
a call, the last answer stays in use, because slightly old details help more than an error message.

**A detail can be unknown.** Our made-up data was complete. In a real store, a customer may have no city and no
email. In [directory.py](../backend/src/call_copilot/directory.py) those are now `| None`, and mypy then
pointed out every place that had forgotten about it.

## 3. Filling the store

Read [demo_store.py](../backend/src/call_copilot/shopify/demo_store.py). It is part of the `reset` command.

- **It checks twice before deleting.** The store must be a development store, and the customer must carry our
  tag. Customers you add yourself stay.
- **It is patient.** Shopify allows a development store five new orders a minute. We have seven, so it waits.
- **Families are a special case.** Shopify gives a phone number to one customer only. The Mehtas share one, so
  it is on their addresses, and `find_by_phone` looks there too.

[people.py](../backend/src/call_copilot/sandbox/companies/appliances/people.py) describes the customers once, for both places.

## Changing tables that already hold data

[Migration 0005](../backend/migrations/versions/0005_store.py) is the first one that changes existing data.
Requests used to point at a row in our orders table. With Shopify that row doesn't exist, so they now hold the
order's number. The migration copies each number over before it removes the old link.

## Measured with the real store, 25 December 2026

| What | Result |
|---|---|
| All 6 customers, compared with our own tables, detail by detail | Identical |
| The first call after starting, which also signs in | 1.5 seconds |
| Later calls | 0.4 to 0.8 seconds |
| The same customer again within a minute | A few thousandths of a second |
| Filling the store | About 80 seconds |

## Tests worth reading

[test_shopify.py](../backend/tests/test_shopify.py) needs no internet. A pretend Shopify in
[pretend_shop.py](../backend/tests/pretend_shop.py) answers instead.

- `test_someone_new_is_a_stranger`: the pretend search returns *everyone*, and still nobody's details show up.
- `test_the_call_goes_on_when_the_store_stops_responding`.
- `test_never_fills_a_store_that_really_sells`.

A pretend Shopify only knows what we taught it. If the real one changes, these tests don't notice.

## Things to try

1. In Shopify, add a customer with the phone number +91 90000 00099. Wait a minute, then ring as **New
   number**. They are recognised, and details you left out are simply missing.
2. Cancel an order in Shopify, wait a minute, and ring as that customer.
3. Switch off your internet during a call.
4. Put a wrong letter in the store's address in `backend/.env`, restart, and ring.

`reset` brings the demo customers back to how they were. It doesn't remove a customer you added.

## What it doesn't do yet

- **Orders disappear from our view 60 days after they were created in Shopify.** Older ones need an extra
  permission. The demo orders look old but are created when you run `reset`, so running it again brings them
  back.
- **It shows at most the newest 20 orders of a customer,** and up to 20 products of each.
- **Promised day, delivery day, warranty and languages** are extra details that we add. For other orders
  Shopify only knows the delivery day, and only if the delivery company reports it.
- **A change in Shopify shows up after at most a minute.** Shopify can also tell us about changes by itself
  (webhooks), but for that our backend has to be on the internet.
