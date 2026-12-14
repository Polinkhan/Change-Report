# change-report

A tiny agent skill. After an AI agent changes your code, it generates a modern one-page HTML report and opens it:

- **Where the code changed**: each file with its line numbers, a one-line reason and a VS Code-style side-by-side diff
- **Flow**: a diagram of how the changed parts connect
- **How to verify**: commands to run, plus **How to verify in GUI**, step-by-step checks in the web or mobile UI

The skill never runs your tests or app. It only reads git and lists the checks for you to do.

It's three files with no dependencies: [SKILL.md](SKILL.md), [template.html](template.html) and [build.py](build.py) (needs Python 3 and git). The agent writes `.change-report/data.json`, and `build.py` adds the git diffs and builds the page. Open `template.html` on its own to see a sample report.

## Install

| Agent | Put the three files in |
|---|---|
| Claude Code | `~/.claude/skills/change-report/SKILL.md` |
| Codex CLI | `~/.codex/skills/change-report/SKILL.md` |
| Cursor | `~/.cursor/skills/change-report/` |
| Others (Gemini CLI, Copilot, Windsurf…) | any folder; point your `AGENTS.md` at that folder's `SKILL.md` |

```bash
mkdir -p ~/.claude/skills/change-report && cp SKILL.md template.html build.py ~/.claude/skills/change-report/
```

Then ask: *"fix the empty-cart bug and give me a change report"*, or after the work is done, *"what did you change and how do I verify it?"*
