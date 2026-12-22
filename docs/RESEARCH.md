# What existing agent-assist products do

_Checked on 2026-12-22 against each product's own pages._

"Agent assist" means a human talks to the customer, and software helps that person before, during and
after the call.

## What each product offers

A dash means the pages we read don't mention it. That is not proof that the product lacks it.

| | Genesys Copilot | Google Agent Assist | Amazon Connect | Exotel AI Assist | Balto | Minerva CQ |
|---|---|---|---|---|---|---|
| Customer details | From the earlier bot chat | - | Customer Profiles | - | From the CRM, as the call starts | Built during the call |
| Live speech to text | Yes | Yes | - | Yes | - | Yes |
| Help articles without searching | Yes, if an admin linked them | Yes | Yes | Yes | - | Yes |
| Guided steps | Button to load a script, and a checklist of up to 7 items that can tick itself | - | Step-by-step guides | - | Prompts during the call | - |
| Pulls details out of the talk | - | Yes, in the summary | - | - | Yes, into notes and CRM fields | Yes, such as name, email and account number |
| Summary after the call | Yes | Yes | Yes | Yes | Yes | Yes |
| Suggests reason or outcome | Yes, the person picks | Whether it was resolved | - | Yes, the person can override | Yes, in the summary | Yes, in the summary |
| Person reviews before saving | Yes, the summary can be edited | - | - | Suggestions can be changed | No review described | No review described |

Two patterns stand out:

- **The after-call summary is universal.** All six have it.
- **Checking what the AI filled in is barely described.** Balto says notes reach the CRM "without the
  agent copying anything across". This is the risky part, so it is where our design takes most care.

Not covered: Dialpad and Salesforce (their pages refused to load).

## What support people fill in

Fields that appear in at least three of Zendesk, Freshdesk, Oracle, Amazon Connect Cases and Shopify:

| Field | Who should fill it in our project |
|---|---|
| Customer, owner, reference number, created time | The system. No AI needed |
| Subject, description or notes | AI drafts, person approves |
| Reason or resolution | AI picks from a fixed list, person approves |
| Status, priority | AI suggests, person approves |
| Custom fields for each kind of request | AI drafts, person approves |

Useful fixed lists:

- **Status** (Zendesk): new, open, pending, hold, solved, closed
- **Priority** (Zendesk, Freshdesk): low, normal or medium, high, urgent
- **Return reasons** (Shopify): defective, not as described, wrong item, unwanted, size, style, colour,
  other (needs a note)

## What goes wrong in real use

The most useful source is an interview study of 13 phone support staff at a power company. It is small
and covers one site, but no assist vendor wrote it.

| What staff reported | What we will do |
|---|---|
| Phone numbers came through in pieces, so they retyped them | Look up the caller by number, and check spoken numbers against real records |
| Most prefilled text needed correcting or deleting | Leave a field empty when unsure, and show the words each value came from |
| Strong accents and dialects were often not recognised | Test with Hinglish and accented speech before relying on audio |
| Too much text on screen hid what mattered | Show little, most important first |
| Earlier lookups disappeared during a call | Keep everything found during the call on screen |
| One person's long calls were only partly transcribed | Plan for reconnecting during long calls |
| Staff valued the transcript when they couldn't hear | Always keep the transcript available |

A separate study of 5,172 support agents, using text chat, found 15% more issues solved per hour with AI
suggestions. New staff gained most. The most skilled got slightly faster, with a small drop in quality.

Minerva's claim of 38% shorter calls comes from its own pilot.

## Sources

- Genesys: [Agent Copilot](https://help.genesys.cloud/341926), [use case](https://help.genesys.cloud/usecases/genesys-agent-copilot/)
- Google: [features](https://docs.cloud.google.com/agent-assist/docs/features), [proactive knowledge assist](https://docs.cloud.google.com/gemini-enterprise-cx/agent-assist/pgka.md.txt), [summary sections](https://docs.cloud.google.com/gemini-enterprise-cx/agent-assist/summarization-with-custom-sections)
- Amazon Connect: [AI agents](https://docs.aws.amazon.com/connect/latest/adminguide/amazon-q-connect.html), [guides](https://docs.aws.amazon.com/connect/latest/adminguide/step-by-step-guided-experiences.html), [summaries](https://docs.aws.amazon.com/connect/latest/adminguide/view-generative-ai-contact-summaries.html), [Customer Profiles](https://aws.amazon.com/connect/customer-profiles/), [case fields](https://docs.aws.amazon.com/connect/latest/adminguide/case-fields.html)
- [Exotel AI Assist](https://exotel.com/products/agent-assist/)
- Balto: [agent assist](https://www.balto.ai/real-time-agent-assist/), [notetaker](https://www.balto.ai/real-time-notetaker/)
- [Minerva CQ paper, written by the vendor](https://arxiv.org/html/2509.12589v1)
- Form fields: [Zendesk](https://developer.zendesk.com/api-reference/ticketing/tickets/tickets/), [Freshdesk](https://developers.freshdesk.com/api/#ticket_attributes), [Oracle](https://docs.oracle.com/cd/E88990_01/books/OnDemOLH/codwrapactivhelp.html), [Shopify return reasons](https://shopify.dev/docs/api/admin-graphql/latest/enums/ReturnReason)
- [Interviews with 13 call-centre staff](https://arxiv.org/html/2507.00513v1)
- [Generative AI at Work, 5,172 agents](https://arxiv.org/html/2304.11771v2)
