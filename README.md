# change-report

A tiny agent skill. After an AI agent changes your code, it generates a modern one-page HTML report and opens it:

- **Where the code changed**: each file with its line numbers and a one-line reason
- **Flow**: a diagram of how the changed parts connect
- **How to verify**: checks with copyable commands and expected results, marked passed / failed / to do

There are no scripts and no dependencies: just [SKILL.md](SKILL.md) and [template.html](template.html). The agent fills in the JSON block inside the template. Open `template.html` on its own to see a sample report.

## Install

| Agent | Put `SKILL.md` and `template.html` in |
|---|---|
| Claude Code | `~/.claude/skills/change-report/SKILL.md` |
| Codex CLI | `~/.codex/skills/change-report/SKILL.md` |
| Cursor | `~/.cursor/skills/change-report/` |
| Others (Gemini CLI, Copilot, Windsurf…) | any folder; point your `AGENTS.md` at that folder's `SKILL.md` |

```bash
mkdir -p ~/.claude/skills/change-report && cp SKILL.md template.html ~/.claude/skills/change-report/
```

Then ask: *"fix the empty-cart bug and give me a change report"*, or after the work is done, *"what did you change and how do I verify it?"*
