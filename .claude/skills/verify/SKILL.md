---
name: verify
description: Build, run, and drive the inventory-management app (FastAPI :8001 + Vite :3000) to verify a change at its surface.
---

# Verify (project recipe)

## Launch
```bash
# Backend (uv may be missing; a .venv exists)
cd server && (uv run python main.py || .venv/bin/python main.py)   # http://localhost:8001

# Frontend (esbuild native binary may be blocked; package.json overrides it with esbuild-wasm)
cd client && npm install && npm run dev                            # http://localhost:3000
```
Check: `curl localhost:8001/api/inventory | head -c 200` and `curl -o /dev/null -w "%{http_code}" localhost:3000`.
Sandboxed shells cannot reach localhost — run curl with the sandbox disabled.

## Drive
- API: `curl` the changed route (POST with `-H 'content-type: application/json'`), probe 422/405.
- UI: Playwright MCP (`mcp__playwright__browser_*`) against `http://localhost:3000/<route>`.
  - Prefer `browser_evaluate` that returns a small JSON object; `/orders` renders 250 rows and
    the full accessibility snapshot exceeds the tool output limit (result is still saved to a file,
    read its head). Screenshots time out on `/orders`.
  - Sliders: set `input.value` then dispatch `new Event('input', {bubbles:true})`.
- Delete the `.playwright-mcp/` dir Playwright creates in the repo root before committing.

## Flows worth driving
- `/restocking`: slider 0 → empty state + disabled button; 150000 → all shortfall rows; Place Order → success banner.
- `/orders`: "Submitted Orders" card lists RST-* orders with lead time + purple badge; none in "All Orders".
- Filter bar (Time Period / Location / Category / Status) re-fetches `/api/orders`, `/api/inventory`, `/api/dashboard/summary`.

## Gotchas
- Pre-existing console 404 from `/api/tasks` on every page (dangling api client method) — not a regression.
- Restocking orders are in-memory only; restarting the backend clears them.
