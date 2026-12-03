---
name: verify
description: Run the full verification suite (backend compile/lint/pytest, frontend lint/typecheck/build) plus an independent review, and summarize evidence. Use before declaring any task done.
---

1. Delegate to the `verifier` subagent (checks + evidence table).
2. In parallel delegate to the `code-reviewer` subagent (review of the current diff).
3. Fix every BLOCKER/MAJOR finding and every FAIL, then re-run the failing checks.
4. Report to the user: what changed, check table, open manual checks (e.g. inbox), remaining risks.
