# Handoff — portal-plugin-page (Track 2)

- **Status**: DONE
- **Files changed**:
  - `portal/src/pages/[lang]/[type]/[slug].astro`
  - `portal/src/components/ModelRouting.astro`
  - `portal/src/lib/site.mjs`
  - `portal/firebase.json`
  - `portal/tests/unit/catalog.test.mjs`
  - `portal/tests/unit/i18n.test.mjs`
- **Interfaces**: `MODEL_ROUTING_PLUGINS`, `formatAgentModels(agent)` in `site.mjs`; `<ModelRouting lang embedded />` prop; `.links__main`/`.links__meta`/`.links__models` in `[slug].astro`.
- **Decisions**: Firebase `**` rule precedes `/_astro/**` and `/media/**` so clean URLs get `max-age=60, must-revalidate` while hashed assets stay `immutable` and media gets `max-age=86400`.
- **Verification**: `npm --prefix portal test && npm --prefix portal run build` -> exit 0 (27/27 tests, 250 pages; `senior-dev` has 10 `data-agent-color=` pills + `routing-title`).
- **Open issues**: None.
