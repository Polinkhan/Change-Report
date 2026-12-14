---
name: change-report
description: After finishing a code change, generate a modern one-page HTML report showing where the code changed (files and line numbers), a visual flow of how the changed parts connect, and steps to verify the change works, then open it and give a 3-line summary in chat. Use it at the end of any bug fix, feature or refactor, and whenever the user asks "what did you change", "where did the code change", "how do I verify/test this", "show me the changes" or "change report".
---

# change-report

When you finish changing code, give the user a one-page HTML report that shows **where** the code changed and **how to verify** it. `template.html`, next to this file, is the finished page. You only fill in its data.

## 1. Get the facts from git, not from memory

```bash
git status --short          # every changed, added, deleted and untracked file
git diff --stat HEAD        # +/- counts per file
git diff -U0 HEAD           # the @@ -a,b +c,d @@ headers give the changed line numbers
```

Every file git shows must be in the report. For untracked new files, use their line count. If a file changed that you didn't mean to change, fix it or mention it. If the user had uncommitted changes before you started, include only your own.
If the folder isn't a git repo, use your own record of the files you edited, and say that git wasn't available to confirm the list.

## 2. Write the report

1. Copy the template to `.change-report/report.html` at the repo root:
   ```bash
   mkdir -p .change-report && cp "<this skill's folder>/template.html" .change-report/report.html
   ```
   Then add `.change-report/` to `.git/info/exclude` (if it isn't there already) so the report is never committed.
2. In the copy, replace **only** the JSON inside `<script id="report" type="application/json">`. Don't touch the HTML, CSS or JS. Keep it valid JSON and escape `"` inside strings.

```json
{
  "title": "Fix NaN total when checking out an empty cart",
  "what": "One sentence: what is different now.",
  "why": "One sentence: the root cause or the reason.",
  "agent": "Claude Code",
  "branch": "main",
  "date": "2026-12-14",
  "files": [
    {"path": "src/api/checkout.js", "status": "modified", "lines": "4–7", "add": 5, "del": 1,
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
    {"status": "pass", "title": "Unit tests", "cmd": "npm test -- total", "expect": "5 passed", "result": "5 passed, 0 failed"},
    {"status": "todo", "title": "Check in the browser", "steps": ["Empty the cart", "Click Checkout"],
     "expect": "Inline message instead of an error page"}
  ],
  "watch": ["Rounding to cents changes totals for every caller of calculateTotal()."]
}
```

### What goes in each field

- **files**: one entry per changed file.
  - `status` is `modified`, `added`, `deleted` or `renamed`.
  - `lines` are new-file line numbers from the `+c,d` part of the hunk headers, written as ranges and commas (`4–7, 12`).
  - `add` and `del` come from `--stat`.
  - `note` is one line on *what and why*, not a restatement of the diff.
- **flow**: the real call path through the changed code, which you get by reading the code, not guessing.
  - Include one or two unchanged neighbours (the caller, the UI, the database) so the user can see what the change affects.
  - Node `state` is `changed`, `new` or left out for unchanged. Edge `state: "new"` marks a new path.
  - `sub` is a short file path or a kind ("database", "browser"). Aim for 3–8 nodes.
  - Leave out `flow` only for docs or config-only changes.
- **verify**: 1–5 checks that would *fail if the fix were wrong*. Use the narrowest test command, a curl or CLI call that reproduces the original problem, or click-by-click `steps` for UI. Every check needs an `expect`.
  - `pass` = you ran it in this session and it passed. Put the short real output in `result`.
  - `fail` = you ran it and it failed. Put the output in `result`, and never hide a failure.
  - `todo` = not run, for the user to do. Never write `pass` for something you didn't run.
- **watch**: real risks, side effects, or things you didn't check. Use `[]` if there are none.

## 3. Open it and summarise

Open the report (`xdg-open`, `open` or `start`, depending on the OS). If you can't open it, print the full `file://` path. Then reply in chat with no more than 3 lines: what changed, how many checks passed and how many the user still needs to run, and the report path.
