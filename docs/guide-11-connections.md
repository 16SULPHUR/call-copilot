# Reading guide 11: every company connects its own systems

The keys for Shopify and HubSpot used to be lines in `backend/.env`. Only the person who runs the backend could change
them, and they worked for one company. Now an admin opens the **Connections** page, picks a store and a help desk, and
pastes the keys. Each company has its own.

There is also a second real help desk to choose from: Zoho Desk.

**An example.** The appliance shop keeps its tickets in HubSpot, and Sandbox Fibre uses Zoho Desk. Both work in the
same app at the same time. When somebody at the shop approves a return, it becomes a ticket in HubSpot. When somebody
at Sandbox Fibre approves a fault report, it becomes one in Zoho. The code that takes the call is the same, and doesn't
know which of the two it was.

## The whole trip

```
 1 The admin pastes the keys       frontend/src/connections/ConnectionsPage.tsx
        │
 2 May this person do that?        backend/src/call_copilot/api/connections.py
        │
 3 Try the keys                    backend/src/call_copilot/zoho/connection.py      (or hubspot/, shopify/)
        │
 4 Encrypt and save them           backend/src/call_copilot/connections/safe.py
        │
 5 Let go of the old connection    backend/src/call_copilot/connections/manager.py
        │
 6 Everybody gets a fresh desk     backend/src/call_copilot/desk.py                 (Desks.clear)
        │  the next call
 7 The form becomes a ticket       backend/src/call_copilot/zoho/helpdesk.py
```

## 1. What a service has to describe

Read `Service` in [service.py](../backend/src/call_copilot/connections/service.py), then
[hubspot/connection.py](../backend/src/call_copilot/hubspot/connection.py), which is the shortest example.

A service says what people read on the page, which fields they fill in, how to try the keys, and how to work with them.
The backend sends this description to the browser, and the page is drawn from it. So a new service needs no new page.

[choices.py](../backend/src/call_copilot/connections/choices.py) is the list of all services. Now there are three:

| Service | Kind | What it needs |
|---|---|---|
| Shopify | Store | Store address, client ID, client secret |
| HubSpot | Help desk | One service key |
| Zoho Desk | Help desk | Country, client ID, client secret, and a code that works once |

Shopify is not offered to an internet provider. Its connections are never "shipped", so an online shop makes no sense
there. `fits` checks that.

## 2. How the keys are kept safe

With such a key you can read all customers of a company. So we don't write it into the database as it is. Read
[safe.py](../backend/src/call_copilot/connections/safe.py), it is short.

Think of a safe in an office. The database is the safe with the keys inside. `COPILOT_SECRET_KEY` opens the safe, and it
is kept somewhere else: in `backend/.env`, and later in the hosting company's own store for secrets.

| Somebody has | What they can do |
|---|---|
| A copy of the database, such as an old backup | Nothing with the keys. They see which service it is, but not the keys |
| Only `COPILOT_SECRET_KEY` | Nothing. There is nothing to open |
| Both | Read the keys. So never keep the two in the same place |

Three details are worth knowing:

- **The method is AES-GCM.** It is a standard one, and we didn't invent anything. It also notices when somebody has
  changed what was saved.
- **Every row has a label:** the company, the kind and the service. A row only opens with its own label. Without that,
  somebody who can write to the database could copy one company's row to another company, and use its keys there.
- **The page never gets a key back.** It shows the account's name, since when, and who connected it. What is never sent
  can't leak.

The command `secret-key` makes a random key and adds it to `backend/.env`. It doesn't show it. **Keep a copy of that
file.** Without the key, the saved connections can't be opened any more, by anybody. Then `serve` refuses to start and
says why. Put the old key back, or run `forget-connections` and connect everything again.

Starting anyway would be worse. The app would show our made-up customers, and somebody could believe they are real.

## 3. What happens when the admin clicks Connect

Read `connect` in [manager.py](../backend/src/call_copilot/connections/manager.py), from top to bottom.

1. **Who is asking?** Only an admin may do this. A visitor of the demo may change settings in their own copy, but not
   this, because it makes our server send messages to another one.
2. **Is there a secret key?** Without it nothing could be saved, so the admin is told at once.
3. **Is somebody of this company on the phone?** Then it has to wait.
4. **Do the values look right?** Spaces around them are removed. Something with a line break in it is refused.
5. **Do the keys work?** We ask the service itself, and also try to read a customer and a ticket or an order. A key
   without the right permission is noticed now, and not during a call.
6. **Prepare the account.** HubSpot gets our extra fields. For Zoho we look up which department new tickets belong to.
7. **Encrypt and save.** One more look whether somebody is on the phone, because step 5 took a moment.
8. **Let go of the old connection.** The next person who arrives opens the new one.

**The admin can't type any web address they like.** A store has to end in `.myshopify.com`, HubSpot has one address,
and Zoho has eight, in a list. Otherwise the page could be used to reach computers that only our server can see.

## 4. What the people at work notice

**During a call, nothing can be changed.** The screen, the AI and the form all work with one customer. If the system
behind them changed, the form could end up with somebody else. The admin reads "Ravi is on the phone. Do this when the
call is over."

**After a change, all screens of this company connect again by themselves.** `Desks.clear` in
[desk.py](../backend/src/call_copilot/desk.py) throws away the desks, which know the old connection. It closes the
live connections with the code for "try again later". The browser already knew what to do with that from guide 1: it
waits half a second and comes back. Then it gets a new desk with the new connection. Other companies notice nothing.

What was filed before stays where it is. After a change from HubSpot to Zoho, the old tickets are still in HubSpot, and
the call screen no longer shows them.

## 5. The lines in backend/.env still work

They belong to the first team, the appliance shop.

| For the first team | What is used |
|---|---|
| Connected on the page | The page |
| Not connected on the page, but keys in `backend/.env` | The keys in `backend/.env` |
| Neither | Our own tables |

**The page wins.** That has one effect that could surprise you: after you disconnect on the page, the keys from
`backend/.env` are used again. The page says so. To go back to our own tables, remove those lines too.

Store and help desk are decided separately. A shop can have its store in `backend/.env` and its help desk on the page.

## 6. Zoho Desk: four things that look alike

HubSpot gives you one key that works until you delete it. Zoho uses the more common way, called OAuth. Read the top of
[zoho/client.py](../backend/src/call_copilot/zoho/client.py). Imagine a gym:

| At Zoho | At the gym | How long it works |
|---|---|---|
| Client ID and secret | Your name and signature. They say who is asking | Until you delete them |
| Code | The voucher you hand in on the first day | Once, and only for a few minutes |
| Refresh token | The membership card you get for it | Until somebody takes it back |
| Access token | The ticket for today, printed when you show your card | One hour |

The access token goes along with every request. If somebody steals it, it is worthless after an hour. The refresh token
travels only when we need a new one. We save it encrypted, and we don't save the code at all.

Zoho answers "200, all fine" even when it refuses to give a token. The truth is inside the answer, so the client looks
there.

## 7. What the free Zoho can't do, and what we do about it

| | HubSpot, free | Zoho Desk, free |
|---|---|---|
| Fields of our own on a ticket | Yes | No |
| A list of calls | Yes | No |

So two things stay with us. Read [zoho/helpdesk.py](../backend/src/call_copilot/zoho/helpdesk.py) and the table in
[zoho/tables.py](../backend/src/call_copilot/zoho/tables.py).

- **Our table remembers what Zoho has no field for:** which form it was, which order, and which customer.
- **Summaries and promises stay in our own help desk.** `ZohoHelpDesk` is given a second help desk for that, and passes
  them on.

The ticket itself lives in Zoho. When a colleague closes it there, you see that on the next call.

**Never twice, without a field of our own.** In HubSpot, the ticket carries the number of our form, and HubSpot refuses
a second one. Zoho can't do that. So `file_request` works like a careful cook who writes on the list before going to the
shop:

1. Write down "I am going to make a ticket for this form", and save it.
2. Make the ticket in Zoho.
3. Write its number next to the note.

If the answer gets lost in step 2, there is a note without a number. On the next try we know that something broke off, so
we first look through this customer's tickets. Is there one with the same subject, made since then, that belongs to no
other form? Then that is ours. Only if there is none, we make a new one.

**Zoho may write to your customers.** Many help desks send an email when a ticket is made or closed. That depends on the
notification settings in the Zoho account, and not on us. So for trying it out, only use made-up customers with
addresses such as `sunita@example.com`. Nobody can receive those.

## 8. How you see that it works

[previews.py](../backend/src/call_copilot/connections/previews.py) draws a card for each system, with the newest
tickets or orders. Who sees what is the interesting part:

| Who | Where | The records | Whether it works |
|---|---|---|---|
| Admin | Home and Connections | Real ones, from the company's own systems | They could be read just now |
| Visitor of the demo | Home | Their own made-up ones, marked "as an example" | Our real test account was asked |

Why does a visitor not see the real tickets? The demo is open to everybody. A stranger could read what is in your
HubSpot, or fill it with nonsense. So nothing a visitor does leaves their own copy. And why do we say "as an example"?
Because a made-up ticket under the name HubSpot would otherwise look like a real one.

Each card is drawn like the system it stands for, and a click opens the ticket or order. The drawings are in
[platforms/](../frontend/src/platforms/Platform.tsx), and [looks.ts](../frontend/src/platforms/looks.ts) lists what
differs: Shopify says "Unfulfilled", HubSpot "New", Zoho "Open". That is also why the backend sends each fact on its
own, and not a finished sentence. The first page of the app uses the same drawings with fixed examples.

The question "does it work?" is asked at most every ten minutes, and all visitors share the answer. Zoho's free account
only allows 5,000 requests a day. In production, visitors aren't told how anybody's account is doing.

## 9. How to add another service

Say you want Zendesk. You need one folder, `zendesk/`, with three files:

| File | What is in it |
|---|---|
| `client.py` | Sends one request and returns the answer. Turns problems into sentences |
| `helpdesk.py` | The eight things from `HelpDesk` in [directory.py](../backend/src/call_copilot/directory.py) |
| `connection.py` | The description for the page: steps, fields, how to try the keys |

Then add one line to the list in [choices.py](../backend/src/call_copilot/connections/choices.py). The page, the
encryption, the check during a call and the forms already work with it. Also write a small pretend Zendesk for the
tests, as in guide 8.

## Things to try

1. Connect something with a wrong key. Read the message.
2. Get a call, and try to connect or disconnect while it is going on.
3. Try the demo, approve a form in a call, and look at the bottom of the home page.
4. Look at the table `copilot.connections` in the database. You can read which service it is, but not the keys.

## What it doesn't do yet

- **No "Connect with Zoho" button.** You have seen such buttons: you click, agree, and are done. For that, our app has to
  be registered with each service, and the service has to send you back to a public web address. So it comes with
  hosting. Pasting keys works from a laptop.
- **Summaries don't appear in Zoho.** They could be added to the customer there as a note, so that other teams read them
  too.
- **One department.** New tickets go to the department that Zoho calls the default. A free account has only one anyway.
- **Changing the secret key** means connecting everything again. A bigger product would encrypt the saved keys anew.
