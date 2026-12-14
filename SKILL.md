---
name: change-report
description: After finishing a code change, print a short report in the chat showing where the code changed (files and line numbers), a simple ASCII flow of how the changed parts connect, and numbered steps to verify the change works. Use it at the end of any bug fix, feature or refactor, and whenever the user asks "what did you change", "where did the code change", "how do I verify/test this", "show me the changes" or "change report".
---

# change-report

When you finish changing code, end your reply with a short report so the user can see **where** the code changed and **how to verify** it, without reading the whole diff. Keep it to about one screen, and put it in the chat. Don't create files.

## 1. Get the facts from git, not from memory

```bash
git status --short          # every changed, added, deleted and untracked file
git diff --stat HEAD        # size of each change
git diff -U0 HEAD           # the @@ -a,b +c,d @@ headers give the changed line numbers
```

For new untracked files, list them with their line count. Every file that git shows must appear in the report. If one changed that you didn't mean to change, fix it or say so. If the user had uncommitted changes before you started, list only your own.
Not a git repo? Then list the files you edited from your own record of the session, and say that git wasn't available to confirm the list.

## 2. Print the report in this format

````markdown
## Change report

**What changed:** <one sentence, what is different now>
**Why:** <one sentence, the root cause or the reason>

### Where the code changed
| File | Lines | What & why |
|---|---|---|
| `src/api/checkout.js` | 4–7 | Return 400 when the cart is empty, before any pricing runs |
| `src/cart/total.js` | 2, 6 | Guard against an empty list; round to cents |
| `tests/total.test.js` (new) | 1–12 | Tests for the empty cart and rounding |

### Flow
```
[Cart page] --POST /checkout--> [checkout()]* --calls--> [calculateTotal()]* --> (orders DB)
                                      |
                                      +--empty cart--> 400 "Your cart is empty"   (new)

* = changed   (new) = new path   [ ] = code   ( ) = data/external
```

### How to verify
1. ✅ `npm test -- total`: expect 5 passed. *Ran it: 5 passed.*
2. ⬜ `curl -X POST localhost:3000/checkout -d '{"items":[]}'`: expect `400 {"error":"Your cart is empty"}`
3. ⬜ In the browser: empty the cart, click Checkout, and expect an inline message instead of an error page.

**Watch out:** <risks, side effects, or what you didn't check. Omit this line if there is nothing real to say.>
````

## Rules

- **Lines** are new-file line numbers taken from the `+c,d` part of the diff hunk headers. Use ranges (`4–7`) and commas, and write `deleted` for a removed file.
- **Flow**: show the real call path through the changed code. Include one or two unchanged neighbours (the caller, the database, the UI) so the user can see what the change affects. Read the code to get the path; don't guess. Use plain ASCII boxes and arrows, keep lines under about 90 characters, and mark changed parts with `*`. For a one-file change a single line is fine. Skip the flow only when there is truly nothing to connect, such as a docs or config-only change.
- **Verify**: give 1–5 steps that would *fail if the fix were wrong*. Use real commands for this project: the narrowest test command, a curl or CLI call that reproduces the original problem, or click-by-click UI steps. Put the expected result on every step.
  - ✅ = you ran it in this session and saw it pass. Add the short result.
  - ❌ = you ran it and it failed. Add the short result. Never hide a failure.
  - ⬜ = not run (for the user to do). Never mark ✅ for something you didn't run.
- Keep it short: no preamble, no repeating the diff, and one line per file.
