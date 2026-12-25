# Reading guide 6: call wrap-up

This follows one promise, "we'll call you back", from the end of a call until it shows up when the customer
calls again. It builds on [guide 3](guide-3-form-filling.md), because a summary is made of the same parts as a
form.

Try it once before reading: ring as **Imran Qureshi**, answer, let the call play to its end, and click
**End call**. Finish the form, then look at the summary: what we promised, and by when. Click **Save** and ring
as Imran again. The promise is now one of the likely reasons.

## The whole trip

```
 1 The call ends                  backend/src/call_copilot/calls/service.py    (end)
        │
 2 An empty summary opens         backend/src/call_copilot/wrapup/summary.py   (start_summary)
        │
 3 The AI's turn comes            backend/src/call_copilot/forms/filler.py
        │
 4 Ask the AI                     backend/src/call_copilot/wrapup/writer.py
        │
 5 Check what it wrote            backend/src/call_copilot/forms/checks.py
        │
 6 Show it                        frontend/src/wrapup/SummaryPanel.tsx
        │  you click Save
 7 Add it to earlier contact      backend/src/call_copilot/wrapup/service.py   (save)
        │  the customer calls again
 8 Show the open promise          backend/src/call_copilot/calls/reasons.py    (open_promise)
```

## What is new, and what is reused

Read [definitions.py in wrapup/](../backend/src/call_copilot/wrapup/definitions.py) first. A summary is a list of
fields, exactly like a form. So the inputs, the checks, the evidence and "the person's edit wins" didn't have to
be written again. They were moved to places that both can use:

| File | Used by the form and the summary for |
|---|---|
| [filling.py](../backend/src/call_copilot/forms/filling.py) | Writing a value, and leaving alone what a person wrote |
| [checks.py](../backend/src/call_copilot/forms/checks.py) | Deciding whether a value may go in |
| [Fields.tsx](../frontend/src/form/Fields.tsx) | Drawing the inputs with their evidence |

Why isn't the summary simply a fifth form? A call can have several forms or none, and each becomes a request.
Every conversation has exactly one summary, and it becomes earlier contact. In
[tables.py](../backend/src/call_copilot/wrapup/tables.py) the call's id is also the summary's own id. That one
line makes a second summary for the same call impossible.

## 1. When it opens

The summary opens in the same step that ends the call, and it is empty. The AI fills it in afterwards. That
order matters: without a key, without internet or on a bad day at Google, you still have a summary to fill in.

No summary opens if the customer said nothing. There would be nothing to write.

## 2. Taking turns

[filler.py](../backend/src/call_copilot/forms/filler.py) now does both jobs. Look at `_listen`: first the form's
last question, then the summary. Two separate jobs would ask at the same moment and use up the free limit
together. One job can't get in its own way.

The AI writes a summary once, because the call is over. The mark for that (`written`) is in the database and not
in memory, so a restart doesn't make it write again.

## 3. Checking a promise

A made-up promise is the worst mistake this functionality could make: a colleague would later apologise for
something nobody said. So these things are code, and not a polite request to the AI:

- **A promise needs the support person's own words.** "You'll send it tomorrow, right?" is the customer hoping.
  See `said_by` in the definitions.
- **A day needs somebody who named it.** Read [days.py](../backend/src/call_copilot/forms/days.py). It knows the
  words for days in English, in Hinglish and in Hindi letters. This also repairs a mistake in the forms: Sunita
  asks for a call "in the evening, after five", and the AI used to fill in tomorrow.
- **The fields have to agree.** See `_agree` in [service.py](../backend/src/call_copilot/wrapup/service.py). A day
  without a promise is dropped. And a call with a promise in it can't be "Solved".
- **"Tomorrow" becomes a date.** Your colleague reads the summary next week, and then tomorrow is another day.
  See `with_dates` in checks.py.

**One detail on the screen:** the AI may open a form a few seconds after the call. If that pushed the summary
down, a click on Skip could land on Discard. So the summary never gives up its place. See
[CallScreen.tsx](../frontend/src/call/CallScreen.tsx).

The summary text itself has no quote, because it covers the whole call. No code can check it. **So read it before
you save it.**

## 4. The promise comes back

Read `open_promise` in [reasons.py](../backend/src/call_copilot/calls/reasons.py). It uses no AI. The newest
promise of the last 30 days is shown, until somebody ticks it off on the home page. People forget that, so it also
counts as done once a later call ended as "Solved". That second part is a guess.

## How good is it?

The 30 sample calls of guide 3 now have a second set of answers, in
[summaries.py](../backend/evals/summaries.py). For the texts, the exam looks for words that must be there and
claims that must not. Results of 25 December 2026, with `gemini-3.5-flash-lite`, 30 calls per run:

| Run | Summary | Outcome | Promise | By when |
|---|---|---|---|---|
| 1. First instructions | 30 of 30 | 27 of 30 | 17 of 20 | 30 of 30 |
| 2. Better instructions | 29 of 30 | 26 of 30 | 19 of 20 | 30 of 30 |
| 3. The same again | 30 of 30 | 28 of 30 | 19 of 20 | 30 of 30 |
| 4. With the check that the fields agree | 30 of 30 | 28 of 30 | 19 of 20 | 30 of 30 |

"By when" also counts the calls in which it has to stay empty.

Later that day, with settings, rules and a second company, for 40 calls: summary 36 of 40, outcome 37 of 40, promise 26
of 27, by when 40 of 40. The four summaries aren't wrong, but each leaves out a detail that we look for, such as a day.

What we learned:

- **The same question gives different answers.** Runs 2 and 3 used exactly the same instructions. Judge a change
  by several runs, not by one.
- **Code can only catch what contradicts itself.** In runs 2 and 3 the AI called Harpreet's call solved, and wrote
  down a promise in the same answer. We added `_agree` for that. In run 4 it wrote no promise, so there was nothing
  to compare, and the wrong "Solved" stayed.
- **Read the texts, not only the score.** The first run had 30 correct summaries, but some said "tomorrow". No
  number showed that.
- **What it still gets wrong:** a refund or a visit that is still to come is sometimes "Solved". And when a
  customer changes their mind twice, it notes a promise that nobody made in the end. Look at those two fields before you save.

Run it yourself from `backend/`. It takes about 6 minutes and uses 40 of your free questions:

```
uv run python -m evals --summaries
```

## Tests worth reading

- [test_summary.py](../backend/tests/test_summary.py): what gets saved, a triple click, and a promise that only
  the customer made.
- [test_filler.py](../backend/tests/test_filler.py): the last four tests, about taking turns.
- [test_checks.py](../backend/tests/test_checks.py): `test_a_day_has_to_be_named`.
- [Summary.test.tsx](../frontend/tests/Summary.test.tsx): what you see while the AI is still writing.

## Things to try

1. Start typing in the summary at once, before the AI is done. Your words stay.
2. End a call and refresh the page. The summary is still there, and nobody else can ring.
3. Ring as **Mehta family** without picking a person, and end the call after a few lines. You can pick the
   person now, or skip the summary.
4. Save a promise for today. Tomorrow, ring as the same customer: the promise is overdue.
5. Turn off your internet before you end a call, and write the summary by hand.

## What it doesn't do yet

- **It doesn't remind you.** An open promise is on the home page and shows up when the customer calls, but nothing
  rings on the day itself.
- **It doesn't check that form and summary agree.** You could approve a visit for Friday and save a summary that
  says Saturday.
- **A saved summary can't be changed.**
- **The day check looks at words, not at meaning.** If somebody says "Monday" about something else, and the AI
  uses that Monday for our promise, only you can see the mistake.
