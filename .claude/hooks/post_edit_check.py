#!/usr/bin/env python3
"""PostToolUse: fast feedback after a file edit.

- *.py  -> syntax check (py_compile) + ruff (if installed)
- *.ts/tsx -> eslint on that single file (if frontend deps installed)
Exit 2 shows stderr to Claude so it can fix the problem right away (the edit itself is kept).
"""
import json
import os
import shutil
import subprocess
import sys

try:
    event = json.load(sys.stdin)
except Exception:
    sys.exit(0)

path = (event.get("tool_input") or {}).get("file_path", "") or ""
root = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())
if not path or not os.path.isfile(path):
    sys.exit(0)

problems = []

if path.endswith(".py"):
    r = subprocess.run([sys.executable, "-m", "py_compile", path], capture_output=True, text=True)
    if r.returncode != 0:
        problems.append(r.stderr.strip())
    elif shutil.which("ruff"):
        r = subprocess.run(["ruff", "check", "--quiet", path], capture_output=True, text=True)
        if r.returncode != 0:
            problems.append(r.stdout.strip() or r.stderr.strip())

elif path.endswith((".ts", ".tsx")) and "/frontend/" in path:
    fe = os.path.join(root, "frontend")
    eslint = os.path.join(fe, "node_modules", ".bin", "eslint")
    if os.path.exists(eslint):
        r = subprocess.run([eslint, "--quiet", path], cwd=fe, capture_output=True, text=True)
        if r.returncode != 0:
            problems.append(r.stdout.strip() or r.stderr.strip())

if problems:
    print(f"Checks failed for {path}:\n" + "\n".join(problems), file=sys.stderr)
    sys.exit(2)
sys.exit(0)
