---
name: ship-check
description: Production readiness audit for deploying frontend (Vercel) and backend (Railway) – env vars, CORS, storage, e-mail, domains, GDPR, abuse/cost protection. Use before a deployment or when planning hosting.
disable-model-invocation: true
argument-hint: [optional focus, e.g. "backend" or "dns"]
---

Delegate to the `deployment-architect` subagent with focus: $ARGUMENTS

Then produce `docs/DEPLOYMENT_PLAN.md` (create it if missing) with:
1. Readiness checklist (status ✅/⚠️/❌ per item with file reference)
2. Required code/config changes (each as a small, separately testable task)
3. Step-by-step runbook (owner Claude vs. human, exact steps, expected result, rollback)
4. Env var matrix: variable | backend/frontend | local value source | production value | secret?
5. Sources (official docs URLs)
