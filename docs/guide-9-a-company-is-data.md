# Reading guide 9: a company is data

The forms used to be Python code. A shop that wanted one more question on its return form would have needed a
programmer. Now everything that differs between companies is one piece of data, called a **profile**. An admin
changes it on the Settings page, and the next call already uses it.

Try it first: sign in as an admin, open **Settings**, choose a form and add a field. Describe it in one sentence, for
example "the colour of the product, if the customer mentions it". Save, get a call, and watch.

## The whole trip

```
 1 The admin adds a field       frontend/src/settings/Forms.tsx
        │
 2 The whole profile is sent    frontend/src/settings/SettingsPage.tsx
        │
 3 Does it make sense?          backend/src/call_copilot/company/profile.py
        │
 4 Saved, with a version        backend/src/call_copilot/company/store.py
        │  the next call
 5 The AI is told about it      backend/src/call_copilot/forms/reader.py
        │
 6 Its answer is checked        backend/src/call_copilot/forms/checks.py
```

## 1. What is in a profile

Read `Profile` in [profile.py](../backend/src/call_copilot/company/profile.py), then compare the two examples:
[the appliance shop](../backend/src/call_copilot/sandbox/companies/appliances/profile.py) and
[the internet provider](../backend/src/call_copilot/sandbox/companies/internet/profile.py).

| Part | Appliance shop | Internet provider |
|---|---|---|
| Things a customer has | Orders with products | Connections with services |
| Why somebody probably calls | The delivery is late | The line lost its signal |
| Forms | Return, visit, complaint, call back | Fault, moving, plan, bill, call back |
| How a call can end | Solved, we follow up … | The same, and "Technician visits" |
| Notes for the AI | Words this company uses | Other words |
| Rules and actions | See [guide 10](guide-10-rules-and-actions.md) | |

**The proof that it works:** the internet provider was added without changing the code that takes calls. No file
outside its folder knows that it exists, except one list with two names in it.

## 2. One sentence per field

The sentence that the admin writes goes to the AI as it is, in the instructions. That is all the "training" there is.
It works because the model already understands language. It only has to know what this company means.

The answer isn't trusted more because of that. The same checks as in guide 3 run for every company: is it one of the
allowed answers, does the customer own this product, and were those words really said?

**The AI's answer has a fixed shape, and that shape is now built from the profile,** too. The model can't answer with
a field that doesn't exist.

## 3. Conditions instead of code

"Late" used to be a line of Python. Now it is data:

> status **is** shipped, and promised day **has passed**

Read [rules.py](../backend/src/call_copilot/company/rules.py). There are only eight tests, such as "is", "has passed"
and "in the last … days". That is few on purpose. With more, we would have invented a programming language, and
admins would need a programmer again.

## 4. What can go wrong when people change settings

| Danger | What happens |
|---|---|
| A form without a name, or two with the same one | Refused, with a sentence that says what to fix |
| Two admins save at the same time | The second one is told, instead of wiping out the first one's work. That is what `version` is for |
| A form is removed while somebody has it open | The screen says so, and another form can be started |
| A new version of this program needs more than an old profile has | The standard profile is used, and a line in the log says so. Taking calls goes first |
| Everything is a mess | "Back to the standard" |

A name never changes after the first save, only the label does. Saved forms point to the name, and old ones must
stay readable.

## 5. Measuring a second company

The exam from guide 3 has ten calls to the internet provider now. Without them, "it works for every company" would
only be a hope. Run only those with `--company internet`.

On 25 December 2026 the AI picked the right form in 9 of those 10. The other one is worth knowing. Farida's WiFi doesn't
reach the bedroom, and we agree to call her tomorrow. The AI often opens "Call back" where "Fault report" is right.
We tried two better sentences. The first helped in 1 of 3 tries. The second helped in 1 of 4, and another call that had
been right went wrong. So the old sentence stayed. **Changing a sentence is easy, and knowing whether it helped is
not.** Without the exam, one lucky try would have convinced us.

## Things to try

1. Leave the demo, and try it again as **Sandbox Fibre**. Ring as Vikram.
2. Change "Return" so that the AI should only use it when somebody says "elephant". Then ring as a customer with a
   return.
3. Open Settings in two windows, and save in both.

## What it doesn't do yet

- **The Settings page can't change everything.** What a company sells and why people call is still a file, because you
  set it up once.
- **No history.** You can go back to the standard, but not to last Tuesday.
- **Nobody measures a changed form.** A real product would let the admin test a sentence on a few old calls before
  saving it.
