#!/usr/bin/env python3
"""PreToolUse guard: keep secrets out of the context and block destructive shell commands.

Exit 2 = block the tool call; stderr is shown to Claude as the reason.
"""
import json
import re
import sys

try:
    event = json.load(sys.stdin)
except Exception:
    sys.exit(0)

tool = event.get("tool_name", "")
inp = event.get("tool_input", {}) or {}

# Real secret files (allow *.env.example / .env.sample)
SECRET = re.compile(r"(^|[/\s'\"=])\.env(\.local|\.production|\.development)?(?![\w.-])")


def block(reason: str) -> None:
    print(f"Blocked by .claude/hooks/guard.py: {reason}", file=sys.stderr)
    sys.exit(2)


if tool in ("Read", "Edit", "Write", "MultiEdit"):
    path = inp.get("file_path", "") or ""
    if SECRET.search(path):
        block("secret file (.env*). Reference variable NAMES only; document new vars in .env.example.")

if tool == "Grep":
    path = (inp.get("path") or "") + " " + (inp.get("glob") or "")
    if SECRET.search(path):
        block("grep on secret file (.env*).")

if tool == "Bash":
    cmd = inp.get("command", "") or ""
    if SECRET.search(cmd) and not re.search(r"\.env\.example", cmd):
        if re.search(r"\b(cat|less|more|head|tail|grep|rg|sed|awk|cp|mv|source|echo|printenv|env|xxd|open)\b", cmd):
            block("shell access to a secret file (.env*). Never print secrets.")
    if re.search(r"\b(printenv|env)\b\s*($|\|)", cmd):
        block("dumping the environment would expose API keys.")
    if re.search(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f|\brm\s+-[a-zA-Z]*f[a-zA-Z]*r", cmd):
        block("recursive force delete. Ask the user first.")
    if re.search(r"git\s+push\s+.*(--force|-f\b)|git\s+reset\s+--hard|git\s+clean\s+-[a-z]*f", cmd):
        block("destructive git command. Ask the user first.")

sys.exit(0)
