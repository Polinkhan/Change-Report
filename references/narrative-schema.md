# narrative.json schema

Write this file to `.change-report/narrative.json`. Every field is optional except `files`, but the report is only useful if you fill in `files`, `flow` and `verification`. Unknown fields are ignored.

| Field | Type | Meaning |
|---|---|---|
| `title` | string | Short headline, e.g. "Fix crash when checking out an empty cart" |
| `task` | string | What the user asked for, in their words |
| `agent` | string | Who made the change, e.g. "Claude Code", "Cursor", "Codex" |
| `summary` | string | 1–3 sentences: what is different now |
| `root_cause` | string | Why the problem happened (bug fixes). For features: the gap being filled |
| `approach` | string | How you solved it and why this way rather than the obvious alternative |
| `before_after` | array of `{aspect, before, after}` | Observable behaviour per scenario |
| `files` | array of file objects | **One per changed file** (see below) |
| `flow` | `{nodes, edges, caption?}` | How the changed parts connect (see below) |
| `verification` | array of check objects | How to prove it works (see below) |
| `risks` | array of `{level, text, mitigation?}` | `level` is low/medium/high |
| `assumptions` | array of strings | Things you assumed true but did not confirm |
| `not_verified` | array of strings | Things you know you did not check |
| `rollback` | array of strings | Optional. Overrides the auto-generated undo commands |

## files[]

```json
{
  "path": "src/cart/total.ts",
  "why": "Subtotal was divided by item count before the empty check, which threw on empty carts.",
  "risk": "medium",
  "notes": [
    { "line": 18, "text": "The actual fix: return early before dividing." },
    { "line": 9, "side": "old", "text": "Removed: this cache was never invalidated." }
  ]
}
```

- `path` must match the path printed by `collect`, relative to the repo root. For renames, use the new path.
- `line` is the **new-file** line number shown in the diff's right-hand column. Use `"side": "old"` with the old line number to annotate a removed line.
- `risk`: **high** = auth, money, data loss, migrations, shared core code, public API. **medium** = behaviour change in one feature. **low** = isolated, tests, docs, copy.

## flow

```json
{
  "caption": "Checkout calls the total calculator; the API now returns 400 instead of 500 for empty carts.",
  "nodes": [
    { "id": "ui",    "label": "CheckoutButton", "file": "src/ui/CheckoutButton.tsx" },
    { "id": "api",   "label": "POST /checkout", "file": "src/api/checkout.ts" },
    { "id": "total", "label": "calculateTotal()", "file": "src/cart/total.ts", "note": "Empty-cart guard added" },
    { "id": "db",    "label": "orders table", "kind": "database" },
    { "id": "test",  "label": "total.test.ts", "file": "tests/total.test.ts" }
  ],
  "edges": [
    { "from": "ui", "to": "api", "label": "fetch" },
    { "from": "api", "to": "total", "label": "calls", "changed": true },
    { "from": "api", "to": "db", "label": "insert" },
    { "from": "test", "to": "total", "label": "covers" }
  ]
}
```

- Node `status` (`added` / `changed` / `removed` / `unchanged`) is filled in automatically from git when `file` matches a changed file. Set it yourself only for nodes without a file, or to override.
- `kind` is shown under the label when there is no file (database, queue, external API, browser).
- `note` appears as a hover tooltip.
- Edge `changed: true` (or `status: "added"`) draws a bold highlighted arrow for a new or modified interaction. `status: "removed"` draws a dashed one.
- Cycles are fine. Back edges are drawn as curves underneath.
- Read the code to find real callers and callees. Include key **unchanged** neighbours, because they show what a change could affect.

## verification[]

```json
{
  "id": "unit-total",
  "kind": "automated",
  "title": "Unit tests for the total calculator",
  "why": "Covers the new empty-cart branch and the existing discount paths",
  "command": "npx vitest run tests/total.test.ts",
  "expected": "All tests pass, including 'returns 0 for empty cart'",
  "status": "passed",
  "evidence": "✓ tests/total.test.ts (6 tests) 12ms\n Test Files  1 passed (1)\n      Tests  6 passed (6)"
}
```

```json
{
  "id": "manual-ui",
  "kind": "manual",
  "title": "Empty cart shows a friendly message",
  "steps": ["Run `npm run dev`", "Open http://localhost:3000/cart with no items", "Click Checkout"],
  "expected": "Inline message 'Your cart is empty'. No error page, and no request fails in the Network tab.",
  "status": "not_run",
  "why": "Needs a browser session. Please check it by hand."
}
```

- `kind`: `automated`, `manual`, `reproduction` or `edge-case` (shown as a label).
- `status`: `passed` / `failed` / `not_run`. `passed` with empty `evidence` is downgraded to **claimed** in the report, because without output nobody can tell it ran.
- `evidence`: the real output, trimmed to what proves the result. Never invent it.
- Order the checks from the most to the least convincing.
