# change-report

**See exactly what your AI agent changed, and how to verify it.**

When you ask Claude Code, Cursor, Codex, Gemini CLI or Copilot to fix something, you get a wall of text and a diff. It's hard to see *where* the codebase changed, *why* each file was touched, or *whether the fix was actually proven*. This skill makes the agent hand over a visual report instead.

| Section | What it shows |
|---|---|
| **Verdict** | Files changed, checks passed/failed, how many changes are explained, warnings |
| **Trust check** | Git facts vs the AI's claims: unexplained files, described files that didn't change, "passed" tests with no output, automated red flags, suggested review order |
| **Where the code changed** | Folder tree with added/removed bars, sensitive-area and flag badges, and a breakdown by kind of file |
| **How the pieces connect** | Flow diagram of the changed parts and their neighbours (added, changed, unchanged), showing the blast radius |
| **How to verify it** | Copyable commands, expected results, the AI's real output, manual steps, and tick boxes you check off yourself |
| **Line-by-line diff** | Each file with the AI's reason, notes pinned to specific lines, and automated flags (debug logs, skipped tests, `@ts-ignore`, secrets, swallowed errors) |
| **Risks & rollback** | Declared risks, assumptions, what wasn't verified, and ready-made undo commands |

It also writes `report.md`, a summary you can paste into a PR, with a Mermaid diagram that GitHub renders.

## Why you can trust it

Facts come from **git**, computed by a script. Explanations come from the **AI**. The report compares the two, so an AI can't quietly skip a file or claim a test passed without showing its output.

## Install

```bash
./install.sh                          # every agent found on this machine
./install.sh claude cursor            # just these
./install.sh --project ~/code/my-app  # also add a Cursor rule and an AGENTS.md entry to a project
./install.sh --uninstall
```

| Agent | How it picks up the skill |
|---|---|
| Claude Code | `~/.claude/skills/change-report` (skill, triggers automatically) |
| Codex CLI | `~/.codex/skills/change-report`, plus `AGENTS.md` with `--project` |
| Cursor | `~/.cursor/skills/change-report`, plus `.cursor/rules/change-report.mdc` with `--project` |
| Gemini CLI | `~/.gemini/skills/change-report`, plus `AGENTS.md` with `--project` |
| Copilot / Windsurf / Aider / others | `AGENTS.md` with `--project`, or paste `adapters/AGENTS.md.snippet` into the agent's instructions file |

The only requirements are **Python 3.8+** and **git**. There are no packages to install, and the report is a single offline HTML file.

## Use

Just ask:

- "Fix the empty-cart crash **and give me a change report**." The agent snapshots a baseline first, so your own uncommitted edits aren't attributed to it.
- "**What did you change and how do I verify it?**" after the work is done.
- "Make a change report for this branch against main." Runs `--base main --to HEAD`.

Or run the script yourself:

```bash
python3 scripts/change_report.py start      # before the AI edits
python3 scripts/change_report.py collect    # what changed (facts)
# the agent writes .change-report/narrative.json
python3 scripts/change_report.py build --open
python3 scripts/change_report.py clean      # remove the baseline and reports
```

Reports go to `.change-report/` in your repo. That folder is excluded from git automatically.

## Layout

```
change-report/
├── SKILL.md                     # instructions the agent follows
├── scripts/change_report.py     # git facts, trust check, HTML + Markdown output
├── assets/report_template.html  # the self-contained report page
├── references/narrative-schema.md
├── adapters/                    # Cursor rule + AGENTS.md snippet
└── install.sh
```
