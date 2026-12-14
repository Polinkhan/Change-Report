---
name: change-report
description: After finishing a code change, generate a modern one-page HTML report showing where the code changed (files, line numbers and a side-by-side diff), a visual flow of how the changed parts connect, and how to verify the change (commands, plus step-by-step checks in the web or mobile UI), then open it and give a 3-line summary in chat. Use it at the end of any bug fix, feature or refactor, and whenever the user asks "what did you change", "where did the code change", "how do I verify/test this", "show me the changes" or "change report".
---

# change-report

When you finish changing code, give the user a one-page HTML report that shows **where** the code changed and **how to verify** it. `template.html` next to this file is the finished page, and `build.py` fills it in. You only write the data.

## Ground rule: describe, don't run

This skill only **reads** git and **builds the page**. While making the report, don't run tests, builds, linters, dev servers, apps or any other project command. The only commands this skill runs are the `git` read commands below and `build.py`.

- If you already ran a check earlier in this session as part of doing the work, you may report its real result as `pass` or `fail`.
- Every other check is `todo`: written down for the user to run, not run by you.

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
  "flow": {
    "nodes": [
      {"id": "ui",  "label": "Cart page",  "sub": "browser"},
      {"id": "api", "label": "checkout()", "sub": "api/checkout.js", "state": "changed"},
      {"id": "err", "label": "400 Cart is empty", "sub": "response", "state": "new"}
    ],
    "edges": [
      {"from": "ui",  "to": "api", "label": "POST /checkout"},
      {"from": "api", "to": "err", "label": "empty cart", "state": "new"}
    ]
  },
  "verify": [
    {"status": "todo", "title": "Unit tests", "cmd": "npm test -- total", "expect": "All pass, including 'returns 0 for empty cart'"}
  ],
  "gui": [
    {"status": "todo", "platform": "web", "title": "Empty cart shows a friendly message",
     "url": "http://localhost:3000/cart",
     "steps": ["Open the cart page with no items in it", "Click Checkout"],
     "expect": "An inline 'Your cart is empty' message, with no error page"}
  ],
  "watch": ["Rounding to cents changes totals for every caller of calculateTotal()."]
}
```

### What goes in each field

- **files**: one entry per changed file.
  - `status` is `modified`, `added`, `deleted` or `renamed`.
  - `lines` are new-file line numbers from the `+c,d` part of the hunk headers (`4–7, 12`).
  - `add` and `del` come from `--stat`.
  - `note` is one line on *what and why*, not a restatement of the diff.
- **flow**: the real call path through the changed code, which you get by reading the code, not guessing.
  - Add one or two unchanged neighbours (the caller, the UI, the database) to show what the change affects.
  - Node `state` is `changed`, `new` or left out for unchanged. Edge `state: "new"` marks a new path.
  - `sub` is a short file path or a kind ("database", "browser"). Aim for 3–8 nodes. Leave out `flow` for docs or config-only changes.
- **verify**: 1–5 command-line checks that would *fail if the fix were wrong*: the narrowest test command, a type check, or a curl or CLI call that reproduces the original problem. Each check needs a `cmd` and an `expect`. Follow the ground rule for `status`, and add `result` (the real output) only for `pass` or `fail`.
- **gui**: checks a person does by hand in the **user interface**. Include this when the change affects anything a user can see or do in a web or mobile app, and leave it out for backend-only or library changes.
  - `platform` is `web` or `mobile` (or another name such as `desktop`).
  - `url` is the page to open, if known.
  - `steps` are short click- or tap-level actions in order ("Open Settings → Network", "Tap Save").
  - `expect` is exactly what should appear on screen.
  - Include the edge case the change fixed (empty state, error message, permission denied). Status is `todo`.
- **watch**: real risks, side effects, or things you didn't check. Use `[]` if there are none.

## 3. Build, open, summarise

```bash
python3 "SKILL_DIR/build.py"              # SKILL_DIR = the folder containing this SKILL.md
python3 "SKILL_DIR/build.py" --base main  # for work that is already committed
```

It checks the JSON, adds the diffs, keeps `.change-report/` out of git, and prints the report path. If it prints an error, fix `data.json` and run it again.

Open the report (`xdg-open`, `open` or `start`, depending on the OS). If you can't, print the `file://` path. Then reply in chat with no more than 3 lines: what changed, how many checks are left for the user (command and GUI), and the report path.
