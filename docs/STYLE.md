---
title: Cluster Manager UI Style Guide
category: design
tags:
  - cluster-manager
  - design/style-guide
  - css
  - ui
  - themes
  - style-transfer
aliases:
  - STYLE
  - Style Guide
  - UI Guide
related:
  - "[[PRD]]"
  - "[[DASHBOARD]]"
  - "[[WORKFLOW]]"
  - "[[README]]"
---

# Cluster Manager UI Style Guide

This document captures the UI and CSS style system implemented across the Cluster Manager dashboard. It also serves as the **canonical style transfer reference** — Section 12 provides the complete recipe for applying this design system to any new project.

### Document sections

1. [Design Intent](#1-design-intent) — Goals and principles
2. [Source of Truth](#2-source-of-truth) — CSS files and token layers
3. [Color Tokens](#3-color-tokens) — Core theme, semantic, shadow, and presentation colors
4. [Typography](#4-typography) — Fonts, sizes, and scale
5. [Layout and Spacing](#5-layout-and-spacing) — Page width, grids, panels, radii
6. [Components](#6-components) — Shell tabs, buttons, cards, stats, logs, badges
7. [Skin System](#7-skin-system) — Available skins and variables
8. [Page-Specific Patterns](#8-page-specific-patterns) — Per-page component details
9. [Responsive Behavior](#9-responsive-behavior) — Grid and print
10. [Interaction and State Styling](#10-interaction-and-state-styling) — Theme, skin, hover
11. [CSS Conventions](#11-css-conventions) — Tokens, fallbacks, blending
12. [Style Transfer Guide](#12-style-transfer-guide--applying-to-new-projects) — **Portable template for new projects**
13. [Recommended Styling Rules](#13-recommended-styling-rules-for-future-work) — Future work

---

## Quick reference — Style, colors, fonts

| Aspect | Value |
| :--- | :--- |
| **Primary font** | `"Segoe UI", Tahoma, Geneva, Verdana, sans-serif` (base); child pages use `ui-sans-serif, system-ui, sans-serif` |
| **Body size** | `13px` |
| **Icon font** | **Material Symbols Outlined** — `css/fonts/material-symbols-outlined.woff2`, 14–28px by context |
| **Hero height** | `40px` (set in `base.css` `.hero`) |
| **Color blending** | `color-mix(in srgb, var(--token) N%, transparent)` — preferred over `rgba()` |
| **Monospace** | `monospace` (logs, playbook paths, script tags) |
| **Default skin** | Matte Dark (`matte-dark`) |
| **Page background (dark)** | `#101214` (`--ui-bg`) |
| **Panel/card (dark)** | `#1a1f24` (`--ui-panel`) |
| **Primary text (dark)** | `#e4e8ed` (`--ui-text`) |
| **Accent (default dark)** | `#5c9cf5` (`--ui-accent`) |
| **Success / Pass** | `#22c55e` (`--ok`) |
| **Warning / Running** | `#f59e0b` (`--warn`) |
| **Error / Fail** | `#ef4444` (`--err`) |
| **Borders** | `#282e36` (`--ui-line`) |

### Colors by skin

*First four skins: dark variant. Last two: light variant.*

| Skin | Background | Panel | Text | Accent |
| :--- | :--- | :--- | :--- | :--- |
| Matte Dark | `#101214` | `#1a1f24` | `#e4e8ed` | `#5c9cf5` |
| Blue | `#0c1220` | `#151d2e` | `#e6ecf5` | `#4889f4` |
| Glass Dark | `#080e1e` | `rgba(14,22,42,0.68)` | `#edf2ff` | `#6ec8f5` |
| Amber | `#0d0d0d` | `#1a1a1a` | `#e8e4df` | `#e5a00d` |
| Minimal Monochrome | `#fafafa` | `#ffffff` | `#141516` | `#1a1a1a` |
| Soft Neutral Light | `#f7f7f9` | `#ffffff` | `#1c2028` | `#5b6ef0` |

---

## 1) Design Intent

- Dense, technical dashboard UI for a seven-phase cluster orchestration workflow (Install → Network → Test → Monitor → Debug → Fabric → Present).
- Theme-aware (dark/light) with 6 swappable skins and compact data-dense layouts.
- Tokenized colors for shared surfaces, borders, text, and accents via two-layer CSS custom properties.
- Small typography scale optimized for high information density — phase cards, metric stats, playbook paths, and diagnostic summaries.
- Zero build step — no bundler, no framework. Each page is a standalone `.html` file with inline `<style>` and `<script>`.
- Each page maps directly to a CLI runner script and its Ansible playbooks — the UI is a transparent window into the CLI workflow.

## 2) Source of Truth

- Structural styles live in `css/base.css` (external stylesheet).
- Skin-specific overrides live in `css/skins/*.css` files, loaded dynamically via `<link id="skinStylesheet">`.
- The visual system is driven by two layers of CSS custom properties:
  - `--ui-*` tokens (core colors, spacing, shadows) consumed by all components.
  - `--skin-*` tokens (per-skin overrides for buttons, tabs, inputs, hero bar, panels).
- Each page defines local aliases that map skin tokens to short names with hardcoded fallbacks:
  ```css
  :root {
    --bg: var(--ui-bg, #0b0f14);
    --panel: var(--skin-panel-bg, var(--ui-panel, #111923));
    --accent: var(--ui-accent, #38bdf8);
  }
  ```
- Icons use **Material Symbols Outlined** loaded from a self-hosted `.woff2` font file (`css/fonts/material-symbols-outlined.woff2`) — no CDN, no inline SVG.

## 3) Color Tokens

### 3.1 Core Theme Tokens — Matte Dark (Default)

| Token | Value | Purpose |
| :--- | :--- | :--- |
| `--ui-bg` | `#101214` | Page background |
| `--ui-bg-soft` | `#161a1e` | Subtle background (inputs, cards, stat blocks) |
| `--ui-panel` | `#1a1f24` | Panel/card background |
| `--ui-line` | `#282e36` | Borders and dividers |
| `--ui-text` | `#e4e8ed` | Primary text |
| `--ui-muted` | `#8b95a2` | Secondary/disabled text |
| `--ui-accent` | `#5c9cf5` | Primary accent (links, active states, buttons) |
| `--ui-header` | `#f2f4f7` | Heading and title text |
| `--ui-link` | `#6ea8ff` | Link text |
| `--ui-link-hover` | `#a0c8ff` | Link hover text |
| `--ui-accent-soft` | `#1a2638` | Accent tint for table headers, highlights |
| `--ui-shadow` | `var(--ui-shadow-md)` | Default box shadow |
| `--ui-warning-bg` | `#2b2415` | Warning callout background |
| `--ui-warning-text` | `#f0c36b` | Warning callout text |

### 3.2 Core Theme Tokens — Matte Dark Light Mode

| Token | Value |
| :--- | :--- |
| `--ui-bg` | `#f4f6f8` |
| `--ui-bg-soft` | `#ebeef2` |
| `--ui-panel` | `#ffffff` |
| `--ui-line` | `#d4dae2` |
| `--ui-text` | `#161c24` |
| `--ui-muted` | `#5c6878` |
| `--ui-accent` | `#3872c4` |
| `--ui-header` | `#0e141d` |
| `--ui-link` | `#2f66b5` |
| `--ui-link-hover` | `#1f4d91` |
| `--ui-accent-soft` | `#e0ebfa` |

### 3.3 Shadow Scale

All skins define a three-tier shadow system:

| Token | Matte Dark Value | Purpose |
| :--- | :--- | :--- |
| `--ui-shadow-sm` | `0 1px 2px rgba(0,0,0,0.16), 0 1px 4px rgba(92,156,245,0.04)` | Tight elevation |
| `--ui-shadow-md` | `0 4px 16px rgba(0,0,0,0.22), 0 2px 8px rgba(92,156,245,0.05)` | Default panels/cards |
| `--ui-shadow-lg` | `0 12px 32px rgba(0,0,0,0.30), 0 4px 12px rgba(92,156,245,0.06)` | Modals, dropdowns |

### 3.4 Semantic / Status Colors

Used across all dashboard pages for consistent status indication:

| Status | Color | Usage |
| :--- | :--- | :--- |
| Success / Pass | `#22c55e` | Health check pass, completed phases, fabric findings |
| Warning / In-Progress | `#f59e0b` | Running indicator, amber pulse animation |
| Error / Fail | `#ef4444` | Failed tests, error status dots |

Status dot states:
- `idle`: `var(--muted)` at 30% opacity
- `running`: `var(--warn)` with `pulse` animation (1s infinite)
- `done` / `pass`: `var(--ok)` solid
- `error` / `fail`: `var(--err)` solid

### 3.5 Presentation Slide Colors

The Present tab uses dedicated classes:

| Class | Dark Mode | Print Mode |
| :--- | :--- | :--- |
| `.pres-pass` | `var(--ok)` (#22c55e) | `#16a34a` |
| `.pres-fail` | `var(--err)` (#ef4444) | `#dc2626` |
| `.pres-cta-primary` | `var(--ok)` bg, white text | `#16a34a` bg, white text |
| `.pres-cta-secondary` | `var(--card)` bg | `#f4f4f6` bg, `#1a1a2e` text |

### 3.6 Debug Summary Badge Colors

The Debug page uses rollup badges with translucent backgrounds. Prefer `color-mix()` for new work:

| Rollup | Background | Text | Border |
| :--- | :--- | :--- | :--- |
| PASS | `color-mix(in srgb, var(--ok) 15%, transparent)` | `var(--ok)` | `color-mix(in srgb, var(--ok) 30%, transparent)` |
| WARN | `color-mix(in srgb, var(--warn) 15%, transparent)` | `var(--warn)` | `color-mix(in srgb, var(--warn) 30%, transparent)` |
| FAIL | `color-mix(in srgb, var(--err) 15%, transparent)` | `var(--err)` | `color-mix(in srgb, var(--err) 30%, transparent)` |
| SKIP | `color-mix(in srgb, var(--muted) 15%, transparent)` | `var(--muted)` | `color-mix(in srgb, var(--muted) 30%, transparent)` |

### 3.7 Page-Level Variable Aliases

Each child page defines short aliases in `:root` that map to skin tokens with hardcoded fallbacks:

```css
:root {
  --bg: var(--ui-bg, #0b0f14);
  --panel: var(--skin-panel-bg, var(--ui-panel, #111923));
  --card: var(--ui-bg-soft, #172231);
  --muted: var(--ui-muted, #94a3b8);
  --text: var(--ui-text, #e5e7eb);
  --accent: var(--ui-accent, #38bdf8);
  --border: var(--ui-line, #243244);
  --ok: #22c55e;
  --warn: #f59e0b;
  --err: #ef4444;
}
```

## 4) Typography

### 4.1 Font Family

- Base font stack: `"Segoe UI", Tahoma, Geneva, Verdana, sans-serif` (from `base.css`)
- Child page override: `ui-sans-serif, system-ui, sans-serif` (from child pages)
- Monospace (log panels, playbook paths): browser default `monospace`

### 4.2 Base Sizing

- `body` font size: `13px` (enforced in `css/base.css`)
- Shell `h1`: `0.95rem` with `letter-spacing: 0.3px`
- Copy and controls are compact — `~0.64rem` to `~1.05rem` for most UI

### 4.3 Common Size Scale in Use

| Size | Usage |
| :--- | :--- |
| `0.64rem` | Skin menu title |
| `0.68rem` | Header tab labels |
| `0.74rem` | Pill badges |
| `0.78rem` | Stat labels, tab labels, skin menu options |
| `0.82rem` | Table header cells |
| `0.85rem` | Inputs, selects, hints |
| `0.93rem` | Table body text |
| `0.95rem` | Shell h1 title |
| `1.05rem` | Stat card values |
| `9px` | Script tags, pipeline script labels |
| `10px` | Stat label uppercase, playbook paths, badge text, small buttons, expand hints |
| `11px` | Card descriptions, mode tabs, log panel text, finding detail, check lines |
| `12px` | Sub-headings, card title, pipeline stage name |
| `13px` | Body text, section titles, card names, summary card names |
| `14px` | Present slide body text, pres-title |
| `16px` | Page title |
| `18px` | Stat values (monitor/test/network), pipeline arrows, summary icon |
| `28px` | Present slide KPI values, pipeline stage icons |

### 4.4 Icon Font

| Property | Value |
| :--- | :--- |
| Font family | `Material Symbols Outlined` |
| Source | `css/fonts/material-symbols-outlined.woff2` (self-hosted) |
| Default size | `20px` |
| Default weight | `300` |
| Fill | `0` (outline style) |
| Variants | `.icon-filled` (FILL 1), `.icon-bold` (wght 500) |
| Header tab icons | `14px` |
| Toolbar icons | `18px` |
| Card/section icons | `16px` |
| Page title icons | `16px` (inline with `.title`) |
| Monitor stat icons | `22px` |
| Pipeline stage icons | `28px` |
| Variation settings | `'FILL' 0, 'wght' 300, 'GRAD' 0, 'opsz' 20` |

Every page must include the `@font-face` declaration for the self-hosted icon font:

```css
@font-face {
  font-family: 'Material Symbols Outlined';
  font-style: normal; font-weight: 100 700; font-display: swap;
  src: url(css/fonts/material-symbols-outlined.woff2) format('woff2');
}
.material-symbols-outlined {
  font-family: 'Material Symbols Outlined'; font-weight: normal;
  font-style: normal; font-size: 20px; line-height: 1;
  display: inline-block; direction: ltr;
  font-variation-settings: 'FILL' 0, 'wght' 300, 'GRAD' 0, 'opsz' 20;
  -webkit-font-smoothing: antialiased;
}
```

## 5) Layout and Spacing

- Page container max width: `1200px` (child pages), `1300px` (fabric page), `1340px` (`base.css` default)
- Page padding: `14px`
- Header height: `40px` with `box-sizing: border-box`
- Header padding: `0 18px` (vertically centered via flexbox)
- Primary layout: CSS Grid with `grid-template-columns: repeat(auto-fill, minmax(Xpx, 1fr))`
  - Phase cards (install): `280px` min
  - Network/monitor cards: `260px` min
  - Test cards: `280px` min
  - Debug cards: `340px` min
  - Debug summary cards: `repeat(4, 1fr)` fixed 4-column
- Grid gap: `10px`
- Section title margin: `18px 0 8px` (top bottom)

### 5.1 Panel and Card Surfaces

| Component | Background | Border | Radius | Padding |
| :--- | :--- | :--- | :--- | :--- |
| `.panel` (base.css) | `var(--skin-panel-bg)` | `1px solid var(--ui-line)` | `12px` | `16px` |
| `.phase-card` | `var(--panel)` | `1px solid var(--border)` | `10px` | `14px` |
| `.card` | `var(--panel)` | `1px solid var(--border)` | `10px` | `14px` |
| `.summary-card` | `var(--panel)` | `1px solid var(--border)` | `10px` | `14px` |
| `.stat` | `var(--card)` | `1px solid var(--border)` | `8px` | `10px` |
| `.log-panel` | `var(--card)` | `1px solid var(--border)` | `10px` | `12px` |
| `.inventory-bar` | `var(--panel)` | `1px solid var(--border)` | `10px` | `10px 14px` |

### 5.2 Border Radius Scale

| Radius | Usage |
| :--- | :--- |
| `4px` | Script tags |
| `6px` | Shell tabs, inputs, selects, mode tabs, run buttons, skin menu |
| `8px` | Buttons (base.css), stat blocks, present cards |
| `10px` | Cards, phase cards, summary cards, log panels, tables |
| `12px` | Panels (base.css) |
| `14px` | Present slides |
| `999px` | Pill badges, rollup badges, tab buttons (body-level), status dots |

## 6) Components

### 6.1 Header Bar (`.hero`)

- Position: `fixed` top, full width, `z-index: 100`
- Background: `var(--skin-hero-bg, var(--ui-bg))` with `backdrop-filter: blur(12px)`
- Border: `1px solid var(--ui-line)` bottom
- Content: flexbox with title left, tabs center, toolbar right
- Total height: `40px`

### 6.2 Shell Tabs (Header)

**Header tabs** (`.hero-tabs .tab-btn`):
- Shape: rounded rectangle (`border-radius: 6px`)
- Size: `font-size: 0.68rem`, `padding: 4px 8px`
- Default: `var(--skin-tab-bg)` background, `var(--skin-tab-color)` text
- Active: `var(--skin-tab-active-bg)` background, `var(--skin-tab-active-color)` text, `var(--skin-tab-active-border)` border

**Workflow arrows**: `<span class="workflow-arrow">→</span>` between header tabs.
- Color: `var(--ui-muted)`, `opacity: 0.3`, `font-size: 11px`

### 6.2A Shell Sidebar Navigation (Reusable)

The shell supports two interchangeable nav layouts:

- **Top bar mode** (default): horizontal tab flow in the header.
- **Side bar mode**: vertical left rail with tabs near the top and utility controls near the bottom.

Use CSS variables so widths can be tuned per project:

```css
:root {
  --side-nav-width: 120px;
  --side-nav-collapsed-width: 40px;
}
```

Recommended behavior contract:

- Add `nav-side` class on `<body>` to switch to side mode.
- Add `nav-collapsed` class on `<body>` for compact icon-only rail.
- In side mode:
  - Pin tab stack to top (`justify-content: flex-start`).
  - Hide workflow arrows.
  - Use flat tab rows (no pill/oval button chrome).
  - Keep bottom utility controls in a vertical group with divider lines.
- In collapsed mode:
  - Hide labels, keep icons centered.
  - Use the collapsed width variable for both sidebar and content offset.

Utility controls pattern:

- Include controls for: layout toggle, collapse/expand, theme toggle, settings.
- In expanded side mode, show one-word labels (`Top-Bar`, `Collapse`, `Light/Dark`, `Settings`).
- In collapsed side mode, hide labels and keep icon-only controls.

Interaction/persistence pattern:

- Persist layout preference to `localStorage` (example: `su-nav-layout` = `top|side`).
- Persist collapse preference to `localStorage` (example: `su-nav-collapsed` = `1|0`).
- Rehydrate both on load before binding event handlers.

Tooltip pattern:

- Use `title` on each shell tab button for short purpose text.
- Keep in-header descriptive copy minimal; put long descriptions in tooltips.

### 6.3 Mode Tabs (In-Page)

- Used in: `network.html`
- Shape: rounded rectangle (`border-radius: 6px`)
- Size: `11px`, padding `6px 12px`, weight `600`
- Default: `var(--card)` background, `var(--muted)` text
- Active: `var(--accent)` background, `#000` text
- Hover: accent border, `var(--text)` text

### 6.4 Buttons

**Primary** (`.run-btn`):
- Background: `var(--accent)`
- Text: `#000`
- Border: none
- Radius: `6px`
- Padding: `5px 10px`
- Font: `11px`, weight `700`
- Includes Material Symbol icon at `14px`

**Secondary** (`.run-btn.secondary`):
- Background: transparent
- Border: `1px solid var(--border)`
- Text: `var(--text)`
- Hover: `border-color: var(--accent)`

**Small** (`.small-btn`):
- Background: transparent
- Border: `1px solid var(--border)`
- Text: `var(--text)`
- Radius: `6px`
- Padding: `4px 8px`
- Font: `10px`, weight `600`
- Hover: `border-color: var(--accent)`

**Base.css buttons**:
- Background: `var(--skin-btn-bg)` (default: blue gradient)
- Text: `var(--skin-btn-color)` (white)
- Radius: `8px`
- Padding: `9px 12px`
- Weight: `700`
- Hover: `opacity: 0.88`

### 6.5 Inputs and Selects

| Property | Value |
| :--- | :--- |
| Background | `var(--skin-input-bg, #0e1a2d)` |
| Border | `1px solid var(--skin-input-border, #34507d)` |
| Color | `var(--skin-input-color, var(--ui-text))` |
| Border radius | `6px` |
| Height | `36px` |
| Font size | `0.85rem` |
| Focus ring | `box-shadow: 0 0 0 3px color-mix(in srgb, var(--ui-accent) 15%, transparent)` |

Select dropdowns use `appearance: none` with a custom arrow via `--skin-select-arrow` (SVG data URI whose stroke color matches `--ui-muted`).

### 6.6 Cards

Cards are the primary unit for displaying playbook/script actions:

- Background: `var(--panel)`
- Border: `1px solid var(--border)`, hover → `var(--accent)` (`transition: border-color 0.2s`)
- Content structure:
  - `.card-title`: icon (16px Material Symbol) + name (13px, bold)
  - `.card-desc`: description (11px, `var(--muted)`)
  - `.card-playbook`: playbook path (monospace, 10px, `var(--muted)`, opacity 0.7)
  - `.card-scripts` (debug page): flex-wrap tag row of constituent scripts

### 6.7 Stat Blocks

- Grid of 4–5 per row
- Background: `var(--card)` (darker than panel)
- `.label`: uppercase, `10px`, `var(--muted)`, `letter-spacing: 0.5px`
- `.value`: `18px`, weight `700`
- Monitor page adds centered icon above label (`22px`, `var(--accent)`)

### 6.8 Status Dots

- Size: `8px` circle (`border-radius: 50%`)
- States: `idle` (muted, 30% opacity), `running` (warn, pulse animation), `done`/`pass` (ok), `error`/`fail` (err)
- Pulse animation: `@keyframes pulse { 0%,100% { opacity:1 } 50% { opacity:0.4 } }`, 1s infinite

### 6.9 Log Panel

- Background: `var(--card)`
- Font: `monospace`, `11px`, line-height `1.6`
- Max height: `200px`–`300px` with `overflow-y: auto`
- White-space: `pre-wrap`
- Text: `var(--muted)`
- Empty state: `::before` pseudo-element with instructional text at `0.4` opacity

### 6.10 Badges

- Shape: pill (`border-radius: 999px`)
- Size: `10px`, weight `700`
- Health badge: `color-mix(in srgb, var(--ok) 15%, transparent)` bg, `var(--ok)` text, green border
- Benchmark badge: `color-mix(in srgb, var(--accent) 15%, transparent)` bg, `var(--accent)` text, accent border

### 6.11 Rollup Badges (Debug Summary)

- Shape: pill (`border-radius: 999px`)
- Size: `10px`, weight `700`, uppercase
- Inline-flex with gap `3px`, padding `3px 10px`
- Color variants: `.pass`, `.warn`, `.fail`, `.skip`, `.none` (see Section 3.6)

### 6.12 Script Tags (Debug Page)

- Background: `var(--card)`
- Border: `1px solid var(--border)`
- Radius: `4px`
- Font: monospace, `9px`, `var(--muted)`
- Layout: flex-wrap row

### 6.13 Pipeline Visualization (Fabric Page)

- Flex row of `.pipe-stage` elements with `→` arrows between them
- Stage: `var(--panel)` background, centered content
- Active stage: accent border, translucent accent background
- Content: icon (28px), name (12px bold), description (10px muted), script (9px mono)
- First/last stages get rounded corners (`10px`)

### 6.14 Findings (Fabric Page)

- Left-border accent bar (`3px solid`)
- Green (success): `var(--ok)` border, `color-mix(in srgb, var(--ok) 5%, transparent)` background
- Warn: `var(--warn)` border, `color-mix(in srgb, var(--warn) 5%, transparent)` background
- Error: `var(--err)` border, `color-mix(in srgb, var(--err) 5%, transparent)` background
- Title: bold, `11px`
- Detail: `var(--muted)`, `10px`

### 6.15 Presentation Slides

- Container: `var(--panel)` background, `16/9` aspect ratio, `14px` radius
- Max width: `min(960px, 90vw)`
- Shadow: `0 20px 60px rgba(0,0,0,0.4)`
- KPI row: 4-column grid, `var(--card)` background, `10px` radius
- KPI value: `28px`, weight `700`, `var(--accent)` color
- Table: `12px`, left-aligned, `6px 8px` cell padding
- CTA primary: `var(--ok)` background, white text, `8px` radius, `14px` font
- CTA secondary: `var(--card)` background, `var(--text)`, bordered

### 6.16 Expandable Details (Debug Summary)

- Container: `max-height: 0` with `overflow: hidden`, animated via `transition: max-height 0.3s ease`
- Expanded state: `max-height: 500px` with top border separator
- Check lines: monospace `10px`, color-coded by status (pass → `var(--ok)`, warn → `var(--warn)`, fail → `var(--err)`, skip → `var(--muted)`)
- Expand hint: `10px`, `var(--muted)`, 50% opacity, centered

## 7) Skin System

### 7.1 Available Skins

| Skin | ID | Character |
| :--- | :--- | :--- |
| Matte Dark (default) | `matte-dark` | Refined charcoal with restrained slate-blue accents |
| Corporate Blue | `blue` | Deep navy enterprise with layered depth |
| Glass Dark | `glass-dark` | Frosted midnight glassmorphism with luminous cyan-violet glow |
| Amber | `amber` | Warm dark theme inspired by xAI/Grok aesthetic |
| Monochrome | `minimal-monochrome` | Editorial ink-on-paper with precise contrast |
| Soft Neutral | `soft-neutral-light` | Warm-toned calm enterprise with subtle depth |

Each skin defines both dark and light mode variants via `data-skin` and `data-theme` attributes.

### 7.2 Skin Color Summary

| Skin | Dark `--ui-bg` | Dark `--ui-accent` | Light `--ui-bg` | Light `--ui-accent` |
| :--- | :--- | :--- | :--- | :--- |
| Matte Dark | `#101214` | `#5c9cf5` | `#f4f6f8` | `#3872c4` |
| Corporate Blue | `#0c1220` | `#4889f4` | `#f3f6fb` | `#2f6ad8` |
| Glass Dark | `#080e1e` | `#6ec8f5` | `#edf3ff` | `#3580d8` |
| Amber | `#0d0d0d` | `#e5a00d` | `#faf8f5` | `#c08a08` |
| Monochrome | `#0e0f11` | `#e8e9ec` | `#fafafa` | `#1a1a1a` |
| Soft Neutral | `#131518` | `#8190f8` | `#f7f7f9` | `#5b6ef0` |

### 7.3 Skin Variables Reference

Skins provide `--skin-*` variables for component-specific styling:

| Variable | Applies to |
| :--- | :--- |
| `--skin-btn-bg`, `--skin-btn-color`, `--skin-btn-border` | Primary buttons |
| `--skin-btn2-bg`, `--skin-btn2-color`, `--skin-btn2-border` | Secondary buttons |
| `--skin-tab-bg`, `--skin-tab-color`, `--skin-tab-border` | Inactive tabs |
| `--skin-tab-active-bg`, `--skin-tab-active-color`, `--skin-tab-active-border` | Active tab |
| `--skin-panel-bg` | Panel backgrounds (may be gradient) |
| `--skin-hero-bg`, `--skin-hero-border` | Header bar |
| `--skin-input-bg`, `--skin-input-border`, `--skin-input-color` | Form inputs/selects |
| `--skin-select-arrow` | Custom select dropdown arrow (data URI SVG) |

### 7.4 Glassmorphism Treatment (Glass Dark)

The Glass Dark skin uses rgba-based transparency and backdrop blur for a frosted glass effect:
- Panel: `rgba(14, 22, 42, 0.68)` background
- Lines: `rgba(140, 175, 255, 0.14)` borders
- Hero: `rgba(8, 14, 30, 0.68)` with `backdrop-filter: blur(12px)`
- Shadows include accent-tinted glow: `rgba(110, 200, 245, 0.08)`

### 7.5 Icons (Material Symbols)

All icons use the **Outlined** variant, self-hosted:

- Source: `css/fonts/material-symbols-outlined.woff2`
- Icons inherit color via `color: inherit`

## 8) Page-Specific Patterns

### 8.1 Install (install.html)

- Inventory bar at top: 3-column flex row (inventory file, nodes count, switches count)
- 12-phase card grid with `280px` min columns
- Each card: icon + name, status dot + Run button (disabled while running), description, playbook path
- Toolbar: Run All + Clear Log button + phase counter (e.g., "3 done · 1 running / 12 phases")
- `runAll()` chains phases sequentially via promise chains (not parallel)
- `runPhase()` returns a promise that resolves when `pollPhaseJob()` detects done/error
- API: `POST /api/install/run { phase }`, `GET /api/install/status`, `GET /api/inventory`
- Status polling: 5s interval updates phase status dots from API

### 8.2 Network (network.html)

- 4-stat bar: NICs, switches, RDMA status, fabric health
- 5 mode tabs (Info, Discovery, Config, Metrics, Debug) with `data-mode` attributes for reliable matching
- Cards rendered dynamically from `MODES` data structure — each card has icon, name, description, playbook, status dot, and individual Run button
- Toolbar: Run Mode + Clear Log button
- API: `POST /api/network/run { mode }`, `GET /api/inventory`, `GET /api/results/networking`
- Status indicators: per-mode status dot appended to tab buttons; per-card status dots update with mode job

### 8.3 Test (test.html)

- 4-stat bar: health checks (separated from benchmarks), IB bandwidth, RCCL AllReduce, AGFHC
- Two card sections: Health Checks (4 cards) and Benchmarks (4 cards)
- Cards include health/benchmark badges, status dots, and individual Run buttons (disabled while running)
- Toolbar: Run All + Clear Log button + test counter (e.g., "2 pass · 1 fail / 8")
- `runAll()` marks all tests as running, polls `test:all` job, then marks each individually as pass/fail on completion
- API: `POST /api/test/run { mode }`, `GET /api/results/test`
- Status dots: idle → running → pass (green) / fail (red)

### 8.4 Monitor (monitor.html)

- 5-stat bar with centered icons: nodes, GPUs, avg temp, NICs, power
- 8-monitor card grid with per-card Run button (replaces click-anywhere pattern)
- Each card: icon + name, status dot + Run button (disabled while running), description, playbook path
- Card result area populated after collection with timestamped message (e.g., "✓ Collected at 2:30 PM")
- Toolbar: Refresh All + Clear Log button + "Updated HH:MM:SS" timestamp
- `runAll()` marks all monitors running, polls `monitor:all`, then marks each individually done/error on completion
- API: `POST /api/monitor/run { mode }`, `GET /api/inventory`, `GET /api/results/monitor`

### 8.5 Debug (debug.html)

- **4-section summary grid** at top: CPU, GPU, NIC, Switch rollup cards
  - Each shows: rollup badge (PASS/WARN/FAIL/SKIP/NONE), pass/warn/fail counts, last-run timestamp
  - Click to expand/collapse check-line detail list
  - Detail lines: monospace, color-coded by status
  - Loading shimmer animation on cards while fetching summary data (`@keyframes shimmer`)
  - Auto-refresh: 30-second interval re-fetches summary when no domains are running
- 6-domain card grid below: CPU, GPU, NIC, Switch, Fabric, RCCL
- Cards include status dots, Run buttons, script tags
- Toolbar: Run All + Clear Log button
- `runAll()` marks all domains running, polls `debug:all`, then marks each individually done/error
- API: `GET /api/debug/summary`, `POST /api/debug/run { mode }`
- After run: re-fetches summary to update rollup cards

### 8.6 Fabric (fabric.html)

- 4-stage pipeline visualization: Discover → Analyze → Report → Visualize
- Each stage has a status dot (`.pipe-status`) that tracks pipeline progress: idle → running → done/error
- Stages use `data-stage` attributes for reliable selection
- 5-stat bar: nodes, switches, links, faults, rails — inventory stats populated on page load
- Two-column layout: topology map (left) and analysis findings (right)
- Toolbar: Run Pipeline + Present + Clear Log button
- Export bar: Markdown, CSV, JSON download buttons (client-side blob generation)
- Present button: serializes fabric data to `su-present` localStorage, clicks parent Present tab
- API: `POST /api/fabric/discover`, `GET /api/fabric/report`, `GET /api/inventory`

### 8.7 Present (present.html)

- Full-viewport slide renderer with 16:9 aspect ratio cards
- Toolbar: prev/next (with shortcut tooltips), fullscreen toggle (F key), PDF print, PPTX export
- Clickable slide counter opens jump-to-slide dialog (G key)
- Keyboard shortcuts: `→`/`Space` next, `←`/`Backspace` prev, `Home` first, `End` last, `F` fullscreen, `G` jump
- Progress bar at bottom
- KPI row: `repeat(4, 1fr)` grid of metric cards
- Print mode: `@media print` with enforced dark text on light backgrounds
- Default slides: complete cluster readiness narrative when no custom data exists
- CDN dependencies: `html2canvas` and `pptxgenjs` (loaded with `defer`)

## 9) Responsive Behavior

No explicit responsive breakpoints are defined in the child pages. The dashboard targets desktop/widescreen use at `1340px` max-width. Individual child pages use fluid grids with `auto-fill` and `minmax()` for natural reflow.

Base.css print styles:

```css
@media print {
  .hero, .hero-toolbar, .actions { display: none !important; }
  body { background: #fff; color: #000; }
  .page { max-width: 100%; padding: 0; }
}
```

Present page print styles override for slide-per-page output with forced light colors.

## 10) Interaction and State Styling

- **Theme toggle**: Changes `data-theme` attribute on `<html>` and `<body>`. Stores in `localStorage` as `su-theme`.
- **Skin selection**: Changes `data-skin` attribute and swaps `<link>` href. Stores in `localStorage` as `su-skin`.
- **Tab switching**: Active tab gets `.active` class; panels use `.hidden { display: none }` with `tabFadeIn` animation (0.18s ease-out opacity + translateY).
- **Lazy loading**: Present tab uses `data-src` on iframe, loaded on first click.
- **Cross-iframe theme sync**: 1-second `setInterval` poll + `storage` event listener reads parent document attributes and `localStorage`.
- **Card hover**: Border transitions to `var(--accent)` on hover (`transition: border-color 0.2s`).
- **Button hover**: `opacity: 0.85` transition.
- **Mode tabs** (network): Click handler toggles `.active` class and shows corresponding `.mode-content` div.
- **Pipeline stages** (fabric): Click toggles `.active` class for visual feedback.
- **Summary expand/collapse** (debug): Click toggles `.expanded` class, animating `max-height` on detail container.
- **Keyboard navigation** (shell): `Ctrl+1` through `Ctrl+7` switches tabs via `activateTab()` helper.
- **Keyboard navigation** (present): `→`/`Space` next, `←`/`Backspace` prev, `Home` first, `End` last, `F` fullscreen, `G` jump-to-slide dialog.
- **Fullscreen toggle** (present): Uses `document.requestFullscreen()` / `document.exitFullscreen()` with icon swap.
- **Fabric → Present handoff**: Serializes data to `localStorage` (`su-present`) and programmatically clicks the parent shell's Present tab button.
- **Disabled buttons**: Run buttons set `disabled` attribute while their associated job is in `running` state.
- **Clear Log**: All pages with log panels include a "Clear Log" secondary button that resets `logPanel.textContent`.
- **Timestamp helper**: All child pages define `function ts() { return new Date().toLocaleTimeString(); }` for consistent log timestamps.
- **Focus visible**: `2px solid var(--ui-accent)` outline with `2px` offset.
- **Row hover**: Table rows use accent-tinted `color-mix` on hover.

## 11) CSS Conventions

- **Token-first styling**: All colors reference `--ui-*` or `--skin-*` custom properties. No hardcoded hex values in shared surfaces.
- **Fallback chains**: `var(--skin-panel-bg, var(--ui-panel, #fallback))` ensures pages render without the skin stylesheet.
- **Color blending**: `color-mix(in srgb, var(--accent) N%, transparent)` for hover states, tinted backgrounds, and badge fills. Preferred over hardcoded `rgba()` — adapts automatically to skin/theme changes.
- **No `!important` in page-level styles**; `!important` used sparingly in `base.css` for skin normalization.
- **Transitions**: `0.15s ease` for most interactive state changes (borders, opacity, background). `0.2s` for card border hover. `0.3s ease` for expandable detail containers.
- **Animations**: `pulse` keyframe (1s infinite) for running status dots, `tabFadeIn` (0.18s) for tab transitions.
- **Consistent use of `var()` with fallbacks** — pages render correctly even without skin stylesheets.
- **All colors defined as tokens**; only semantic status colors (`--ok`, `--warn`, `--err`) use hardcoded values.
- **Accessibility**: Use `role="tab"` with `aria-selected` on tab buttons, `role="dialog"` on modals, `aria-label` on icon-only buttons, and `aria-live="polite"` on dynamic content regions.

## 12) Style Transfer Guide — Applying to New Projects

This section provides the complete recipe for adopting this design system in any new project. The CSS framework is designed to be portable — copy the files, change the project name and tab layout, and the entire visual system transfers intact.

### 12.1 Files to Copy

```text
your-project/
├── css/
│   ├── base.css                          ← copy from cluster-manager/css/base.css
│   ├── fonts/
│   │   └── material-symbols-outlined.woff2  ← copy from css/fonts/
│   └── skins/
│       ├── matte-dark.css                ← copy whichever skins you want
│       ├── blue.css
│       ├── amber.css
│       ├── glass-dark.css
│       ├── minimal-monochrome.css
│       └── soft-neutral-light.css
└── pages/
    ├── index.html                        ← shell page (customize tabs)
    └── *.html                            ← child pages
```

Copy `css/base.css`, `css/fonts/`, and at least one skin verbatim — no modifications needed.

### 12.2 Shell Page Template

Create `pages/index.html` with this minimal structure. Customize only the `<title>`, `<h1>`, tab buttons, and iframe sources:

```html
<!doctype html>
<html lang="en" data-skin="matte-dark" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Your Project Name</title>
  <style>
    @font-face {
      font-family: 'Material Symbols Outlined';
      font-style: normal; font-weight: 100 700; font-display: swap;
      src: url(css/fonts/material-symbols-outlined.woff2) format('woff2');
    }
    .material-symbols-outlined {
      font-family: 'Material Symbols Outlined'; font-weight: normal;
      font-style: normal; font-size: 24px; line-height: 1;
      display: inline-block; direction: ltr;
      -webkit-font-smoothing: antialiased;
    }
  </style>
  <link rel="stylesheet" href="css/base.css" />
  <link rel="stylesheet" id="skinStylesheet" href="css/skins/matte-dark.css" />
  <style>
    html { height: 100%; }
    body { height: 100%; margin: 0; overflow: hidden; }
    .shell-body {
      position: fixed; top: 0; left: 0; right: 0; bottom: 0;
      padding-top: 40px; display: flex; flex-direction: column;
    }
    .tab-panel { flex: 1; display: flex; flex-direction: column; min-height: 0; }
    .tab-panel.hidden { display: none; }
    .tab-frame { flex: 1; border: none; width: 100%; min-height: 0; }
    .workflow-arrow {
      color: var(--ui-muted); font-size: 11px; line-height: 40px;
      user-select: none; opacity: 0.3;
    }
  </style>
</head>
<body data-skin="matte-dark" data-theme="dark">
  <header class="hero">
    <div class="hero-main">
      <div><h1>Your Project</h1></div>
      <div class="hero-tabs" role="tablist">
        <button class="tab-btn active" role="tab" data-tab="tab1">
          <span class="material-symbols-outlined" style="font-size:14px">icon_name</span>
          Tab 1
        </button>
        <span class="workflow-arrow">→</span>
        <button class="tab-btn" role="tab" data-tab="tab2">
          <span class="material-symbols-outlined" style="font-size:14px">icon_name</span>
          Tab 2
        </button>
      </div>
    </div>
    <div class="hero-toolbar">
      <button class="hero-icon-btn" id="themeToggle" title="Switch to light mode">
        <span class="material-symbols-outlined">dark_mode</span>
      </button>
      <div class="hero-skin-wrap">
        <button id="skinMenuBtn" class="hero-icon-btn" title="Theme">
          <span class="material-symbols-outlined">settings</span>
        </button>
        <div id="skinMenu" class="hero-skin-menu" hidden>
          <div class="hero-skin-menu-title">Skin</div>
          <button class="hero-skin-option active" data-skin="matte-dark">Matte Dark</button>
          <button class="hero-skin-option" data-skin="blue">Corporate Blue</button>
        </div>
      </div>
    </div>
  </header>
  <div class="shell-body">
    <div id="panel-tab1" class="tab-panel">
      <iframe class="tab-frame" src="page1.html"></iframe>
    </div>
    <div id="panel-tab2" class="tab-panel hidden">
      <iframe class="tab-frame" src="page2.html"></iframe>
    </div>
  </div>
  <script>
    /* ── Skin/Theme ──────────────────────────── */
    var PREFIX = "myapp";  // CHANGE THIS — localStorage key prefix
    var SKIN_LABELS = { "matte-dark":"Matte Dark", "blue":"Corporate Blue" };

    function setSkin(s) {
      if (!SKIN_LABELS[s]) s = "matte-dark";
      document.documentElement.setAttribute("data-skin", s);
      document.body.setAttribute("data-skin", s);
      document.getElementById("skinStylesheet").href = "css/skins/" + s + ".css";
      try { localStorage.setItem(PREFIX + "-skin", s); } catch(_) {}
      document.querySelectorAll(".hero-skin-option").forEach(function(o) {
        o.classList.toggle("active", o.getAttribute("data-skin") === s);
      });
    }
    function setTheme(t) {
      document.documentElement.setAttribute("data-theme", t);
      document.body.setAttribute("data-theme", t);
      try { localStorage.setItem(PREFIX + "-theme", t); } catch(_) {}
      var i = document.querySelector("#themeToggle .material-symbols-outlined");
      if (i) i.textContent = t === "dark" ? "dark_mode" : "light_mode";
    }
    setSkin(localStorage.getItem(PREFIX + "-skin") || "matte-dark");
    setTheme(localStorage.getItem(PREFIX + "-theme") || "dark");

    document.getElementById("themeToggle").addEventListener("click", function() {
      setTheme(document.body.getAttribute("data-theme") === "dark" ? "light" : "dark");
    });
    document.getElementById("skinMenuBtn").addEventListener("click", function() {
      var m = document.getElementById("skinMenu"); m.hidden = !m.hidden;
    });
    document.querySelectorAll(".hero-skin-option").forEach(function(o) {
      o.addEventListener("click", function() {
        setSkin(this.getAttribute("data-skin"));
        document.getElementById("skinMenu").hidden = true;
      });
    });
    document.addEventListener("click", function(e) {
      if (!document.querySelector(".hero-skin-wrap").contains(e.target))
        document.getElementById("skinMenu").hidden = true;
    });

    /* ── Tabs ────────────────────────────────── */
    var TAB_ORDER = ["tab1", "tab2"];  // CHANGE — list your tab IDs in order
    function activateTab(target) {
      document.querySelectorAll(".hero-tabs .tab-btn").forEach(function(b){ b.classList.remove("active"); });
      var btn = document.querySelector('[data-tab="' + target + '"]');
      if (btn) btn.classList.add("active");
      document.querySelectorAll(".tab-panel").forEach(function(p){ p.classList.add("hidden"); });
      var panel = document.getElementById("panel-" + target);
      if (panel) {
        panel.classList.remove("hidden");
        var f = panel.querySelector("iframe[data-src]");
        if (f && !f.src) { f.src = f.getAttribute("data-src"); f.removeAttribute("data-src"); }
      }
    }
    document.querySelectorAll(".hero-tabs .tab-btn").forEach(function(tab) {
      tab.addEventListener("click", function() { activateTab(this.getAttribute("data-tab")); });
    });
    document.addEventListener("keydown", function(e) {
      if (e.ctrlKey && e.key >= "1" && e.key <= String(TAB_ORDER.length)) {
        e.preventDefault();
        activateTab(TAB_ORDER[parseInt(e.key, 10) - 1]);
      }
    });
  </script>
</body>
</html>
```

### 12.3 Child Page Template

Every page loaded in an iframe must include three things: the skin stylesheet links, local CSS variable aliases, and the theme sync script.

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Page Title</title>
  <link rel="stylesheet" href="css/base.css" />
  <link rel="stylesheet" id="skinStylesheet" href="css/skins/matte-dark.css" />
  <style>
    /* ① Font face for icons */
    @font-face {
      font-family: 'Material Symbols Outlined';
      font-style: normal; font-weight: 100 700; font-display: swap;
      src: url(css/fonts/material-symbols-outlined.woff2) format('woff2');
    }
    .material-symbols-outlined {
      font-family: 'Material Symbols Outlined'; font-weight: normal;
      font-style: normal; font-size: 20px; line-height: 1;
      display: inline-block; direction: ltr;
      -webkit-font-smoothing: antialiased;
    }

    /* ② Local CSS variable aliases — short names with fallbacks */
    :root {
      --bg: var(--ui-bg, #0b0f14);
      --panel: var(--skin-panel-bg, var(--ui-panel, #111923));
      --card: var(--ui-bg-soft, #172231);
      --muted: var(--ui-muted, #94a3b8);
      --text: var(--ui-text, #e5e7eb);
      --accent: var(--ui-accent, #38bdf8);
      --border: var(--ui-line, #243244);
      --ok: #22c55e;
      --warn: #f59e0b;
      --err: #ef4444;
    }

    /* ③ Page-specific styles using the aliases */
    body {
      margin: 0;
      font-family: ui-sans-serif, system-ui, sans-serif;
      background: var(--bg);
      color: var(--text);
      font-size: 13px;
    }
    /* ... your page styles here ... */
  </style>

  <!-- ④ Theme sync script — CHANGE PREFIX to match your shell -->
  <script>
    (function(){
      var P = "myapp";  // MUST match shell PREFIX
      function a(){
        var s="matte-dark",t="dark";
        try{s=localStorage.getItem(P+"-skin")||s}catch(_){}
        try{t=localStorage.getItem(P+"-theme")||t}catch(_){}
        try{if(window.parent&&window.parent!==window){
          var d=window.parent.document;
          s=d.documentElement.getAttribute("data-skin")||s;
          t=d.documentElement.getAttribute("data-theme")||t;
        }}catch(_){}
        document.documentElement.setAttribute("data-skin",s);
        document.documentElement.setAttribute("data-theme",t);
        if(document.body){
          document.body.setAttribute("data-skin",s);
          document.body.setAttribute("data-theme",t);
        }
        var l=document.getElementById("skinStylesheet");
        if(l)l.href="css/skins/"+s+".css";
      }
      a();
      window.addEventListener("storage",a);
      window.addEventListener("DOMContentLoaded",function(){a();setInterval(a,1000)});
    })();
  </script>
</head>
<body>
  <!-- Your page content -->
</body>
</html>
```

### 12.4 Customization Points

When transferring to a new project, you only need to change:

| What | Where | Example |
| :--- | :--- | :--- |
| Project name | Shell `<title>` and `<h1>` | `"Fleet Manager"` |
| localStorage prefix | Shell `PREFIX` var + child page `P` var | `"fm"` instead of `"su"` |
| Tab buttons | Shell `.hero-tabs` section | Your workflow phases |
| Tab iframes | Shell `.shell-body` section | Your page filenames |
| Skin selection | Shell `SKIN_LABELS` + skin menu buttons | Keep all or subset |
| Page content | Each child page `<body>` | Your domain-specific UI |

Everything else — `base.css`, skin files, icon font, theme toggle, skin dropdown, tab switching logic, theme sync — works unchanged.

### 12.5 Style Building Blocks for New Pages

Use these token-based patterns for consistent components:

**Card grid:**
```css
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; }
.card {
  background: var(--panel); border: 1px solid var(--border);
  border-radius: 10px; padding: 14px; transition: border-color 0.2s;
}
.card:hover { border-color: var(--accent); }
```

**Stat bar:**
```css
.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.stat {
  background: var(--card); border: 1px solid var(--border);
  border-radius: 8px; padding: 10px; text-align: center;
}
.stat .label { color: var(--muted); font-size: 10px; text-transform: uppercase; letter-spacing: 0.5px; }
.stat .value { font-size: 18px; font-weight: 700; margin-top: 2px; }
```

**Status dots:**
```css
.dot { width: 8px; height: 8px; border-radius: 50%; }
.dot.idle { background: var(--muted); opacity: 0.3; }
.dot.running { background: var(--warn); animation: pulse 1s infinite; }
.dot.done { background: var(--ok); }
.dot.error { background: var(--err); }
@keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.4} }
```

**Action button:**
```css
.action-btn {
  background: var(--accent); color: #000; border: none; border-radius: 6px;
  padding: 5px 10px; font-size: 11px; font-weight: 700; cursor: pointer;
  display: inline-flex; align-items: center; gap: 4px;
}
.action-btn:hover { opacity: 0.85; }
.action-btn.secondary {
  background: transparent; border: 1px solid var(--border); color: var(--text);
}
.action-btn.secondary:hover { border-color: var(--accent); }
```

**Log panel:**
```css
.log-panel {
  background: var(--card); border: 1px solid var(--border); border-radius: 10px;
  padding: 12px; font-family: monospace; font-size: 11px; line-height: 1.6;
  max-height: 300px; overflow-y: auto; white-space: pre-wrap; color: var(--muted);
}
.log-panel:empty::before { content: 'No output yet.'; opacity: 0.4; }
```

**Finding / alert bar:**
```css
.finding {
  padding: 8px 10px; border-left: 3px solid var(--ok);
  margin-bottom: 6px; background: color-mix(in srgb, var(--ok) 5%, transparent);
  border-radius: 0 6px 6px 0; font-size: 11px;
}
.finding.warn { border-left-color: var(--warn); background: color-mix(in srgb, var(--warn) 5%, transparent); }
.finding.error { border-left-color: var(--err); background: color-mix(in srgb, var(--err) 5%, transparent); }
```

**Rollup badge:**
```css
.rollup-badge {
  display: inline-flex; align-items: center; gap: 3px;
  padding: 3px 10px; border-radius: 999px; font-size: 10px;
  font-weight: 700; text-transform: uppercase;
}
.rollup-badge.pass {
  background: color-mix(in srgb, var(--ok) 15%, transparent);
  color: var(--ok); border: 1px solid color-mix(in srgb, var(--ok) 30%, transparent);
}
.rollup-badge.warn {
  background: color-mix(in srgb, var(--warn) 15%, transparent);
  color: var(--warn); border: 1px solid color-mix(in srgb, var(--warn) 30%, transparent);
}
.rollup-badge.fail {
  background: color-mix(in srgb, var(--err) 15%, transparent);
  color: var(--err); border: 1px solid color-mix(in srgb, var(--err) 30%, transparent);
}
```

### 12.6 API Helper Pattern

All child pages that communicate with the backend use these shared helpers:

```javascript
function ts() { return new Date().toLocaleTimeString(); }

function api(path, method, body) {
  var opts = { method: method || "GET", headers: {} };
  if (body) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
  return fetch(path, opts).then(function(r) { return r.json(); });
}

function appendLog(msg) {
  var el = document.getElementById("logPanel");
  el.textContent += msg + "\n";
  el.scrollTop = el.scrollHeight;
}

function clearLog() { document.getElementById("logPanel").textContent = ""; }
```

### 12.7 Transfer Checklist

- [ ] Copy `css/base.css`, `css/fonts/`, and desired `css/skins/*.css` files
- [ ] Create shell page with your tabs, update `PREFIX` and `SKIN_LABELS`
- [ ] Create child pages with: skin stylesheet links, local `--var` aliases, theme sync script
- [ ] All colors use `var()` references — no hardcoded hex on shared surfaces
- [ ] All icons use Material Symbols names — no inline SVG
- [ ] Test both dark and light modes across all pages
- [ ] Test at least two skins to verify theme propagation
- [ ] Verify `localStorage` prefix doesn't collide with other projects on the same origin

### 12.8 Projects Using This Style System

| Project | Prefix | Tabs | Source |
| :--- | :--- | :--- | :--- |
| IM Benchmark | `im` | Plan → Deploy → Analyze → Profile → Report → Present | `~/workspace/im-benchmark` |
| Cluster Manager | `su` | Install → Network → Test → Monitor → Debug → Fabric → Present | `~/workspace/cluster-manager` |
| GPU Planner | `gp` | Plan → Compare → Network → Rack → TCO → BOM → Present | `~/workspace/gpu-planner` |

### 12.9 Sidebar Transfer Recipe (Any Project)

Use this when porting the shell to another product:

- [ ] Add `--side-nav-width` and `--side-nav-collapsed-width` CSS variables.
- [ ] Add `nav-side` and `nav-collapsed` body classes with matching layout rules.
- [ ] Offset shell content (`.shell-body`) by the same width variables.
- [ ] Convert side-mode tabs to flat nav rows (no pill/oval outlines).
- [ ] Add bottom utility controls with optional one-word labels in expanded mode.
- [ ] Hide labels automatically in collapsed mode.
- [ ] Add tab tooltips via `title` for concise behavior descriptions.
- [ ] Store layout/collapse state in project-prefixed localStorage keys.
- [ ] Keep top mode untouched so projects can switch layouts at runtime.

## 13) Recommended Styling Rules for Future Work

- Prefer `--ui-*` tokens for all new components.
- Keep controls and tables compact unless a section requires larger touch targets.
- Reuse existing badge/chip patterns for any new status labels.
- Match border radii: `12px` for panels, `10px` for cards/stat cards/tables, `8px` for buttons (base.css), `6px` for inputs/run buttons/selects, `999px` for pills/badges.
- Keep new colors semantic and tokenized — avoid hardcoded hex values when possible.
- New skins: copy an existing `css/skins/*.css` file and override all `--ui-*` and `--skin-*` variables for both dark and light. Add entry to `SKIN_LABELS` in `pages/index.html`.
- Icons: use Material Symbols names from https://fonts.google.com/icons — self-hosted font, no inline SVG, no CDN. Include the `@font-face` declaration in every page (see Section 4.4).
- New pages: follow the child page contract (Section 12.3) — include skin stylesheet, local CSS var aliases, and theme sync script.
- Use `localStorage` key prefix `su-` for all client-side state.
- Use `color-mix(in srgb, var(--ui-accent) N%, transparent)` for hover effects and accent-tinted backgrounds, not opacity or hardcoded rgba. This pattern adapts automatically to skin and theme changes.
- Log panels should show CLI equivalents alongside dashboard actions.
- Cards should always display the playbook/script path for CLI transparency.
- Dark mode is the default across all skins.
- Status colors (`--ok`, `--warn`, `--err`) remain consistent across all skins and should not be overridden by skin files.
- Every dashboard card must show its CLI equivalent (playbook path or script name) — the dashboard is a visual orchestrator, not an abstraction.
- Add `role="tab"` and `aria-selected` to tab-like controls, `role="dialog"` to modals, and `aria-label` to icon-only buttons.
- Page titles should include a Material Symbol icon at `16px` alongside the title text at `16px`.
- Body font size must be `13px` with `font-family: ui-sans-serif, system-ui, sans-serif` in child pages.
