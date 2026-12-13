#!/usr/bin/env python3
"""
change-report: turn an AI agent's code changes into a visual, verifiable report.

Facts (what changed) come from git. Claims (why it changed, how to verify it)
come from the agent's narrative.json. The report puts them side by side so a
human can see exactly where the codebase changed and whether every change is
explained and verified.

Subcommands
  start    Snapshot the working tree as the baseline (run BEFORE editing).
  collect  Diff the baseline against the current working tree -> changes.json
  build    Merge changes.json + narrative.json -> report.html + report.md
  clean    Remove the baseline ref and the .change-report folder

Standard library only. Python 3.8+. Requires git.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

STATE_DIR = ".change-report"
BASE_REF = "refs/change-report/base"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL_DIR / "assets" / "report_template.html"

MAX_LINES_PER_FILE = 1500
MAX_FINDINGS_PER_FILE = 40

# --------------------------------------------------------------------------- git


def die(msg):
    print(f"change-report: {msg}", file=sys.stderr)
    sys.exit(1)


def git(args, cwd, env=None, check=True):
    r = subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=str(cwd), env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    if check and r.returncode != 0:
        die(f"git {' '.join(args)} failed:\n{r.stderr.strip()}")
    return r.stdout


def repo_root(start):
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(start),
                       capture_output=True, text=True)
    if r.returncode != 0:
        die("not inside a git repository.\n"
            "  Fix: run `git init && git add -A && git commit -m baseline` before the AI edits code,\n"
            "  so there is something to compare against.")
    return Path(r.stdout.strip())


def has_ref(root, ref):
    return subprocess.run(["git", "rev-parse", "--verify", "--quiet", ref],
                          cwd=str(root), capture_output=True).returncode == 0


def ensure_state_dir(root):
    d = root / STATE_DIR
    d.mkdir(exist_ok=True)
    # Keep reports out of commits without touching the user's .gitignore.
    exclude = Path(git(["rev-parse", "--git-path", "info/exclude"], root).strip())
    if not exclude.is_absolute():
        exclude = root / exclude
    exclude.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude.read_text() if exclude.exists() else ""
    if f"/{STATE_DIR}/" not in existing.split("\n"):
        with open(exclude, "a") as f:
            f.write(("" if existing.endswith("\n") or not existing else "\n") + f"/{STATE_DIR}/\n")
    return d


def snapshot_tree(root):
    """Tree object of the working directory (tracked + untracked, honouring
    .gitignore) built with a throwaway index, so the user's real index is untouched."""
    with tempfile.TemporaryDirectory() as td:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(td, "index"))
        if has_ref(root, "HEAD"):
            git(["read-tree", "HEAD"], root, env)
        git(["add", "-A", "--", "."], root, env)
        return git(["write-tree"], root, env).strip()


def tree_of(root, ref):
    if ref == EMPTY_TREE:
        return EMPTY_TREE
    return git(["rev-parse", f"{ref}^{{tree}}"], root).strip()


def load_state(root):
    p = root / STATE_DIR / "state.json"
    return json.loads(p.read_text()) if p.exists() else {}


# ------------------------------------------------------------------ classifying

LANG = {
    ".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript",
    ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".go": "Go",
    ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".swift": "Swift", ".rb": "Ruby",
    ".php": "PHP", ".cs": "C#", ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++",
    ".css": "CSS", ".scss": "SCSS", ".html": "HTML", ".vue": "Vue", ".svelte": "Svelte",
    ".sql": "SQL", ".md": "Markdown", ".json": "JSON", ".yml": "YAML", ".yaml": "YAML",
    ".toml": "TOML", ".sh": "Shell", ".dart": "Dart", ".ex": "Elixir", ".exs": "Elixir",
    ".scala": "Scala", ".m": "Objective-C", ".prisma": "Prisma", ".graphql": "GraphQL",
}
LOCKFILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock",
    "go.sum", "Gemfile.lock", "composer.lock", "Pipfile.lock", "uv.lock", "bun.lockb",
    "Podfile.lock", "pubspec.lock", "mix.lock",
}
MANIFESTS = {
    "package.json", "requirements.txt", "pyproject.toml", "go.mod", "Cargo.toml",
    "Gemfile", "composer.json", "Pipfile", "pom.xml", "build.gradle", "build.gradle.kts",
    "pubspec.yaml", "Podfile", "mix.exs", "setup.py", "setup.cfg",
}
ASSET_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".woff", ".woff2",
             ".ttf", ".otf", ".mp4", ".mp3", ".pdf"}


def categorize(path):
    p = path.lower()
    base = os.path.basename(path)
    ext = os.path.splitext(p)[1]
    if base in LOCKFILES:
        return "lockfile"
    if re.search(r"(^|/)(tests?|__tests__|spec|specs|e2e|cypress|playwright)(/|$)", p) \
            or re.search(r"\.(test|spec|e2e)\.\w+$", p) or base.startswith("test_") \
            or re.search(r"_test\.(go|py|rb|exs?)$", p) or re.search(r"^tests?\.\w+$", base.lower()):
        return "test"
    if p.startswith(".github/workflows") or base in (".gitlab-ci.yml", "Jenkinsfile", "azure-pipelines.yml") \
            or p.startswith(".circleci/"):
        return "ci"
    if re.search(r"(^|/)migrations?(/|$)", p) or "/migrate/" in p:
        return "migration"
    if ext in ASSET_EXT:
        return "asset"
    if ext in (".md", ".rst", ".adoc", ".txt") or p.startswith("docs/") or base.lower() in ("license", "changelog"):
        return "docs"
    if base in MANIFESTS or base.startswith(".env") or base.startswith("Dockerfile") \
            or base.startswith("docker-compose") or re.search(r"\.config\.(js|ts|mjs|cjs)$", base) \
            or base in ("tsconfig.json", "Makefile", ".eslintrc", ".prettierrc", "settings.py") \
            or ext in (".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".tf", ".tfvars"):
        return "config"
    return "source"


SENSITIVE = [
    (r"auth|login|logout|session|oauth|jwt|password|passwd|permission|rbac|acl|guard|middleware",
     "Touches authentication / authorization"),
    (r"payment|billing|stripe|paypal|checkout|invoice|subscription|refund|price|wallet",
     "Touches payments / money"),
    (r"(^|/)migrations?(/|$)|\.sql$", "Database migration or SQL: hard to undo on real data"),
    (r"schema|prisma|models?\.py$|entity|entities", "Data model / schema"),
    (r"(^|/)\.env", "Environment / secrets file"),
    (r"crypto|encrypt|decrypt|hash|security|csrf|cors|sanitiz|xss", "Security-sensitive code"),
    (r"dockerfile|docker-compose|terraform|\.tf$|k8s|kubernetes|helm|nginx|deploy",
     "Infrastructure / deployment"),
    (r"^\.github/workflows|\.gitlab-ci|jenkinsfile|\.circleci", "CI/CD pipeline"),
    (r"cron|queue|worker|job|scheduler", "Background jobs / scheduling"),
    (r"cache|redis", "Caching layer"),
]

LINE_CHECKS = [
    ("debug", "Possible leftover debug output",
     re.compile(r"\bconsole\.(log|debug|trace)\(|\bdebugger\b|\bvar_dump\(|\bdd\(|System\.out\.println|\bbinding\.pry\b|\bbreakpoint\(\)|\bpdb\.set_trace")),
    ("todo", "TODO / FIXME left in code", re.compile(r"\b(TODO|FIXME|HACK|XXX)\b")),
    ("skip-test", "Focused or skipped test (other tests may silently not run)",
     re.compile(r"\b(it|test|describe)\.(only|skip)\(|\bx(it|describe|test)\(|\bf(it|describe)\(|@pytest\.mark\.skip|@Disabled|@Ignore\b|\bt\.Skip\(")),
    ("suppress", "Type / lint check suppressed",
     re.compile(r"@ts-ignore|@ts-nocheck|@ts-expect-error|eslint-disable|#\s*type:\s*ignore|#\s*noqa|@SuppressWarnings|//\s*nolint|#\[allow\(")),
    ("any", "Uses `any`, which turns off type checking",
     re.compile(r"(:\s*any\b|\bas any\b|<any>)")),
    ("secret", "Possible hardcoded secret",
     re.compile(r"(?i)(api[_-]?key|secret|password|passwd|token|private[_-]?key)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]|AKIA[0-9A-Z]{16}|\bsk-[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY")),
    ("conflict", "Merge conflict marker", re.compile(r"^(<{7}|>{7})( |$)|^={7}$")),
    ("swallow", "Error swallowed silently",
     re.compile(r"catch\s*(\([^)]*\))?\s*\{\s*\}|except(\s+\w+(\s+as\s+\w+)?)?\s*:\s*pass\b|_ = err\b")),
    ("disable-verify", "TLS / security verification disabled",
     re.compile(r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false|InsecureSkipVerify\s*:\s*true|NODE_TLS_REJECT_UNAUTHORIZED")),
]


def scan_file(f):
    findings = []
    if f["category"] in ("lockfile", "asset", "docs") or f["binary"]:
        return findings
    ts = f["path"].endswith((".ts", ".tsx"))
    for h in f["hunks"]:
        for kind, old_no, new_no, text in h["lines"]:
            if kind != "+":
                continue
            for key, label, rx in LINE_CHECKS:
                if key == "any" and not ts:
                    continue
                if key == "skip-test" and f["category"] != "test":
                    continue
                if rx.search(text):
                    findings.append({"line": new_no, "kind": key, "label": label,
                                     "text": text.strip()[:160]})
            if len(findings) >= MAX_FINDINGS_PER_FILE:
                return findings
    return findings


# --------------------------------------------------------------------- diffing


def unq(p):
    p = p.strip()
    if len(p) >= 2 and p[0] == '"' and p[-1] == '"':
        try:
            return p[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape") \
                .encode("latin-1").decode("utf-8")
        except Exception:
            return p[1:-1]
    return p


def parse_patch(patch):
    files, cur, hunk = [], None, None
    o = n = 0
    for line in patch.split("\n"):
        if line.startswith("diff --git "):
            cur = {"path": None, "old_path": None, "status": "modified", "binary": False,
                   "hunks": [], "additions": 0, "deletions": 0}
            files.append(cur)
            hunk = None
            m = re.match(r'diff --git "?a/(.*?)"? "?b/(.*?)"?$', line)
            if m:
                cur["old_path"], cur["path"] = m.group(1), m.group(2)
            continue
        if cur is None:
            continue
        if line.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@ ?(.*)", line)
            if m:
                o, n = int(m.group(1)), int(m.group(2))
                hunk = {"old_start": o, "new_start": n, "header": m.group(3).strip(), "lines": []}
                cur["hunks"].append(hunk)
            continue
        if hunk is None:
            if line.startswith("new file mode"):
                cur["status"] = "added"
            elif line.startswith("deleted file mode"):
                cur["status"] = "deleted"
            elif line.startswith("rename from "):
                cur["old_path"], cur["status"] = unq(line[12:]), "renamed"
            elif line.startswith("rename to "):
                cur["path"] = unq(line[10:])
            elif line.startswith("Binary files") or line.startswith("GIT binary patch"):
                cur["binary"] = True
            elif line.startswith("--- ") and line[4:].strip() != "/dev/null":
                cur["old_path"] = unq(line[4:])[2:] if unq(line[4:]).startswith("a/") else unq(line[4:])
            elif line.startswith("+++ ") and line[4:].strip() != "/dev/null":
                cur["path"] = unq(line[4:])[2:] if unq(line[4:]).startswith("b/") else unq(line[4:])
            continue
        if line.startswith("+"):
            hunk["lines"].append(["+", None, n, line[1:]]); n += 1; cur["additions"] += 1
        elif line.startswith("-"):
            hunk["lines"].append(["-", o, None, line[1:]]); o += 1; cur["deletions"] += 1
        elif line.startswith(" "):
            hunk["lines"].append([" ", o, n, line[1:]]); o += 1; n += 1
    for f in files:
        if f["status"] == "deleted":
            f["path"] = f["old_path"]
        if f["status"] not in ("renamed",):
            f["old_path"] = f["old_path"] if f["old_path"] != f["path"] else None
    return files


def collect(root, base=None, to=None):
    state = load_state(root)
    if base:
        base_ref, base_label = base, base
    elif has_ref(root, BASE_REF):
        base_ref = git(["rev-parse", BASE_REF], root).strip()
        base_label = f"snapshot taken {state.get('created', '?')} (change-report start)"
    elif has_ref(root, "HEAD"):
        base_ref = git(["rev-parse", "HEAD"], root).strip()
        base_label = "HEAD (last commit). No `start` snapshot, so uncommitted changes made before the AI started are included."
    else:
        base_ref, base_label = EMPTY_TREE, "empty repository"
    base_tree = tree_of(root, base_ref)
    if to:
        cur_tree, cur_label = tree_of(root, to), to
    else:
        cur_tree, cur_label = snapshot_tree(root), "working tree (including uncommitted and untracked files)"

    patch = git(["diff", "--no-color", "--no-ext-diff", "-M", "-U3", base_tree, cur_tree], root)
    files = parse_patch(patch)
    for f in files:
        f["category"] = categorize(f["path"])
        f["language"] = LANG.get(os.path.splitext(f["path"])[1].lower(), "")
        f["functions"] = sorted({h["header"] for h in f["hunks"] if h["header"]})[:12]
        f["sensitive"] = [] if f["category"] in ("test", "docs", "asset") else \
            sorted({label for rx, label in SENSITIVE if re.search(rx, f["path"], re.I)})
        if f["category"] == "lockfile":
            f["sensitive"].append("Dependency versions changed")
            f["collapsed"] = "Lockfile: contents hidden. Check that the manifest change explains it."
            f["hunks"] = []
        if os.path.basename(f["path"]) in MANIFESTS:
            f["sensitive"].append("Dependency / build manifest changed")
        f["findings"] = scan_file(f)
        total = sum(len(h["lines"]) for h in f["hunks"])
        if total > MAX_LINES_PER_FILE:
            kept, budget = [], MAX_LINES_PER_FILE
            for h in f["hunks"]:
                if budget <= 0:
                    break
                h["lines"] = h["lines"][:budget]
                budget -= len(h["lines"])
                kept.append(h)
            f["hunks"] = kept
            f["truncated"] = total - MAX_LINES_PER_FILE

    warnings = []
    src = [f for f in files if f["category"] == "source" and f["status"] != "deleted"]
    tests = [f for f in files if f["category"] == "test"]
    if src and not tests:
        warnings.append({"level": "medium", "text": f"{len(src)} source file(s) changed but no test files were added or updated."})
    for f in files:
        if f["deletions"] >= 150:
            warnings.append({"level": "medium", "text": f"Large deletion: {f['path']} lost {f['deletions']} lines. Make sure nothing needed was removed."})
        if f["binary"]:
            warnings.append({"level": "low", "text": f"Binary file changed: {f['path']} (not shown as a diff)."})
        if f["status"] == "deleted" and f["category"] == "test":
            warnings.append({"level": "high", "text": f"A test file was deleted: {f['path']}. Deleting tests can hide failures."})
    if len(files) > 30:
        warnings.append({"level": "medium", "text": f"Large change set ({len(files)} files). Consider reviewing in stages."})
    kinds = {}
    for f in files:
        for x in f["findings"]:
            kinds.setdefault(x["kind"], []).append(f["path"])
    for k, paths in kinds.items():
        label = next(l for key, l, _ in LINE_CHECKS if key == k)
        lvl = "high" if k in ("secret", "conflict", "disable-verify", "skip-test") else "low"
        warnings.append({"level": lvl, "text": f"{label}: {len(paths)} spot(s) in {', '.join(sorted(set(paths))[:4])}"})

    head = git(["rev-parse", "--short", "HEAD"], root, check=False).strip() if has_ref(root, "HEAD") else ""
    branch = git(["rev-parse", "--abbrev-ref", "HEAD"], root, check=False).strip() if head else ""
    return {
        "generated": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "repo": root.name,
        "branch": branch,
        "head": head,
        "base_ref": base_ref,
        "base_label": base_label,
        "current_label": cur_label,
        "committed_range": bool(to),
        "files": files,
        "totals": {
            "files": len(files),
            "additions": sum(f["additions"] for f in files),
            "deletions": sum(f["deletions"] for f in files),
        },
        "warnings": warnings,
    }


def print_summary(facts, out_path):
    t = facts["totals"]
    print(f"change-report: {t['files']} file(s) changed (+{t['additions']} -{t['deletions']})")
    print(f"  base:    {facts['base_label']}")
    print(f"  current: {facts['current_label']}")
    code = {"added": "A", "modified": "M", "deleted": "D", "renamed": "R"}
    w = max([len(f["path"]) for f in facts["files"]] + [10])
    for f in facts["files"]:
        flags = "; ".join(f["sensitive"])
        extra = f"  ! {flags}" if flags else ""
        if f["findings"]:
            extra += f"  ({len(f['findings'])} automated finding(s))"
        print(f"  {code.get(f['status'], '?')}  {f['path']:<{w}}  +{f['additions']:<4} -{f['deletions']:<4} [{f['category']}]{extra}")
    if facts["warnings"]:
        print("Warnings:")
        for x in facts["warnings"]:
            print(f"  [{x['level']}] {x['text']}")
    print(f"Wrote {out_path}")


# ----------------------------------------------------------------- narrative


def rollback_commands(facts):
    if facts["committed_range"]:
        return [f"git revert --no-commit {facts['base_ref']}..HEAD   # undo the commits, then review and commit"]
    src = facts["base_ref"]
    restore, remove = [], []
    for f in facts["files"]:
        if f["status"] == "added":
            remove.append(f["path"])
        elif f["status"] == "renamed":
            remove.append(f["path"]); restore.append(f["old_path"])
        else:
            restore.append(f["path"])
    cmds = []
    if restore and src != EMPTY_TREE:
        cmds.append("git restore --source=" + src[:12] + " --worktree -- " + " ".join(shlex.quote(p) for p in restore))
    if remove:
        cmds.append("rm -f -- " + " ".join(shlex.quote(p) for p in remove))
    return cmds


def norm(p):
    return (p or "").strip().lstrip("./").replace("\\", "/")


def merge(facts, narrative):
    changed = {f["path"]: f for f in facts["files"]}
    for f in facts["files"]:
        if f.get("old_path"):
            changed.setdefault(f["old_path"], f)
    explained, claimed_unchanged = set(), []
    for nf in narrative.get("files", []):
        p = norm(nf.get("path"))
        nf["path"] = p
        if p in changed:
            explained.add(changed[p]["path"])
        else:
            claimed_unchanged.append(p)
    unexplained = [f["path"] for f in facts["files"] if f["path"] not in explained]

    flow = narrative.get("flow") or {}
    for node in flow.get("nodes", []):
        fp = norm(node.get("file"))
        if fp:
            node["file"] = fp
        if not node.get("status"):
            if fp in changed:
                node["status"] = "added" if changed[fp]["status"] == "added" else \
                    ("removed" if changed[fp]["status"] == "deleted" else "changed")
            else:
                node["status"] = "unchanged"

    issues = []
    for v in narrative.get("verification", []):
        st = (v.get("status") or "not_run").lower()
        v["status"] = st
        if st == "passed" and not (v.get("evidence") or "").strip():
            issues.append(f"Check '{v.get('title')}' is marked passed but has no evidence; shown as 'claimed'.")
            v["status"] = "claimed"
    if not narrative.get("verification"):
        issues.append("No verification steps were provided.")
    if unexplained:
        issues.append(f"{len(unexplained)} changed file(s) have no explanation: {', '.join(unexplained[:6])}")
    if claimed_unchanged:
        issues.append(f"Narrative mentions file(s) that did not change: {', '.join(claimed_unchanged[:6])}")

    risk_rank = {"high": 0, "medium": 1, "low": 2}
    nmap = {norm(nf["path"]): nf for nf in narrative.get("files", [])}

    def order_key(f):
        r = (nmap.get(f["path"]) or {}).get("risk") or ("medium" if f["sensitive"] else "low")
        return (risk_rank.get(r, 1), -(f["additions"] + f["deletions"]))
    review_order = [f["path"] for f in sorted(
        [f for f in facts["files"] if f["category"] not in ("lockfile", "asset")], key=order_key)]

    return {
        "explained": sorted(explained),
        "unexplained": unexplained,
        "claimed_unchanged": claimed_unchanged,
        "issues": issues,
        "review_order": review_order,
        "rollback": narrative.get("rollback") or rollback_commands(facts),
    }


# ------------------------------------------------------------------ markdown


def mermaid_label(s):
    return (s or "").replace('"', "#quot;").replace("\n", " ")


def to_markdown(facts, narrative, trust):
    L = []
    t = facts["totals"]
    L.append(f"# {narrative.get('title') or 'Change report'}")
    if narrative.get("task"):
        L.append(f"\n> **Task:** {narrative['task']}")
    L.append(f"\n**{t['files']} files changed** (+{t['additions']} / -{t['deletions']}) · base: {facts['base_label']}")
    for key, label in (("summary", "Summary"), ("root_cause", "Root cause"), ("approach", "Approach")):
        if narrative.get(key):
            L.append(f"\n**{label}:** {narrative[key]}")
    ba = narrative.get("before_after") or []
    if ba:
        L.append("\n## Before → After\n\n| Scenario | Before | After |\n|---|---|---|")
        for r in ba:
            L.append(f"| {r.get('aspect','')} | {r.get('before','')} | {r.get('after','')} |")
    nmap = {nf["path"]: nf for nf in narrative.get("files", [])}
    L.append("\n## What changed\n\n| File | Change | +/- | Why |\n|---|---|---|---|")
    for f in facts["files"]:
        why = ((nmap.get(f["path"]) or {}).get("why") or "⚠️ *not explained*").replace("|", "\\|")
        L.append(f"| `{f['path']}` | {f['status']} | +{f['additions']}/-{f['deletions']} | {why} |")
    flow = narrative.get("flow") or {}
    if flow.get("nodes"):
        L.append("\n## How the pieces connect\n\n```mermaid\nflowchart LR")
        ids = {}
        for i, nd in enumerate(flow["nodes"]):
            ids[nd["id"]] = f"n{i}"
            L.append(f'  n{i}["{mermaid_label(nd.get("label") or nd["id"])}"]:::{nd.get("status","unchanged")}')
        for e in flow.get("edges", []):
            if e.get("from") in ids and e.get("to") in ids:
                lab = f'|"{mermaid_label(e["label"])}"|' if e.get("label") else ""
                L.append(f"  {ids[e['from']]} -->{lab} {ids[e['to']]}")
        L.append("  classDef changed fill:#fde68a,stroke:#b45309\n  classDef added fill:#bbf7d0,stroke:#15803d\n"
                 "  classDef removed fill:#fecaca,stroke:#b91c1c\n  classDef unchanged fill:#f1f5f9,stroke:#94a3b8\n```")
    ver = narrative.get("verification") or []
    if ver:
        L.append("\n## How to verify")
        for v in ver:
            box = "x" if v["status"] == "passed" else " "
            line = f"- [{box}] **{v.get('title','')}** ({v.get('kind','manual')}, {v['status'].replace('_',' ')})"
            if v.get("command"):
                line += f"\n  `{v['command']}`"
            if v.get("steps"):
                line += "".join(f"\n  {i+1}. {s}" for i, s in enumerate(v["steps"]))
            if v.get("expected"):
                line += f"\n  Expected: {v['expected']}"
            L.append(line)
    risks = narrative.get("risks") or []
    if risks or facts["warnings"]:
        L.append("\n## Risks & warnings")
        for r in risks:
            L.append(f"- **{r.get('level','?')}**: {r.get('text','')}" + (f" (mitigation: {r['mitigation']})" if r.get("mitigation") else ""))
        for w in facts["warnings"]:
            L.append(f"- _auto_ **{w['level']}**: {w['text']}")
    for key, label in (("not_verified", "Not verified"), ("assumptions", "Assumptions")):
        if narrative.get(key):
            L.append(f"\n## {label}\n" + "\n".join(f"- {x}" for x in narrative[key]))
    if trust["rollback"]:
        L.append("\n## Rollback\n\n```bash\n" + "\n".join(trust["rollback"]) + "\n```")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ commands


def cmd_start(args):
    root = repo_root(args.repo)
    d = ensure_state_dir(root)
    tree = snapshot_tree(root)
    env = dict(os.environ, GIT_AUTHOR_NAME="change-report", GIT_AUTHOR_EMAIL="change-report@localhost",
               GIT_COMMITTER_NAME="change-report", GIT_COMMITTER_EMAIL="change-report@localhost")
    parent = ["-p", "HEAD"] if has_ref(root, "HEAD") else []
    commit = subprocess.run(["git", "commit-tree", tree, *parent, "-m", "change-report baseline"],
                            cwd=str(root), env=env, capture_output=True, text=True)
    if commit.returncode != 0:
        die(commit.stderr.strip())
    sha = commit.stdout.strip()
    git(["update-ref", BASE_REF, sha], root)
    state = {"base": sha, "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "task": args.task or ""}
    (d / "state.json").write_text(json.dumps(state, indent=2))
    print(f"change-report: baseline snapshot {sha[:12]} saved (your branch, index and files are untouched).")
    print("Edits made from now on will be the ones shown in the report.")


def cmd_collect(args):
    root = repo_root(args.repo)
    d = ensure_state_dir(root)
    facts = collect(root, args.base, args.to)
    out = d / "changes.json"
    out.write_text(json.dumps(facts, indent=1))
    print_summary(facts, out)
    if not (d / "narrative.json").exists():
        print(f"Next: write {d / 'narrative.json'} (schema: {SKILL_DIR / 'references' / 'narrative-schema.md'}), then run `build`.")


def cmd_build(args):
    root = repo_root(args.repo)
    d = ensure_state_dir(root)
    npath = Path(args.narrative) if args.narrative else d / "narrative.json"
    if not npath.exists():
        die(f"narrative not found at {npath}. Write it first (see references/narrative-schema.md).")
    try:
        narrative = json.loads(npath.read_text())
    except json.JSONDecodeError as e:
        die(f"{npath} is not valid JSON: {e}")
    facts = collect(root, args.base, args.to)  # always fresh: the report must match the code right now
    (d / "changes.json").write_text(json.dumps(facts, indent=1))
    trust = merge(facts, narrative)
    data = {"facts": facts, "narrative": narrative, "trust": trust,
            "id": hashlib.sha1((facts["generated"] + facts["base_ref"]).encode()).hexdigest()[:10]}
    html = TEMPLATE.read_text(encoding="utf-8")
    payload = json.dumps(data).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = html.replace("/*__REPORT_DATA__*/null", payload)
    out = Path(args.out) if args.out else d / "report.html"
    out.write_text(html, encoding="utf-8")
    md = d / "report.md"
    md.write_text(to_markdown(facts, narrative, trust), encoding="utf-8")
    t = facts["totals"]
    vs = narrative.get("verification") or []
    counts = {s: sum(1 for v in vs if v["status"] == s) for s in ("passed", "failed", "not_run", "claimed")}
    print(f"change-report: {t['files']} files, +{t['additions']} -{t['deletions']} | checks: "
          f"{counts['passed']} passed, {counts['failed']} failed, {counts['not_run']} not run, {counts['claimed']} claimed without evidence")
    for i in trust["issues"]:
        print(f"  ! {i}")
    print(f"Report:   {out.resolve().as_uri()}")
    print(f"Markdown: {md}  (paste into a PR description)")
    if args.open:
        webbrowser.open(out.resolve().as_uri())


def cmd_clean(args):
    root = repo_root(args.repo)
    if has_ref(root, BASE_REF):
        git(["update-ref", "-d", BASE_REF], root)
    d = root / STATE_DIR
    if d.exists() and not args.keep_reports:
        import shutil
        shutil.rmtree(d)
    print("change-report: baseline removed" + ("" if args.keep_reports else " and .change-report/ deleted") + ".")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="path inside the git repository (default: cwd)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start", help="snapshot the baseline before editing")
    s.add_argument("--task", help="what the AI was asked to do")
    s.set_defaults(fn=cmd_start)
    for name, fn, hlp in (("collect", cmd_collect, "diff baseline vs now -> changes.json"),
                          ("build", cmd_build, "build report.html + report.md")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("--base", help="compare against this git ref instead of the snapshot/HEAD (e.g. main)")
        p.add_argument("--to", help="compare to this ref instead of the working tree (for committed work)")
        if name == "build":
            p.add_argument("--narrative", help="path to narrative.json (default .change-report/narrative.json)")
            p.add_argument("--out", help="output HTML path")
            p.add_argument("--open", action="store_true", help="open the report in the default browser")
        p.set_defaults(fn=fn)
    c = sub.add_parser("clean", help="remove baseline and reports")
    c.add_argument("--keep-reports", action="store_true")
    c.set_defaults(fn=cmd_clean)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
