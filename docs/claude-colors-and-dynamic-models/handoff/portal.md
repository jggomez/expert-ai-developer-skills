# Handoff: Track B2 (`portal/`) — C-02

- **Status**: DONE
- **Files changed**: `portal/scripts/build-catalog.mjs`, `portal/src/data/catalog.json`, `portal/src/lib/site.mjs`, `portal/src/styles/global.css`, `portal/src/components/Catalog.astro`, `portal/src/components/ModelRouting.astro` (new), `portal/src/pages/[lang]/index.astro`, `portal/src/pages/[lang]/[type]/[slug].astro`, `portal/src/i18n/{es,en}.json`, `portal/tests/unit/{catalog,i18n}.test.mjs`.
- **Catalog fields**: Every `type: "agent"` item now exposes `color` (Claude frontmatter), `model` (Claude default), and `antigravityModel` (Antigravity default).
- **Exports & UI**: `MODEL_ROUTING`, `AGENT_COLOR_LABELS`, `agentColorLabel()` in `site.mjs`; 8 WCAG AA `[data-agent-color]` token pairs + `.agent-color` pill in `global.css`; `<ModelRouting lang={lang} />` rendered on `/[lang]/index.astro` between `<Pipeline />` and `.inside`; color pills on `Catalog.astro` agent rows; Claude/Antigravity model rows + Color pill in `[slug].astro` `.side__facts`.
- **Decisions**: Localized color names (`AGENT_COLOR_LABELS`) paired with `8px` `aria-hidden="true"` dot and indexed in catalog search haystack; omitted Color row if `color` is unset.
- **Verification**: `npm --prefix portal test && npm --prefix portal run build` -> `exit 0` (23/23 Vitest tests passed; 250 Astro pages built).
- **Open issues**: None. Ready for `qa-tester` and `e2e-blackbox-tester` (`375/768/1280/1920px` visual check).
