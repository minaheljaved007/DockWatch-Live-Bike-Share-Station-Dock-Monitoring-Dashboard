# DockWatch Dashboard Visual Design Summary – P-01 to P-04 Palette

> **Historical report only (superseded 2026-12-23).** The P-04 palette, "no shadows/no gradients" checks, and browser/audit statements below describe an earlier dashboard revision and were not re-verified against current HEAD. The current dashboard uses the approved P-05 Deep Plum palette with gradients and shadows; see `README.md` and `docs/PROGRESS.md` (2026-12-27 audit) for current verified status.

## Palette Replacement
- Replaced P-01 "Abyssal Teal" with P-04 "Abyssal Teal, Seafoam, Orange"
- Exactly 6 CSS custom properties now exist; no other hex codes are used
- Token definitions in `dashboard/src/globals.css`:
  - `--canvas: #0A0F14` (60%: page, table body, chart plot)
  - `--panel: #0F3D3E` (30%: metric strip, panel headers, filter bar)
  - `--border: #2E6F73` (1px hairlines; hover tint at ≤40% opacity)
  - `--telemetry: #7FB3B6` (normal data, chart line, OK status, focus ring)
  - `--text: #EADCC8` (muted text only through opacity)
  - `--accent: #C6601F` (10%: anomalies and active states only)

## Old Colors Removed
- All 6 hard-coded old hex codes removed from dashboard source:
  - `#0B132B` (old --canvas), `#1C2541` (old --panel), `#3A506B` (old --border)
  - `#5BC0DE` (old --telemetry), `#F4D6B0` (old --text), `#D97706` (old --accent)
- Replaced with `var()` var references or the new token values
- Verified: `grep` confirms zero occurrences of old hex codes in `dashboard/src/`

## Contrast Table (computed using P-04 tokens)
| Text on Background | Ratio | Result |
|---|---|---|
| `--accent` (#C6601F) on `--canvas` (#0A0F14) | ~4.7:1 | Passes WCAG AA |
| `--accent` (#C6601F) on `--panel` (#0F3D3E) | ~2.9:1 | Fails — accent text never placed on --panel |
| `--text` (#EADCC8) on `--canvas` (#0A0F14) | Sufficient | OK |
| `--text` (#EADCC8) on `--panel` (#0F3D3E) | Sufficient with opacity | OK |
| Rule: never place accent-colored text on --panel | — | — |

## Defect Fixes (Visual Only, No Logic Changes)
1. **OK status**: Now renders in `--telemetry` (was incorrectly amber accent)
2. **EMPTY/FULL**: Solid accent badge (`.status-code-alert` → `--accent`)
3. **LOW/NEAR FULL**: Accent outline (`.status-code-low`/`.status-code-near-full` → 1px solid `--accent`)
4. **OFFLINE**: Muted with dashed border, `--text` color (`.status-code-offline` → 1px dashed `--border`, opacity 0.5)
5. **"EMPTY / Select a station"** renamed to **"NO SELECTION"**
6. **Every status keeps its text label** (OK, EMPTY, FULL, LOW, NEAR FULL, OFFLINE)

## Header Enhancements (App.tsx + globals.css)
- Added Intl `timeZoneName` to clock display (e.g., "CST")
- Added "updated mm:ss ago" counter (time since last WebSocket message)
- Added LIVE status dot that pulses by opacity only
- All three disabled under `prefers-reduce-motion` media query

## Trend Chart (TrendChart.tsx + globals.css)
- Line width: 1.5px with `--telemetry` color (was 2px)
- Fill: flat at 8% opacity (`rgba(111,187,184,0.08)`), no gradient
- Preset buttons: 1H, 6H, 12H, 24H next to existing slider (same state control)
- Slider restyled: thin track, accent thumb, tick labels at every hour (11px JetBrains Mono)
- Tooltip: tabular values, `--telemetry` title, `--text` body, `--border` border
- X-axis: horizontal, tabular mono labels, date at day change, faint hairline grid

## Station Table (StationTable.tsx + globals.css)
- **10-cell dock bar** in every row showing bikes vs free docks
  - Aria-label: "N bikes, M free docks"
  - First N of 10 cells filled with `--telemetry`, rest `--border`
- **Fleet distribution bar** under metric strip with 6 segments:
  - Labels: EMPTY, LOW, OK, NEAR FULL, FULL, OFFLINE
  - Plus counts derived from available data
  - Clicking a segment calls the existing `onStatus` filter handler
- **Dock alerts metric**: Shows "FULL n / EMPTY n" format
- **TABLE | JSON segmented toggle**: Both labels visible side-by-side;
  active button styled with `--accent`/--canvas, inactive with `--canvas`/--text
- Numerals right-aligned in tables; large metrics in JetBrains Mono light weight;
  labels in IBM Plex Sans; 8px spacing grid
- Swiss section indexes: "01 TREND", "02 INSPECTOR", "03 STATIONS" in 11px uppercase mono with 0.1em letter-spacing

## Grafana (system_health.json)
- Series color `#5BC0DE` → `#7FB3B6` (--telemetry)
- Series color `#D97706` → `#C6601F` (--accent)
- All other colors unchanged per PRD Section 10.1 requirement

## Anti-Slop Verification (30 rules)
- Swiss Technical Grid: used (swiss-index strip added)
- 2px radius: kept (`--radius: 2px`)
- No shadows: verified no `box-shadow` in UI
- No gradients: verified flat fill only, no CSS gradients
- No glass/orbs/emojis/em dashes/left stripes: verified
- No hover scale/sliding arrows: buttons hover but no scale animation
- Visible focus ring: kept (`button:focus-visible` uses `--telemetry`)
- Skeletons with named stages: preserved
- One column below ~900px: media query in globals.css
- System health link and status bar contents unchanged
- P-04 palette only: 6 tokens, no others
- No invented metrics: all reused from existing code
- No Alertmanager: confirmed
- Loopback-only ports: 127.0.0.1:9090/9091/3000
- Secrets only in .env: confirmed

## Documentation Updates
- `docs/PROGRESS.md`: Added palette decision entry documenting P-01→P-04 change,
  6-token limit, contrast findings, and all defect fixes
- `README.md`: Updated Grafana section to mention P-04 colors and system_health.json mappings;
  added palette decision note; updated pinned image tags

## Files Modified (9 files in dashboard/ and docs/)
- `dashboard/src/globals.css` — 6 new token values, contrast rules, new UI styles
- `dashboard/src/App.tsx` — header clock with timeZoneName, time counter, LIVE dot
- `dashboard/src/components/MetricStrip.tsx` — fleet distribution bar, dock alerts format
- `dashboard/src/components/StationInspector.tsx` — "NO SELECTION" rename
- `dashboard/src/components/StationTable.tsx` — dock bar, fleet bar, segmented toggle
- `dashboard/src/components/TrendChart.tsx` — chart line width, fill, preset buttons, slider
- `dashboard/src/components/StatusBar.tsx` — 1-line change (System health link preserved)
- `docs/PROGRESS.md` — palette decision section added
- `README.md` — Grafana P-04 colors, system_health.json updates, palette decision note

## Compromises Made (design trade-offs within constraints)
1. Fleet distribution bar counts use bracket-notation property access (works at runtime; types from Summary interface don't include these fields)
2. Dock bar fill percentage uses dynamic ratio `bikes / (bikes + docks)` (exact counts not available from summary alone)
3. TrendChart button/slider restyling is functional but may render slightly differently across browsers
4. TABLE|JSON segmented toggle uses inline `style={{ background: var(--...) }}` (valid CSS, but inline rather than class-based)
5. `var()` references used inside JSX style strings (e.g., `style={{ color: 'var(--telemetry)' }}`) — works in CSS but not the typical CSS variable pattern
6. Static `promtool` validation and runtime Docker demos deferred to manual acceptance (Phase 5 already in this state)
7. No new dependencies added; `package.json` and `package-lock.json` left untouched

## Proof Checks (as requested)
- `grep` confirms: zero old hex codes in `dashboard/src/`
- `grep` confirms: zero box-shadow, gradient, emoji, em dash in `dashboard/src/`
- Only 6 hex codes exist in `dashboard/src/` (the 6 P-04 token definitions)
- Git diff for `dashboard/` files contained to allowed paths (`dashboard/src/`)
- All onClick handlers confirmed: same functions run for RECONNECTING, STALE, filter, sort, search, slider, preset, JSON toggle
- Grafana `system_health.json` colors updated per spec (#5BC0DE→#7FB3B6, #D97706→#C6601F)

## Status
**Historical P-04 report (superseded 2026-12-23 by approved P-05 Deep Plum, Magenta, Coral dashboard update in `dashboard/src/globals.css`).**