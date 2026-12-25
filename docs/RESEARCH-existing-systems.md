# How real support works, and how we could fit in

_Checked on 2026-12-25. This adds to [RESEARCH.md](RESEARCH.md), which compares what the products offer. Here the
question is how they fit into a company that already has its own systems. Nothing below is decided or built yet._

## In short

- A company won't replace its help desk for us. We have to **work on top of what it has**.
- Our strongest idea already exists in big products: Amazon and Microsoft fill in forms from a conversation, too.
  That is a good sign, and a good source to learn from.
- To become generic, everything that is special about one company has to move **out of the code and into settings**.
- Best next step: **connect a real help desk**, so an approved form becomes a ticket there.

## What a company already has

The first two columns are common practice. The last says what we have today.

| System | What it does | Examples | In our project |
|---|---|---|---|
| Phone system | The number, the menu ("press 1"), the queue, the recording | Exotel, Ozonetel, Amazon Connect | Simulated |
| Help desk or CRM | Customers, tickets, earlier contact. **Support people work in here all day** | Freshdesk, Zoho Desk, Salesforce | Our own small one |
| Order system | Orders, refunds, stock | Shopify, SAP | Shopify, real |
| Courier and technicians | Where the parcel is, who visits when | Shiprocket, field service apps | Missing |
| Policies | What is allowed, such as "returns within 10 days" | Help articles, documents | Missing |

A survey of over 150 managers in North America found that support people switch between **nine programs** on
average, and that only 58% of customer data is visible in one place [1]. That is the problem worth solving.

## What happens on a real call

| Step | Where | What is manual today | Do we help? |
|---|---|---|---|
| 1. The customer picks a menu option and waits | Phone system | | Outside our project |
| 2. The phone rings, and the customer's record and tickets pop up [2] | Help desk | | Yes |
| 3. The support person checks who is calling | Help desk, order system | Asks for order number, name | Partly: a reminder |
| 4. They find the order, parcel or visit | Order system, courier | Copies numbers between tabs | Yes for orders. No for parcels and visits |
| 5. They check what is allowed | Policies | Searches, or asks a supervisor | Not yet |
| 6. They **do** something: cancel, refund, book a visit | Order system | Clicks through another program | No. We only write it down |
| 7. They fill in a ticket | Help desk | Types it all | Yes |
| 8. After the call: a note, and the outcome from a list [2] | Help desk | Types it all | Yes |
| 9. Another team does the rest: refunds, technicians, couriers | Several | | Only as a due date |
| 10. The customer gets the ticket number and news | SMS, WhatsApp | | Not yet |

So a call is not finished when it ends. The ticket passes it on to other people, and **a good ticket is what makes
their work possible**. That is why form filling is worth so much.

An example from India: one large appliance maker controlled a complaint only until it was given to a local service
partner. Which technician went, when, and whether the customer was happy, stayed unknown. Their fix included a code
sent to the customer, which they only give to the technician when they are satisfied [3].

**What Indian law asks of an online shop** [4]: confirm a complaint within 48 hours, resolve it within one month, and
give a ticket number that lets the customer follow it. We have the number and a due date. Sending the number, and
warning before those limits, is missing. (This is our reading of the rules, not legal advice.)

## How similar products fit in

There are three ways:

| Way | Who | How it works | Good | Bad |
|---|---|---|---|---|
| **Replace** | Amazon Connect, Salesforce, Zendesk | Phone, tickets and AI from one company | Everything fits together | The company has to move everything |
| **Specialise** | Gorgias | A help desk made for online shops. Orders appear next to the call [5] | Very good at one thing | Only for shops |
| **Sit on top** | Cresta, Balto, Convin, Google Agent Assist | Listens to the existing phone system, and shows help beside the existing help desk | Nothing has to be replaced | Many connections to build |

**The flow is nearly the same for all that sit on top:**

```
phone system ──copy of the sound──▶ speech to text ──▶ AI ──▶ panel beside the help desk
                                                        │              │
                       customer, orders, policies ──────┘              ▼
                                                        support person checks ──▶ help desk
```

**What each one teaches us:**

- **Amazon Connect** fills in form fields during a call [6]. An admin writes a short description per field, such as
  "The customer's order number, 8 digits". A field shows "Not enough info" when the AI doesn't know, and an info button
  explains why it chose a value. Our forms work the same way: each field has a `meaning`, stays empty when unsure, and
  shows the customer's words. We quote what was said. Amazon shows the AI's reasoning.
- **Zendesk** goes one step further and **does** things [7]. A company writes a procedure in plain sentences, the AI
  suggests "cancel this item and refund it", and after a click it happens in Shopify. Lookups may run without a click.
  Zendesk recommends that for lookups and for actions that people nearly always accept, but a refund should always get
  a click. Usually at most four suggestions are shown at once.
- **Microsoft** only lets the AI change the fields that an admin has listed. No list, no changes [8].
- **Google** sells the pieces: sound comes in over a standard for copying calls (SIPREC), and ready-made panels can be
  put into any help desk [9].
- **Cresta** has a sidebar in the browser that stays when the support person changes tabs [10]. **Balto** works with any
  software phone that lets it hear the sound [11].
- **Exotel**, an Indian phone company, can send us a live copy of a call [12]. But both people arrive mixed in one
  channel, so we would have to work out who is speaking. Twilio can send them separately [13].

These are mostly the companies' own pages, so they describe the good side.

## What a generic system looks like

"Generic" doesn't mean that the AI can do everything. It means that the engine is the same for every company, and
the differences are settings.

| Stays the same: the engine | Different for each company: settings |
|---|---|
| Follow a call and write down who said what | Where customers, orders and tickets live |
| Pick the right form and fill it in | Which forms there are, their fields and choices |
| Show the evidence, drop anything unproven | What counts as proof of who is calling |
| Wait for a person's click | Which actions exist, and who may do them |
| Sum up the call | The list of outcomes |
| Measure how often the AI is right | The sample calls to measure with |

The same engine in three companies:

| | Appliance shop | Internet provider | Clinic |
|---|---|---|---|
| Looks up | Order, warranty | Connection, plan, outages in the area | Appointments |
| A form | Technician visit: product, problem, day | Fault: since when, lights on the router | Booking: doctor, day, reason |
| Action | Cancel the order | Restart the line | Move the appointment |
| Special care | Refund limits | Who owns the connection | Health data, much stricter |

**How connections stay manageable.** Companies such as Merge offer one connection for many ticket systems. Their model
has three layers, and we can copy the idea [14]:

1. A small common part that every system has: title, status, priority, customer, due date.
2. Extra fields that only this company has, passed along with their own names.
3. A way to talk to the original system directly, for the rare special case.

**The trick for forms:** don't invent them. Help desks can list their own ticket fields, for example Freshdesk [15] and
HubSpot [16]. So we read the company's fields, an admin adds one sentence per field for the AI, and the form is ready.

## How we would have to change

**What already fits:**

- `directory.py` is a boundary. Shopify replaced our own tables without changing the rest.
- The help desk is already a separate part, `HelpDesk`, beside the shop.
- Forms are described as data, with a meaning per field. The database, the AI and the screen all read that.
- Every row belongs to a workspace, which was made for demo visitors and could also hold companies.
- Evidence, approval and the exam work for any form.

**What doesn't:**

| Today | Problem | Change |
|---|---|---|
| Tickets only exist in our own table | A real company would have to look in two places | Tickets go to their help desk, and history comes from it |
| Four forms in Python code, and `RequestKind` in 12 files of the backend | A new company needs a programmer | Forms come from settings |
| Four fixed outcomes | Each company has its own list | A setting |
| Approving only writes a request | Steps 5 and 6 are still by hand | Actions, each with its own click |
| One company for the team | | A company per workspace |
| Our own full page | A tenth program to switch to | A small panel. Zendesk allows 320 pixels at most [17] |
| Sound from a microphone | Real calls come from a phone system | A connection to one, later |

## Suggested order

| # | Step | What you see | What you learn | Costs |
|---|---|---|---|---|
| 1 | **A real help desk** | Approve a form, and the ticket is there | Connecting two systems, retries, no doubles | Free |
| 2 | **Forms from settings** | Add a field in the help desk, and it appears here and fills itself in | Designing for change | Free |
| 3 | **A second company** | An internet provider, made without new code | Whether step 2 really worked | Free |
| 4 | **Policies and actions** | "Returns within 10 days: allowed", then one click cancels the order in the test shop | Searching with AI, safe actions | Free |
| 5 | **Panel and real phone** | The copilot inside the help desk, on a real call | Live phone sound | Costs money, needs business documents |

Step 4 includes functionality 6, help articles. Hosting on AWS can happen at any point.

**Which help desk for step 1:**

| | Free? | Own fields? | Fits? |
|---|---|---|---|
| **HubSpot test account** | Yes. It ends after 90 days without use [18] | Yes, and it can list them [16] | **Best** |
| Zoho Desk | Yes, 3 people [19] | Not in the free plan [19] | Fine for step 1, not for step 2 |
| Freshdesk | Several sources say 6 months, without access for programs. Not checked with Freshdesk | | No |

**What we would not do:** connect ten systems. One shop, one help desk and two companies are enough to prove the idea.

## Still open

- Real speech over a phone line is worse than our recordings. We haven't measured what that does to the forms.
- The free Gemini key may use what we send to improve Google's products. Real customers would need a paid one.
- India's new data protection rules mostly start in May 2027 [20]. We haven't checked what they mean for recorded calls.

## Sources

1. [CX Foundation on Valoir's survey, April 2026](https://cxfoundation.com/blog/contact-center-agents-still-use-nine-apps)
2. [Exotel with Freshdesk](https://developer.exotel.com/docs/integrations/freshdesk)
3. [TrackoField: after-sales service of an appliance maker](https://trackobit.com/aftersales-field-service-software-home-appliance), written by the seller
4. [Consumer Protection (E-Commerce) Rules, 2020](https://www.legitquest.com/act/consumer-protection-e-commerce-rules-2020/91C8), rules 4 to 7
5. [Gorgias Voice](https://www.gorgias.com/products/voice)
6. [Amazon Connect: autofill](https://docs.aws.amazon.com/connect/latest/adminguide/autofill-guides.html)
7. Zendesk: [Shopify refunds](https://support.zendesk.com/hc/en-us/articles/7719560079642), [actions](https://support.zendesk.com/hc/en-us/articles/9174548349978)
8. [Microsoft: Case Management Agent](https://learn.microsoft.com/en-us/dynamics365/customer-service/administer/set-up-autonomous-case-agents)
9. Google Agent Assist: [phone systems](https://docs.cloud.google.com/agent-assist/docs/siprec), [panels](https://docs.cloud.google.com/agent-assist/docs/ui-modules)
10. [Cresta Knowledge Agent](https://cxtoday.com/cresta-launches-knowledge-agent-to-reduce-agent-tab-switching)
11. [Balto without an app](https://cxtoday.com/balto-launches-an-app-free-version-of-its-platform)
12. [Exotel: live sound](https://developer.exotel.com/docs/agentstream/stream-voicebot-applet)
13. [Twilio: live sound](https://www.twilio.com/docs/voice/media-streams)
14. Merge: [the ticket](https://docs.merge.dev/merge-unified/ticketing/common-models/tickets/the-ticket-object), [beyond the common part](https://merge.dev/features/customization)
15. [Freshdesk for programmers](https://developers.freshdesk.com/api/)
16. [HubSpot tickets](https://developers.hubspot.com/docs/api-reference/crm-tickets-v3/guide)
17. [Zendesk apps](https://developer.zendesk.com/apps/docs/apps-v2/core_api)
18. [HubSpot test accounts](https://developers.hubspot.com/docs/getting-started/account-types)
19. [Zoho Desk plans](https://www.zoho.com/desk/pricing-comparison.html)
20. [Law firm overview of the DPDP Rules](https://www.barandbench.com/law-firms/view-point/meity-notifies-final-digital-personal-data-protection-rules-2025)
