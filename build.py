#!/usr/bin/env python3
"""Build .change-report/report.html from .change-report/data.json and template.html.

Run from anywhere inside the repo:
    python3 <skill folder>/build.py            # diffs against HEAD (uncommitted work)
    python3 <skill folder>/build.py --base main # diffs against a branch or commit

It adds each file's git diff to the data (for the side-by-side view), checks the
JSON, and writes the page. Standard library only.
"""
import json
import os
import subprocess
import sys

MAX_DIFF_LINES = 1200
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = '<script id="report" type="application/json">'


def git(root, *args):
    r = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=root,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout


def main():
    args = sys.argv[1:]
    base = "HEAD"
    if "--base" in args:
        i = args.index("--base")
        base = args[i + 1]
        del args[i:i + 2]

    root = git(os.getcwd(), "rev-parse", "--show-toplevel").strip()
    in_git = bool(root)
    root = root or os.getcwd()
    out_dir = os.path.join(root, ".change-report")
    data_path = os.path.join(out_dir, "data.json")
    if not os.path.exists(data_path):
        sys.exit(f"build.py: write {data_path} first")
    try:
        data = json.load(open(data_path, encoding="utf-8"))
    except json.JSONDecodeError as e:
        sys.exit(f"build.py: data.json is not valid JSON: {e}")

    if in_git:
        exclude = os.path.join(root, git(root, "rev-parse", "--git-path", "info/exclude").strip())
        existing = open(exclude).read() if os.path.exists(exclude) else ""
        if "/.change-report/" not in existing.splitlines():
            os.makedirs(os.path.dirname(exclude), exist_ok=True)
            with open(exclude, "a") as fh:
                fh.write(("" if existing.endswith("\n") or not existing else "\n") + "/.change-report/\n")

        for f in data.get("files", []):
            if f.get("diff"):
                continue
            path = f.get("path", "")
            diff = git(root, "diff", "--no-color", "--no-ext-diff", "-U3", base, "--", path)
            if not diff and os.path.isfile(os.path.join(root, path)):
                # untracked new file: diff it against nothing
                diff = git(root, "diff", "--no-color", "--no-ext-diff", "--no-index", "-U3", "--", os.devnull, path)
            lines = diff.splitlines()
            if len(lines) > MAX_DIFF_LINES:
                lines = lines[:MAX_DIFF_LINES] + [f"\\ diff truncated after {MAX_DIFF_LINES} lines"]
            f["diff"] = "\n".join(lines)

    html = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
    if html.count(TAG) != 1:
        sys.exit("build.py: template.html must contain the data tag exactly once")
    blob = json.dumps(data, ensure_ascii=False, indent=1).replace("<", "\\u003c")
    start = html.index(TAG) + len(TAG)
    end = html.index("</script>", start)
    out = os.path.join(out_dir, "report.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html[:start] + "\n" + blob + "\n" + html[end:])
    missing = [f.get("path") for f in data.get("files", []) if not f.get("diff")]
    print("report:", "file://" + os.path.abspath(out).replace(" ", "%20"))
    if missing:
        print("no diff found for:", ", ".join(missing))


if __name__ == "__main__":
    main()
