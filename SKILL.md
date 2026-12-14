---
name: change-report
description: After finishing a code change, generate a modern one-page HTML report with two parts, where the code changed (files, line numbers and a side-by-side diff) and how to verify it in the GUI (step-by-step checks in the web or mobile app), then open it and give a 3-line summary in chat. Use it at the end of any bug fix, feature or refactor, and whenever the user asks "what did you change", "where did the code change", "how do I verify this", "show me the changes" or "change report".
---

# change-report

When you finish changing code, give the user a one-page HTML report with two sections: **Where the code changed** and **How to verify in GUI**. `template.html` next to this file is the finished page, and `build.py` fills it in. You only write the data.

**Describe, don't run.** This skill only reads git and builds the page. Don't run tests, builds, linters, dev servers, apps or any other project command for it. The GUI checks are written down for the user to do by hand.

## 1. Get the facts from git

```bash
git status --short          # every changed, added, deleted and untracked file
git diff --stat HEAD        # +/- counts per file
git diff -U0 HEAD           # the @@ -a,b +c,d @@ headers give the changed line numbers
```

Every file git shows must be in the report. If the user had uncommitted changes before you started, include only your own. For work that is already committed, use `--base <branch or commit>` in both git and `build.py`.

## 2. Write `.change-report/data.json` at the repo root

Write only this JSON. Don't edit any HTML. `build.py` adds each file's side-by-side diff from git by itself.

```json
{
  "title": "Fix NaN total when checking out an empty cart",
  "what": "One sentence: what is different now.",
  "why": "One sentence: the root cause or the reason.",
  "agent": "Claude Code",
  "branch": "main",
  "date": "2026-12-14",
  "files": [
    {"path": "src/api/checkout.js", "status": "modified", "lines": "4–8", "add": 5, "del": 1,
     "note": "Return 400 when the cart is empty, before any pricing runs"}
  ],
  "gui": [
    {"status": "todo", "platform": "web", "title": "Empty cart shows a friendly message",
     "url": "http://localhost:3000/cart",
     "steps": ["Open the cart page with no items in it", "Click Checkout"],
     "expect": "An inline 'Your cart is empty' message, with no error page"}
  ]
}
```

### What goes in each field

- **files**: one entry per changed file.
  - `status` is `modified`, `added`, `deleted` or `renamed`.
  - `lines` are new-file line numbers from the `+c,d` part of the hunk headers (`4–7, 12`).
  - `add` and `del` come from `--stat`.
  - `note` is one line on *what and why*, not a restatement of the diff.
- **gui**: 1–5 checks a person does by hand in the **user interface** to confirm the change works.
  - `platform` is `web` or `mobile` (or another name such as `desktop`).
  - `url` is the page to open, if known.
  - `steps` are short click- or tap-level actions in order ("Open Settings → Network", "Tap Save").
  - `expect` is exactly what should appear on screen.
  - Include the edge case the change fixed (empty state, error message, permission denied). `status` is `todo`.
  - For a change with no visible effect (backend-only or a library), give the closest thing a user can see, such as the page that calls the changed API. Use `[]` only if nothing in any UI is affected.

## 3. Build, open, summarise

```bash
python3 "SKILL_DIR/build.py"              # SKILL_DIR = the folder containing this SKILL.md
python3 "SKILL_DIR/build.py" --base main  # for work that is already committed
```

It checks the JSON, adds the diffs, keeps `.change-report/` out of git, and prints the report path. If it prints an error, fix `data.json` and run it again.

Open the report (`xdg-open`, `open` or `start`, depending on the OS). If you can't, print the `file://` path. Then reply in chat with no more than 3 lines: what changed, how many GUI checks the user should do, and the report path.
