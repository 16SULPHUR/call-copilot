# Reading guide 10: rules and actions

A customer asks "can I still send it back?". The support person has to find the policy, look up when it was
delivered, and count the days. Then, for a cancellation, they open the shop's system and look for the order again.

Now the policy appears next to the words that brought it up, with the answer worked out. And one button, with one
confirmation, cancels the order.

Try it first: ring as the **Mehta family**, answer, pick Anil, and scroll to his order.

## Who does what

| | Who | Why |
|---|---|---|
| Writing the rule | The company | It is their promise |
| Noticing that it matters now | The AI | It understands "wapas karna hai" |
| Working out whether it holds | Our code | Ten days is arithmetic |
| Deciding, and clicking | The support person | They carry the responsibility |

**This is the most important idea in this guide.** Many products let the AI read all policies and write an answer.
That sounds good, and is sometimes wrong, and then a customer was promised something that doesn't exist. Here the AI
can only point. It never even gets the text of the rule. It gets its name, and one sentence about when somebody
needs it.

## The trip of a rule

```
 1 "wapas karna hai"               the transcript
        │
 2 The AI: returns, with a quote   backend/src/call_copilot/forms/reader.py
        │
 3 Did the customer say that?      backend/src/call_copilot/policies/view.py   (believable)
        │
 4 Delivered, at most 10 days ago? the same file                               (_checks)
        │
 5 On the screen                   frontend/src/call/Policies.tsx
```

- **It costs no extra question.** The AI fills in the form and points at rules in the same answer. With a free limit
  of 15 questions a minute, that matters.
- **Only the customer's words count.** If the support person mentions refunds, no rule about refunds pops up.
- **It appears below the conversation,** so the form and the buttons don't move while your mouse is on the way.
- **The AI can miss one.** That's why "Look up a rule" lists them all, with a search. It also works without the AI.

**Why no "vector search"?** That is the usual way to find the right one among thousands of articles. A list of twenty
sentences fits into the question itself, which is simpler and easier to check. With hundreds of articles you would
need it, as a step before this one.

## The trip of a click

Read [actions/service.py](../backend/src/call_copilot/actions/service.py) from the top. It is the only code that
changes something for a customer that can't be taken back.

1. **The first click only shows what will happen.** "No, leave it" is where the first button was, so a double click
   does nothing.
2. **The order is fetched again.** The page may be five minutes old, and the parcel may have left since.
3. **The conditions are checked again,** in the backend. The button being visible proves nothing.
4. **The call is locked,** so two clicks can't cancel twice.
5. **It is written down:** what was done, to which order and when. The AI then knows it for the summary.

## What Shopify taught us

Read `change_order` in [shopify/directory.py](../backend/src/call_copilot/shopify/directory.py). It was tried with real
orders in the test store:

- **"Cancel" only starts it.** Shopify answers right away and works on it later. So we ask again until it is done.
  It took about four seconds.
- **Cancelled doesn't mean refunded.** For an order without a real payment, Shopify cancelled it and said nothing
  about the money. Now we look whether the money is really back. If not, the screen says so: "do that by hand in
  Shopify".

The second one was only found by trying. A pretend shop would have refunded happily.

## Changing them

On the Settings page, **Rules** and **Actions** have the same conditions as guide 9. Admins can change "10 days" to
"14", write new rules, or take an action away. They can't invent an action, because somebody first has to program
what it does.

## Tests worth reading

- [test_policies.py](../backend/tests/test_policies.py): a rule nobody asked about, and a quote that was never said.
- [test_actions.py](../backend/tests/test_actions.py): the double click, the stranger's order, the parcel that just
  left.
- [Rules.test.tsx](../frontend/tests/Rules.test.tsx): `test("nothing happens before the second click")`.

## How good is it?

The exam of guide 3 now also knows which rules each call needs. Results of 25 December 2026, for 40 calls to both
companies, with one question at the end of each call:

| | Right | Wrong | Missing |
|---|---|---|---|
| Rules | 25 | 1 | 2 |
| Forms | 39 | 1 | 0 |
| Fields | 121 | 1 | 3 |

- **Wrong** means that a rule appeared which nobody needed: somebody had a bill that was too high, and the rule about
  unpaid bills came up. That costs a glance.
- **Missing** is why you can always look one up by hand.

## What it doesn't do yet

- **No limit per person.** A real company might let new colleagues only cancel up to a certain amount.
- **Rules are typed in.** Many companies have them in a help center already, and would want to connect that.
- **An action can't be undone from here.** The warning says so.
