# Reading guide 2: live transcript

This follows one spoken line, from the moment it is said until it appears on the screen. It builds on
[guide 1](guide-1-caller-lookup.md), so read that first.

Try it once before reading: ring as **Sunita Rao**, click **Answer** and watch the conversation.

## The whole trip

```
 1 The player "says" a line       backend/src/call_copilot/sandbox/player.py
        │
 2 Save it as the next line       backend/src/call_copilot/calls/service.py   (hear)
        │
 3 Send the call to the screen    the same way as in guide 1. Nothing new was needed
        │
 4 Show it, stay at the end       frontend/src/call/Transcript.tsx
```

## 1. Someone says something

| Read | The idea to take away |
|---|---|
| [calls.py](../backend/src/call_copilot/sandbox/companies/appliances/calls.py) | The seven conversations. They are untidy on purpose, because real people are |
| [player.py](../backend/src/call_copilot/sandbox/player.py) | A task that runs beside the web server and speaks the lines |
| `lifespan` and `running` in [app.py](../backend/src/call_copilot/app.py) | How such a task is started, and stopped properly |

Three details in `player.py` are worth a second look:

- **It listens like a screen does.** Nothing in `calls/` knows the player exists. That paid off when we added
  real voices ([guide 4](guide-4-voices.md)): another program took its place, and the rest stayed as it was.
- **It doesn't remember where it was.** It counts the lines that are already saved. That is why you can
  restart the backend in the middle of a call and nothing is repeated or skipped. Keeping such knowledge in
  one place, the database, removes a whole group of bugs.
- **It expects trouble.** Someone may hang up in the middle of a sentence, or the database may disappear. A
  background task has no user who sees its errors, so it has to deal with them itself.

## 2. Saving it

Read `hear` in [calls/service.py](../backend/src/call_copilot/calls/service.py), then `LineRow` in
[calls/tables.py](../backend/src/call_copilot/calls/tables.py).

**The problem of order.** Two people can finish a sentence at the same moment. Both lines would look up "the
last number is 7" and both would become line 8. So `hear` locks the call first. The second line waits until
the first is saved, sees 8, and becomes 9. The database also refuses a second line 8, in case the code is
ever wrong.

The numbers matter later: when the AI fills in a form, it will point to the line that supports each field.

## 3. Sending it

Nothing changed here. In guide 1 we chose to always send the complete call, and the transcript is simply part
of it. Refreshing, reconnecting and a second window all worked without new code.

That choice has a limit. The comment on `Call` in `service.py` says when it would stop being a good one.

## 4. Showing it

[Transcript.tsx](../frontend/src/call/Transcript.tsx) is short, but one part takes thought: when to scroll.
The newest line should stay in view, but if you scroll up to read something, the page must not pull you back
down with every new sentence.

## Tests worth reading

- [test_player.py](../backend/tests/test_player.py): hanging up in the middle of a line, a restart in the
  middle of a call, and losing the database.
- [test_transcript.py](../backend/tests/test_transcript.py): twelve lines at the same moment, all with
  different numbers.
- [Transcript.test.tsx](../frontend/tests/Transcript.test.tsx): following the newest line, or not.

**How a test can check something that takes a minute:** in these tests the player talks a million times
faster (`play_speed`). They also wait for a message to arrive, not for a fixed time. A fixed time is either
too long, and slow, or too short, and then the test fails on a busy computer for no reason.

## Things to try

1. During a conversation, stop the backend with Ctrl+C and start it again. It carries on with the next line.
2. Scroll up while people are talking, then scroll back down.
3. Ring as **Mehta family** and pick the right person from what you hear.
4. Ring as **New number** and use the order number the caller reads out.
5. Hurry them up: copy `backend/.env.example` to `backend/.env`, set `COPILOT_PLAY_SPEED=3`, and restart the
   backend.

## What it doesn't do yet

- **Recorded calls are never misheard.** Their text comes from the script. When you answer the phone yourself,
  Gemini writes down what it hears, and that can contain mistakes. See [guide 4](guide-4-voices.md).
- **No AI.** It shows what was said and draws no conclusions. That starts with functionality 3.
- **Transcripts are never deleted.** They are saved in the database so that a refresh doesn't lose them. That
  is fine for made-up people. With real customers you would have to tell them, and delete the text after a
  while. Deleting a call already deletes its lines.
