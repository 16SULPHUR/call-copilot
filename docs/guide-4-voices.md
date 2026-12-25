# Reading guide 4: voices

This follows sound: from a recording to your ears, and from your mouth to a customer who answers. It builds on
[guide 2](guide-2-live-transcript.md) and [guide 3](guide-3-form-filling.md).

Try both once before reading, with sound on:

1. Ring as **Sunita Rao** with **A recorded voice**, and click **Answer**.
2. Choose **You, with your microphone**, ring as **Kavita Sharma**, click **Answer** and say
   "Namaste, main aapki kya madad kar sakta hoon?" You need a Gemini key for this, and a headset helps.

The AI still never speaks for the support person. In the second kind of call it plays the *customer*, so that
you have someone to practise with.

## The whole trip

```
 A recorded call                                    You answer the phone

 recordings/*.wav                                   your microphone
        │                                                  │  frontend/src/sandbox/microphone.ts
 sandbox/player.py                                  sandbox/line.py   (hear)
        │                                                  │
        │                                           sandbox/live_customer.py  ◄──►  Gemini
        │                                                  │
        ├──────────────► sandbox/line.py  (play) ◄─────────┤
        │                       │                          │
        │                 your loudspeaker                 │
        │                                                  │
        └──────────────► calls/service.py (hear) ◄─────────┘
                                │
                  transcript and form filling, unchanged
```

The backend files are in `backend/src/call_copilot/`. Look at the bottom: both kinds of call end in the same
`hear` as before. The transcript and the forms can't tell the difference, so nothing in them had to be built
again.

## 1. The phone line

Read [line.py](../backend/src/call_copilot/sandbox/line.py) first. It carries sound and a few short commands,
and it is a connection of its own.

**Why not send the sound along with the live updates?** With a real phone, sound takes its own way too. The
copilot works with text and never needs the sound. So this file can later be replaced by a phone company, and
the rest stays.

## 2. Recorded calls

| Read | The idea to take away |
|---|---|
| [recordings.py](../backend/src/call_copilot/sandbox/recordings.py) | Expensive work is done once and saved. Playing a call needs no key and no internet |
| [player.py](../backend/src/call_copilot/sandbox/player.py) | A line appears once it was heard, and hanging up stops it in the middle of a word |

Details in `recordings.py` worth a second look:

- **It sounds like a phone on purpose.** A phone line carries 8,000 samples a second, and music about 44,000.
- **The file name is a fingerprint of the words.** Change a letter in a sample call, and the old recording no
  longer fits. So a voice can never say something else than the text on the screen.
- **`cut` solves a small puzzle.** Google allows only 10 of these requests a day, so a whole call is spoken
  in one go and then cut into lines. The longest silences aren't always the right places, because people also
  pause inside a sentence. The time each line should take settles it.

Sunita, Imran and Kavita were recorded with the `record` command. Its two models then reached their daily
limit, so the other four calls were spoken once by an older one, `gemini-3.1-flash-tts-preview`. That one
wants a different kind of request, so the command doesn't use it.

## 3. You answer the phone

| Read | The idea to take away |
|---|---|
| [roles.py](../backend/src/call_copilot/sandbox/roles.py) | What Gemini knows about the customer it plays. No script, only a story and a mood |
| [live_customer.py](../backend/src/call_copilot/sandbox/live_customer.py) | Three things at once: sending your voice, playing theirs, and writing down both |
| [microphone.ts](../frontend/src/sandbox/microphone.ts) | How a browser hands over sound, and why it asks for echo cancelling |
| [usePhoneLine.ts](../frontend/src/sandbox/usePhoneLine.ts) | When the microphone is on. Only during your own call |

Three details in `live_customer.py`:

- **The copilot never sees the role.** It gets the transcript and nothing else. Otherwise it could fill in the
  form from the story, and you would learn nothing about how good it is.
- **Sound arrives faster than it is spoken.** Gemini sends a sentence of five seconds in one. The transcript
  waits until you have heard it. If you interrupt, the part that wasn't played yet is thrown away.
- **Everything can break, and the call goes on.** If Gemini disappears, the screen says so, and you can still
  finish the form.

**Your voice** goes through our backend to Google and is stored nowhere by us. With a free key, Google may use
it to improve its products. The page says so before you choose it.

## What we learned from trying it

1. **Live transcripts come in Hindi letters:** "नमस्ते", not "Namaste". We asked for Indian English once, and
   Gemini began to *translate*. So we leave the letters as they are, and the forms are still in English.
2. **That exposed a bug.** The check that a sentence was really said dropped the vowel signs of Hindi letters,
   so "नहीं" became "नह". See `_words` in [checks.py](../backend/src/call_copilot/forms/checks.py). Every test
   passed, because every test used English letters. **Test with the kind of data you will really get.**
3. **In one live test call,** Kavita said "tomorrow morning, no wait, the day after, after ten". The form had
   the right product, work, day and time. That is one call, and not a measurement like the exam in guide 3.

## Tests worth reading

- [test_live_customer.py](../backend/tests/test_live_customer.py): a stand-in plays Gemini. You interrupt it,
  hang up, and lose the connection.
- [test_recordings.py](../backend/tests/test_recordings.py): every line has a recording, and calls are cut in
  the right place.
- [Sound.test.tsx](../frontend/tests/Sound.test.tsx): what the browser does when you refuse the microphone.

## Things to try

1. Hang up in the middle of a sentence.
2. Open the page in two tabs. Only the newest one speaks.
3. In your own call, interrupt the customer.
4. Refuse to help, or be very friendly, and listen to how the customer reacts.
5. Ring as **Harpreet Gill**, talk him into another day, and see whether the form follows.
6. Change a sentence in [calls.py](../backend/src/call_copilot/sandbox/companies/appliances/calls.py) and restart the
   backend. That line is now silent, until you run the `record` command from the [README](../README.md).

## What it doesn't do yet

- **No exam for live calls.** The 30 exam calls are written text. Real speech is misheard sometimes, and we
  haven't measured how much that costs.
- **A live call lasts 15 minutes at most.** That is Google's limit for one connection.
- **No two real people.** For that, sound has to go from one browser to another, and each voice needs its own
  transcript.
