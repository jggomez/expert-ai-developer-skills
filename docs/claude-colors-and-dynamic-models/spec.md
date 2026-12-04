## Product

## Design

### C-02 Delta: Agent Color Badges & Dynamic Model Routing
- **Base System**: Extends [portal/src/styles/global.css](../../portal/src/styles/global.css) (`--bg`, `--surface`, `--ink-strong`, `--muted`, `--line`, `--r-sm`/`--r-lg`, `--font`, `--mono`); root `DESIGN.md` omitted.
- **Agent Color Tokens (`[data-agent-color]`)**: 8 WCAG AA (`>= 5.2:1`) ink/tint pairs (`--ac-fg`, `--ac-bg`, border `1px solid color-mix(in srgb, var(--ac-fg) 24%, transparent)`):
  - `purple`: `#6d28d9`/`#f3eefd`, `cyan`: `#0c6983`/`#e6f6fa`, `blue`: `#1d4ed8`/`#eaf0fe`, `green`: `#146c35`/`#e8f7ee`
  - `yellow`: `#854d0e`/`#fef6d8`, `orange`: `#b53a08`/`#fff0e5`, `red`: `#b91c1c`/`#fdeaea`, `pink`: `#be185d`/`#fcebf3`
- **Badge Placement**:
  - `Catalog.astro` (`.row__kind` / `.row__main`): `8px` circular swatch (`aria-hidden="true"`) + compact color pill on agent rows; preserves `--k-agent` glyph.
  - `[slug].astro` (`.side__facts`): `<dt>` Color + `<dd>` pill (`min-height: 28px`, `8px` swatch + named color text); omitted when `color` is unset.
- **Dynamic Model Routing Block (`/[lang]/index.astro`)**: `<section class="section routing" aria-labelledby="routing-title">` placed right after `<Pipeline />` and before `<section class="section inside">`.
- **3-Band Editorial Layout**: `.routing__grid` renders 3 `--surface` cards (`--line` border, `--r-lg` radius, `20px` padding) for **Deep**, **Balanced**, and **Light** tiers:
  - Semantic `<dl>` per band pairing **Antigravity** (`inherit`, `pro`, `flash`, `flash_lite`) vs **Claude Code** (`inherit`, `opus`, `sonnet`, `haiku`) in `--mono` chips (`--bg` fill, `--ink-strong` text).
  - Compact rule note below grid: **Quality-first routing** (default to `inherit`/deepest tier for complex synthesis) and **Auto-escalation on retry** (`Light -> Balanced -> Deep`).
- **Responsive Breakpoints**:
  - `> 900px`: `grid-template-columns: repeat(3, minmax(0, 1fr))`, `16px` gap inside `.wrap`.
  - `<= 900px`: `1fr` vertical stack; `375px` safe (`min-width: 0`, `overflow-wrap: anywhere`, zero horizontal overflow).
- **States & Accessibility**: Color is never the sole indicator (paired with text label); read-only badges/cards need no loading/empty/error states; catalog rows keep `:hover`/`:focus-visible` (`--focus`); `prefers-reduced-motion` inherited from `global.css`.

## Architecture
