---
name: change-report
description: Builds a visual, interactive HTML report of the code changes an AI agent made. It shows where the codebase changed (a folder/file map and an annotated line-by-line diff), how the changed parts connect (a flow diagram), how to verify the fix (runnable checks with real output), and the risks and how to roll back. It also cross-checks the agent's explanation against git and flags any change that was not explained. Use it after finishing any non-trivial code change, bug fix, refactor or feature, and whenever the user asks "what did you change", "where did you change the code", "how do I verify/test this", "show me the diff", "prove it works", "review your changes", "visualize the changes", "change report" or "before I merge". Also use it at the START of a coding task when the user wants a report at the end, so a clean baseline is captured first.
---

# change-report

People who ask an AI to fix something often can't tell **where** the codebase changed or **how to verify** the fix is real. A text summary is easy to skim past and easy for the agent to get wrong. This skill produces a single HTML page that separates:

- **Facts**: computed from git by a script. The files, lines, categories, sensitive areas and automated red flags. The agent can't misreport these.
- **Claims**: written by you, the agent. Why each file changed, how the pieces connect, how to verify it, risks and assumptions.

The report then compares the two. A changed file you didn't explain, or a file you described that didn't change, is shown prominently. A check you mark "passed" without real output is shown as "claimed". The point is to make your work **checkable**, not to make it look good, so write the narrative as an honest handover to a careful reviewer.

## Where things are

`SKILL_DIR` is the folder that contains this SKILL.md. The script needs only Python 3.8+ and git:

```
python3 "$SKILL_DIR/scripts/change_report.py" <start|collect|build|clean> [options]
```

All output goes to `.change-report/` at the repo root. That folder is added to `.git/info/exclude` automatically, so it never gets committed and the user's `.gitignore` is untouched.

## Workflow

### 1. Capture a baseline (before editing, if you can)

If you are about to make code changes and the user wants a report at the end (or this skill is triggered before the work starts), run:

```
python3 "$SKILL_DIR/scripts/change_report.py" start --task "<the user's request in one line>"
```

This snapshots the working tree, including uncommitted and untracked files, into a hidden git ref. It does not touch the branch, the index or any files. Without it, the report compares against `HEAD`, so any uncommitted edits the *user* made earlier would be attributed to you. If you're triggered after the work is done, skip this step and tell the user the base is `HEAD`, or pass `--base <ref>` if they name one (for example `--base main` for a whole branch). Use `--to HEAD` as well if your changes are already committed.

If the folder is not a git repository, tell the user and suggest `git init && git add -A && git commit -m baseline` *before* making changes. A report needs something to compare against.

### 2. Do the work

Solve the problem as you normally would. While working, keep note of what you actually run (tests, builds, curl calls) and their real output. You'll need them as evidence.

### 3. Collect the facts

```
python3 "$SKILL_DIR/scripts/change_report.py" collect
```

This prints a compact list of every changed file with +/- counts, category, sensitive-area flags and automated findings (leftover debug logs, skipped tests, `@ts-ignore`, possible secrets, swallowed errors and similar), and writes `changes.json`. Read the printed summary. Usually you don't need to open `changes.json`.

Look at it critically before you write anything. Did you change files you didn't mean to (formatting churn, stray debug code, a lockfile)? Fixing those now is better than explaining them later. Re-run `collect` after cleaning up.

### 4. Verify for real

Design checks that would **fail if the fix were wrong**, not just checks that something compiles:

- **Automated**: the narrowest test command that exercises the change (`npm test -- cart`, `pytest tests/test_x.py -k empty`, `go test ./pkg/...`), plus type check, lint or build where relevant. Write a regression test if none exists and it's reasonable to.
- **Reproduction**: the exact steps or command that showed the bug before, and what it shows now (a curl call, a CLI invocation, a script).
- **Manual**: for UI or behaviour that can't be automated here, give numbered click-by-click steps and the expected result.
- **Edge cases**: the boundaries a reviewer would worry about (empty input, unauthenticated user, large data, concurrent requests).

Run every automated check you can and paste the relevant real output (trimmed to the lines that matter, plus the pass/fail summary) into `evidence`. Mark a check `passed` only if you ran it and saw it pass. If you couldn't run it (no database, needs credentials, takes too long), mark it `not_run` and say why in `why`. An honest `not_run` is far more useful than an unverified `passed`. If a check failed, report `failed` with the output. Don't hide it.

### 5. Write the narrative

Write `.change-report/narrative.json`. The full schema with an example is in `references/narrative-schema.md`. Read it the first time you use this skill. In short:

- `title`, `task`, `summary`, `root_cause`, `approach`: plain language a teammate understands without reading the code.
- `files[]`: **one entry for every changed file** from `collect`, each with `why` (the reason, not a restatement of the diff), `risk` (low/medium/high) and optional line `notes` that pin explanations to specific new-file line numbers in the diff. Lockfiles and generated files still get a one-line entry.
- `flow`: nodes and edges that show how the changed code connects to the code around it: the caller, the changed function, what it calls, the data store, the UI. Read the code to build it. Don't guess. Include the important *unchanged* neighbours too, because that's what shows the blast radius. Link nodes to files with `file` so their status is filled in automatically. Typically 4–12 nodes.
- `before_after[]`: concrete observable behaviour per scenario.
- `verification[]`: from step 4.
- `risks[]`, `assumptions[]`, `not_verified[]`: be specific. "Didn't test on Safari", "Assumed the `orders.total` column is never null", "Migration not run against production-sized data".

### 6. Build and show the report

```
python3 "$SKILL_DIR/scripts/change_report.py" build --open
```

`build` re-collects the facts, so the report always matches the code as it is now. It writes `report.html` (the visual report) and `report.md` (a PR-description-ready summary with a Mermaid diagram that GitHub renders). It prints any trust issues: unexplained files, checks claimed without evidence, missing verification. **Fix those issues in the narrative and rebuild** until the only issues left are genuine (for example a check you honestly could not run).

`--open` opens the default browser. If you're in an environment without one (remote, container), skip it and give the user the printed `file://` path instead. If your harness can display HTML (an artifact or preview pane), show `report.html` there.

### 7. Tell the user

In chat, keep it short. The report holds the detail:

- the path to `report.html` (and `report.md` for the PR)
- one line on what changed and where (the number of files and the key ones)
- the verification result: what passed, what failed, and what *they* still need to check
- any high risks or trust issues still showing

## Writing good explanations

- **Why over what.** The diff already shows *what*. Write: "`total` was computed before the discount was applied, so the 0-item path divided by zero. The guard now returns early." Not: "Added an if statement."
- **Name side effects.** If a shared function changed, say who else calls it and whether they're affected.
- **Notes go on the lines that need them.** Use `notes` for the subtle lines (the actual fix, a tricky condition, a deliberate behaviour change), not every line.
- **Small is fine.** For a one-file fix, a two-node flow and one check is right. Don't pad.

## Options reference

| Command | Useful options |
|---|---|
| `start` | `--task "..."` |
| `collect` / `build` | `--base <ref>` compare against a branch or commit instead of the snapshot/HEAD · `--to <ref>` compare to a commit instead of the working tree |
| `build` | `--narrative path.json` · `--out report.html` · `--open` |
| `clean` | removes the baseline ref and `.change-report/` (`--keep-reports` keeps the files) |
| all | `--repo <path>` run against a repo other than the current directory |
