# Plan: Claude Plugin Colors & Dynamic Runtime Model Routing

## Changes
| ID | Request | Tier | product | design | arch | e2e | critic/challenger |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| C-01 | Claude subagent colors + quality-first dynamic runtime model routing (`eb50cde`) — **DONE** | Tier 2 | SKIP: approved plan | SKIP: no UI | SKIP: sync/prompt contracts | SKIP: no web UI | SKIP: small delta |
| C-02 | Local plugins + Google-style README diagram + Senior AI Dev Kit `portal/` — **DONE** | Tier 2 | SKIP: clear request | INVOKE: `spec.md` `## Design` (18L) | SKIP: one layer, static catalog JSON + docs | INVOKE: `PASSED` (`13/13` + 4 viewports) | SKIP: Tier 2 static UI & docs |

## Data Contract (`portal/` — C-02)
- Agent colors & default models (`model`, `antigravityModel`, `color`): extracted from real `plugins/{claude,antigravity}/*/agents/*.md` via `portal/scripts/build-catalog.mjs` -> `portal/src/data/catalog.json` (no demo data).
- Dynamic model routing bands (`Deep` / `Balanced` / `Light`): static curated ES/EN copy in `portal/src/lib/site.mjs` (`data-source: none`).

## Status
- [x] **C-01**: 19 Claude agent colors, Antigravity `context-keeper` `flash_lite`, 3 orchestrators + 3 skills dynamic routing, synced & verified (`eb50cde`).
- [x] **C-02**: `README.md` Mermaid routing diagram + color table; `portal/` catalog, WCAG AA color pills, `ModelRouting.astro`, 23/23 Vitest, 250 Astro pages, 13/13 Playwright + 4-viewport evidence (`check_evidence.py` exit `0`); `qa-tester` `DONE`; `compliance-verifier` `APPROVED`.
- [x] **Local plugins**: Antigravity updated locally (`5/5`); Claude Code updated from `origin/main` after merge.
