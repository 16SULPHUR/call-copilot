# Reading guide 3: form filling

This follows one value, from a sentence the customer says until it is saved as a request. It builds on
[guide 2](guide-2-live-transcript.md), so read that first.

Try it once before reading: ring as **Kavita Sharma**, click **Answer**, and watch the visit form fill in.
She changes her mind about the day. You need a Gemini key for this; the [README](../README.md) explains how
to add one. Without a key you can still fill in every form by hand.

## The whole trip

```
 1 The customer says something    backend/src/call_copilot/forms/filler.py
        │
 2 Ask the AI                     backend/src/call_copilot/forms/reader.py, then gemini.py
        │
 3 Check every proposal           backend/src/call_copilot/forms/checks.py
        │
 4 Put it in the form             backend/src/call_copilot/forms/service.py   (suggest)
        │
 5 Show it with its evidence      frontend/src/form/FormPanel.tsx
        │  you click Approve
 6 Save it as a real request      backend/src/call_copilot/forms/service.py   (approve)
```

The AI only does step 2. Everything around it is ordinary code that expects the AI to be wrong, late or
absent. That is the main lesson of this functionality.

## Before you start: the forms are data

Read [definitions.py](../backend/src/call_copilot/forms/definitions.py) first. The four forms are written
there once, as a list of fields. The database, the instructions for the AI, the checks and the screen all
use that same list, so they can't disagree about what a form contains.

## 1. When to ask

[filler.py](../backend/src/call_copilot/forms/filler.py) runs in the background and listens to live updates,
like the player in guide 2. Three things to look for:

- **It asks only when the customer has said something new.** Your own lines go along as context, but don't
  start a new question. That halves the number of questions, and a free account allows only so many.
- **It never falls behind.** While it waits for an answer, people keep talking. The next question then holds
  everything that was said in the meantime, and not one question per line.
- **It waits longer after each failure**, or as long as Google asks for. Meanwhile the form works by hand.

## 2. Asking

| Read | The idea to take away |
|---|---|
| [reader.py](../backend/src/call_copilot/forms/reader.py) | The instructions, the question and the shape of the answer. Plain text you can read |
| [gemini.py](../backend/src/call_copilot/forms/gemini.py) | The only file that knows Gemini exists. Another AI would mean another file like this one |

Details in `reader.py` that make a difference:

- **The AI remembers nothing.** Every question holds the whole conversation and the form so far. So an answer
  that gets lost does no harm.
- **It answers with changes only,** each with the words from the conversation that support it. Those come
  *before* the value, because an AI writes from start to end: it has to find the evidence before it decides.
- **It gets a small calendar.** AI models are poor at calculating dates and good at looking them up.
- **It doesn't get private details.** The customer's name, number, email and city from our records are left
  out. A name the customer says aloud is still in the conversation.

## 3. Checking

[checks.py](../backend/src/call_copilot/forms/checks.py) is short, and the most important file here. Two
mistakes of an AI can be caught by plain code: a value that isn't possible, such as an order this customer
doesn't have, and a sentence nobody said. Both are dropped before you ever see them.

What code can't catch is a wrong reading of something that was really said. That is why the screen shows the
words, and why you approve.

## 4. Who wins

Read `suggest` in [forms/service.py](../backend/src/call_copilot/forms/service.py). The AI needs a few
seconds, and you may have done anything in the meantime. So it trusts nothing that was true when the question
was asked, and looks everything up again.

- **A field you changed belongs to you.** The AI leaves it alone, also when you emptied it.
- **The kind of form belongs to the AI until you touch the form.** Rekha Mehta's call shows why: it starts as
  a repair, and then she asks for a new iron.
- **No evidence, no form.** An empty form would only be in your way.

## 5. On the screen

| Read | The idea to take away |
|---|---|
| [FormPanel.tsx](../frontend/src/form/FormPanel.tsx) | Why the buttons are at the top, and why Enter does nothing |
| [FieldInput.tsx](../frontend/src/form/FieldInput.tsx) | How an update can arrive while you type without wiping out your sentence |

## 6. Approving

Read `approve` in [forms/service.py](../backend/src/call_copilot/forms/service.py). Two problems are solved
there, and you will meet both in other projects:

- **What did you agree to?** The screen sends the values you were looking at, and those are saved. If the
  backend used its own copy, the AI could change a field between your last look and your click.
- **What if it crashes halfway?** Our database and the company's are two systems, so they can't be changed in
  one step. The form's id goes along with the request. If the same form arrives twice, the company returns
  the first request and doesn't create a second one. This is called *idempotency*.

[filing.py](../backend/src/call_copilot/forms/filing.py) turns the values into a request people can read.

After hanging up you can still finish the form, and nobody can ring until you have approved or discarded it.
Call centres call this wrap-up time.

## How good is it?

Automated tests can't answer that. They use a stand-in for the AI, so they only show that *our* code is right.

For the AI there is an exam: 22 calls in [evals/calls.py](../backend/evals/calls.py), each with the right
form and a trap. They go through the same code as a real call. Run this from the `backend` folder:

```powershell
uv run python -m evals --quick
```

It counts right, wrong and empty fields. **Look at wrong first:** empty costs you a few seconds, but a wrong
day sends a technician to a closed door. Leave out `--quick` to ask after every line, as in a real call.

**The exam has not been taken yet.** There was no Gemini key when this was built, so nobody knows how often
the AI is right. The model in the settings is a guess until then.

## Tests worth reading

- [test_forms.py](../backend/tests/test_forms.py): what happens when you and the AI disagree, and a triple
  click on Approve.
- [test_filler.py](../backend/tests/test_filler.py): the AI fails, asks for patience, and comes back.
- [test_gemini.py](../backend/tests/test_gemini.py): a small web server plays Google. One test checks that no
  private details are sent.
- [Form.test.tsx](../frontend/tests/Form.test.tsx): typing while updates arrive.

## Things to try

1. Ring as **Mehta family**, pick Rekha, and watch the form change from a visit to a return.
2. Change a field while the customer is still talking. The AI doesn't touch it again.
3. Discard the form, then start the same one again. The AI fills it in from what was already said.
4. Hang up before you approve, and refresh the page. The form is still there.
5. Approve a form, end the call, and ring as the same person. The request is in their list.
6. Turn off your internet during a call and fill in the form by hand.

## What it doesn't do yet

- **It doesn't change existing requests.** Harpreet wants to move his visit. Approving adds a new request, and
  a remark warns you that the old one is still open.
- **It opens only the first form of a call.** For a second one, you pick the kind and the AI fills it in.
- **No summary of the call.** That is functionality 4.
- **Not for real customers.** With a free Gemini account, Google may use what we send to improve its products.
