# change-report

A tiny agent skill. After an AI agent changes your code, it ends its reply with a short report in the chat:

- **Where the code changed**: each file with its line numbers and a one-line reason
- **Flow**: an ASCII diagram of how the changed parts connect
- **How to verify**: numbered steps with expected results, marked ✅ ran / ❌ failed / ⬜ for you to do

There are no scripts and no dependencies. It's just [SKILL.md](SKILL.md).

## Install

| Agent | Put `SKILL.md` in |
|---|---|
| Claude Code | `~/.claude/skills/change-report/SKILL.md` |
| Codex CLI | `~/.codex/skills/change-report/SKILL.md` |
| Cursor | `~/.cursor/skills/change-report/SKILL.md`, or paste it into `.cursor/rules/change-report.mdc` |
| Others (Gemini CLI, Copilot, Windsurf…) | paste its body into `AGENTS.md` or the agent's instructions file |

```bash
mkdir -p ~/.claude/skills/change-report && cp SKILL.md ~/.claude/skills/change-report/
```

Then ask: *"fix the empty-cart bug and give me a change report"*, or after the work is done, *"what did you change and how do I verify it?"*
