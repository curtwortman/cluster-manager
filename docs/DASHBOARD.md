---
title: Dashboard Architecture & Recreation Guide
description: How the multi-tab dashboard, theming system, and API server work — and how to adapt them for new cluster projects
date: 2026-03-09
status: active
owner: scaleout-team
category: architecture
tags:
  - dashboard
  - theming
  - css
  - html
  - api
  - iframe
  - recreation
---

# Dashboard Architecture & Recreation Guide

This document explains the design decisions, file layout, theming system, and page structure that power the Scaleout Utilities dashboard. It follows the same patterns established in the IM Benchmark dashboard and can be used as a blueprint for similar multi-page tool dashboards.

## Table of Contents

1. [Design Philosophy](#design-philosophy)
2. [Architecture Overview](#architecture-overview)
3. [File Layout](#file-layout)
4. [Shell Page (index.html)](#shell-page)
5. [Theming System](#theming-system)
6. [Child Page Contract](#child-page-contract)
7. [Page-by-Page Reference](#page-by-page-reference)
8. [Adding a New Tab/Page](#adding-a-new-tab-page)
9. [Creating a New Skin](#creating-a-new-skin)

---

## Design Philosophy

- **Zero build step** — no bundler, no framework, no npm. Every page is a standalone `.html` file with inline `<style>` and `<script>`. Deploy by serving the directory.
- **Shell + iframe composition** — a fixed shell page (`index.html`) provides the header, tab bar, and theme controls. Each workflow tab is an independent page loaded in an `<iframe>`. Tabs can be developed and tested standalone.
- **Skin/theme separation** — a shared `css/base.css` defines structural layout using CSS custom properties. Skin files (`css/skins/*.css`) supply the color palette. A light/dark toggle switches palette variants within the same skin.
- **Ansible-native** — the dashboard maps directly to the runner scripts (`install.sh`, `network.sh`, etc.) and their modes, making the UI a visual orchestrator for the existing CLI workflow.

---

## Architecture Overview

```text
Browser
  ├── GET /dashboard → pages/index.html (shell)
  │     ├── <iframe src="install.html">    → pages/install.html
  │     ├── <iframe src="network.html">    → pages/network.html
  │     ├── <iframe src="test.html">       → pages/test.html
  │     ├── <iframe src="monitor.html">    → pages/monitor.html
  │     ├── <iframe src="debug.html">      → pages/debug.html
  │     ├── <iframe src="fabric.html">     → pages/fabric.html
  │     └── <iframe data-src="present.html"> → pages/present.html (lazy)
  │
  ├── GET /css/base.css                    → css/base.css
  ├── GET /css/skins/matte-dark.css        → css/skins/matte-dark.css
  └── GET/POST /api/*                      → API server
```

All requests go to a single origin. The API server routes:

| Path pattern | Source |
| :--- | :--- |
| `/`, `/dashboard` | `pages/index.html` |
| `/<page>.html` | `pages/<page>.html` |
| `/css/**` | `css/` directory (static) |
| `/api/**` | API handlers |

---

## File Layout

```text
scaleout-utils/
├── pages/                          # All HTML pages
│   ├── index.html                  # Shell: tabs + theme controls
│   ├── install.html                # Tab 1: install phase orchestrator
│   ├── network.html                # Tab 2: network/fabric management
│   ├── test.html                   # Tab 3: health checks + benchmarks
│   ├── monitor.html                # Tab 4: cluster monitoring
│   ├── debug.html                  # Tab 5: deep-dive diagnostics
│   ├── fabric.html                 # Tab 6: fabric discover → analyze → report
│   └── present.html                # Tab 7: executive slide presenter
│
├── css/
│   ├── base.css                    # Structural styles using --ui-* vars
│   ├── skins/                      # Color palette files
│   │   ├── matte-dark.css          # Default skin
│   │   ├── blue.css                # Corporate blue
│   │   ├── glass-dark.css          # Glassmorphism
│   │   ├── amber.css               # Warm amber
│   │   ├── minimal-monochrome.css  # Grayscale
│   │   └── soft-neutral-light.css  # Light neutral
│   └── fonts/
│       └── material-symbols-outlined.woff2
│
├── install.sh                      # CLI runner: Install
├── network.sh                      # CLI runner: Network
├── test.sh                         # CLI runner: Test
├── monitor.sh                      # CLI runner: Monitor
├── debug.sh                        # CLI runner: Debug
├── ops.sh                          # CLI runner: Operations
│
├── playbooks/                      # Ansible playbooks by domain
├── scripts/                        # Support scripts by domain
├── config/                         # Inventory + configuration
└── results/                        # Output directory
```

---

## Shell Page

`pages/index.html` is the orchestrating shell. It never contains business logic — only layout, tab switching, and theme management.

### Key responsibilities

1. **Fixed header** with app title, tab buttons (7 workflow stages), theme toggle, and skin dropdown
2. **Workflow arrows** (`→`) between tabs to communicate sequential phases
3. **Tab routing** — clicking a tab shows/hides `<div class="tab-panel">` containers
4. **Lazy loading** — the Present tab uses `data-src` to defer iframe loading until first visit
5. **Theme persistence** — stores `su-skin` and `su-theme` in `localStorage`
6. **Skin stylesheet swap** — dynamically changes the `<link id="skinStylesheet">` href

### Tab mapping

| Tab | Page | Runner | Icon |
| :--- | :--- | :--- | :--- |
| Install | `install.html` | `./install.sh` | `install_desktop` |
| Network | `network.html` | `./network.sh` | `lan` |
| Test | `test.html` | `./test.sh` | `science` |
| Monitor | `monitor.html` | `./monitor.sh` | `monitor_heart` |
| Debug | `debug.html` | `./debug.sh` | `bug_report` |
| Fabric | `fabric.html` | pipeline | `hub` |
| Present | `present.html` | — | `slideshow` |

---

## Theming System

The theming system has two independent axes:

| Axis | Attribute | localStorage key | Values |
| :--- | :--- | :--- | :--- |
| **Skin** | `data-skin` | `su-skin` | `matte-dark`, `blue`, `glass-dark`, `amber`, `minimal-monochrome`, `soft-neutral-light` |
| **Theme** | `data-theme` | `su-theme` | `dark`, `light` |

### CSS variable layers

```text
┌───────────────────────────────────────────┐
│  Skin file (e.g. css/skins/amber.css)     │  Defines all --ui-* and --skin-* values
│  Selector: :root[data-skin="amber"]       │  for dark mode, and
│            [data-skin="amber"]            │  [data-skin="amber"][data-theme="light"]
│            [data-theme="light"]           │  for light mode
├───────────────────────────────────────────┤
│  Base CSS (css/base.css)                  │  Consumes --ui-* and --skin-* variables
│  Structural layout, no hardcoded colors   │  to style .hero, .panel, button, input,
│                                           │  select, table, tabs, etc.
├───────────────────────────────────────────┤
│  Page inline <style>                      │  Page-specific classes referencing
│  Uses --ui-* via local aliases:           │  local vars that map to skin vars
│    --bg: var(--ui-bg, #fallback);         │
│    --panel: var(--skin-panel-bg, ...);    │
└───────────────────────────────────────────┘
```

### Core palette variables (`--ui-*`)

Every skin must define these:

| Variable | Purpose |
| :--- | :--- |
| `--ui-bg` | Page background |
| `--ui-bg-soft` | Subtle background (inputs, cards) |
| `--ui-panel` | Panel/card background |
| `--ui-line` | Borders and dividers |
| `--ui-text` | Primary text |
| `--ui-muted` | Secondary/disabled text |
| `--ui-accent` | Primary accent color |
| `--ui-header` | Heading text |
| `--ui-link` / `--ui-link-hover` | Link colors |
| `--ui-accent-soft` | Accent tint for headers |
| `--ui-shadow` | Box shadow |

### Skin-specific variables (`--skin-*`)

| Variable | Applies to |
| :--- | :--- |
| `--skin-btn-bg`, `--skin-btn-color`, `--skin-btn-border` | Primary buttons |
| `--skin-btn2-bg`, `--skin-btn2-color`, `--skin-btn2-border` | Secondary buttons |
| `--skin-tab-bg`, `--skin-tab-color`, `--skin-tab-border` | Inactive tabs |
| `--skin-tab-active-bg`, `--skin-tab-active-color`, `--skin-tab-active-border` | Active tab |
| `--skin-panel-bg` | Panel background |
| `--skin-hero-bg`, `--skin-hero-border` | Header bar |
| `--skin-input-bg`, `--skin-input-border`, `--skin-input-color` | Form inputs |
| `--skin-select-arrow` | Select dropdown arrow SVG |

---

## Child Page Contract

Each child page (loaded in an iframe) must follow this contract to inherit the shell's theme:

### 1. Include the skin stylesheet

```html
<head>
  <link rel="stylesheet" href="css/base.css" />
  <link rel="stylesheet" id="skinStylesheet" href="css/skins/matte-dark.css" />
</head>
```

### 2. Map local CSS vars to skin vars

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

### 3. Add the theme sync script

```html
<script>
  (function () {
    function applyTheme() {
      var skin = "matte-dark", theme = "dark";
      try { skin = localStorage.getItem("su-skin") || skin; } catch (_) {}
      try { theme = localStorage.getItem("su-theme") || theme; } catch (_) {}
      try {
        if (window.parent && window.parent !== window) {
          var pdoc = window.parent.document;
          skin = pdoc.documentElement.getAttribute("data-skin") || skin;
          theme = pdoc.documentElement.getAttribute("data-theme") || theme;
        }
      } catch (_) {}
      document.documentElement.setAttribute("data-skin", skin);
      document.documentElement.setAttribute("data-theme", theme);
      if (document.body) {
        document.body.setAttribute("data-skin", skin);
        document.body.setAttribute("data-theme", theme);
      }
      var link = document.getElementById("skinStylesheet");
      if (link) link.href = "css/skins/" + skin + ".css";
    }
    applyTheme();
    window.addEventListener("storage", applyTheme);
    window.addEventListener("DOMContentLoaded", function () {
      applyTheme();
      setInterval(applyTheme, 1000);
    });
  })();
</script>
```

**How theme propagation works:**

1. Shell writes `su-skin` and `su-theme` to `localStorage` on change.
2. Each child iframe reads these values on load and via 1-second poll.
3. The poll also reads `data-skin`/`data-theme` from the parent document (same-origin fast path).
4. The `storage` event provides instant sync for cross-tab changes.

---

## Page-by-Page Reference

### Install (`install.html`)

**Purpose**: Orchestrate the 12 install phases through a card grid UI.

| Component | Description |
| :--- | :--- |
| Inventory bar | Shows target inventory, node count, switch count |
| Phase grid | 12 cards — one per install phase with icon, description, playbook path |
| Status dots | idle (gray), running (amber pulse), done (green), error (red) |
| Run All button | Sequences through all phases |
| Log panel | Timestamped output log with CLI equivalents |

Each card maps directly to an `install.sh` mode and its corresponding playbook.

### Network (`network.html`)

**Purpose**: Manage fabric with mode-tab navigation.

| Component | Description |
| :--- | :--- |
| Stats bar | NIC count, switch count, RDMA status, fabric health |
| Mode tabs | Info, Discovery, Config, Metrics, Debug |
| Per-mode cards | Playbook descriptions for each network operation |
| Log panel | Command output |

### Test (`test.html`)

**Purpose**: Run health checks and benchmarks with pass/fail tracking.

| Component | Description |
| :--- | :--- |
| Stats bar | Health check count, IB BW, RCCL BW, AGFHC status |
| Health section | CPU, GPU, Network, AGFHC cards (green badges) |
| Benchmark section | IB, RCCL, Primus, Grok cards (blue badges) |
| Log panel | Test results |

### Monitor (`monitor.html`)

**Purpose**: Cluster-wide health dashboard.

| Component | Description |
| :--- | :--- |
| Stats bar | Nodes online, GPUs detected, avg temp, NICs up, total power |
| Monitor grid | 8 clickable cards — sys, GPU, IPMI, NIC, switch, Redfish, BIOS, logs |
| Log panel | Collection output |

### Debug (`debug.html`)

**Purpose**: Deep-dive diagnostic console.

| Component | Description |
| :--- | :--- |
| Domain grid | 6 cards — CPU, GPU, NIC, Switch, Fabric, RCCL |
| Script tags | Each card shows its constituent scripts |
| Log panel | Diagnostic output |

### Fabric (`fabric.html`)

**Purpose**: End-to-end fabric intelligence pipeline.

| Component | Description |
| :--- | :--- |
| Pipeline visualization | 4 clickable stages: Discover → Analyze → Report → Visualize |
| Stats bar | Nodes, switches, links, faults, rails |
| Topology map | ASCII/visual fabric topology (left panel) |
| Analysis findings | Color-coded validation results (right panel) |
| Export bar | Markdown, CSV, JSON export buttons |
| Present button | Builds slides and switches to Present tab |

### Present (`present.html`)

**Purpose**: Executive slide deck with keyboard navigation.

| Component | Description |
| :--- | :--- |
| Toolbar | Title, slide counter, prev/next, PDF print, PPTX export |
| Stage | Full-viewport slide renderer |
| Progress bar | Visual slide position indicator |
| Default slides | Title, Executive Summary, Infrastructure, Benchmarks, Recommendations, Decision |

Loads custom slides from `localStorage` (`su-present`) or falls back to built-in default deck.

---

## Adding a New Tab/Page

### Step 1: Create the page

Create `pages/newtab.html` following the [child page contract](#child-page-contract). Include skin stylesheet links, CSS variable aliases, theme sync script, and Material Symbols font face.

### Step 2: Add the tab button to the shell

In `pages/index.html`, add a button to `.hero-tabs`:

```html
<span class="workflow-arrow">→</span>
<button class="tab-btn" role="tab" data-tab="newtab">
  <span class="material-symbols-outlined" style="font-size:14px">icon_name</span>
  New Tab
</button>
```

### Step 3: Add the iframe panel

```html
<div id="panel-newtab" class="tab-panel hidden">
  <iframe class="tab-frame" src="newtab.html" id="frame-newtab"></iframe>
</div>
```

Use `data-src` instead of `src` for lazy loading (only loads when tab is first clicked).

### Step 4: Add the route to the API server

```python
if self.path in {"/newtab.html", "/newtab"}:
    self._serve_file(REPO_ROOT / "pages" / "newtab.html")
    return
```

---

## Creating a New Skin

1. Copy an existing skin file:

```bash
cp css/skins/matte-dark.css css/skins/my-skin.css
```

2. Change the selector and define both dark and light variants:

```css
:root[data-skin="my-skin"] {
  --ui-bg: #your-bg;
  --ui-panel: #your-panel;
  /* ... all --ui-* and --skin-* variables ... */
}

[data-skin="my-skin"][data-theme="light"] {
  --ui-bg: #your-light-bg;
  /* ... light mode overrides ... */
}
```

3. Register in `pages/index.html`:

```html
<button class="hero-skin-option" data-skin="my-skin">My Skin</button>
```

```javascript
var SKIN_LABELS = {
  // ...existing...
  "my-skin": "My Skin"
};
```

### Skin design checklist

- [ ] All `--ui-*` core variables defined
- [ ] All `--skin-*` element variables defined
- [ ] Light mode variant provided
- [ ] Sufficient contrast ratio (WCAG AA, 4.5:1)

---

## Design Patterns

### Workflow arrows in the tab bar

The shell uses `<span class="workflow-arrow">→</span>` between tab buttons to communicate sequential workflow stages.

### Iframe isolation

Each page is fully self-contained:
- Pages can be opened directly for standalone development
- JS errors in one page cannot affect other tabs
- Pages load lazily — iframe content only fetches when rendered

### Theme sync via polling

Cross-iframe theme sync uses a 1-second `setInterval` poll plus `storage` event listener. This is simpler than `postMessage` and works reliably across tabs.

### Local CSS variable aliases

Child pages define short aliases (`--bg`, `--panel`, `--accent`) mapping to longer skin variables. Fallback values ensure pages look correct without the skin stylesheet.

### Runner ↔ UI mapping

Every dashboard card maps directly to a runner script mode and its corresponding Ansible playbook. The card shows:
- **Icon** — Material Symbols Outlined
- **Name** — human-readable phase name
- **Description** — what it does
- **Playbook path** — the exact Ansible playbook or script

This ensures the dashboard is a transparent window into the CLI workflow, not a separate abstraction.

---

## Related

- [[../README]] — Project overview and full documentation map
- [[WORKFLOW]] — Workflow phases and architecture
- [[PRD]] — Product requirements and functional specification
- [[TELEMETRY_PRD]] — Grafana networking dashboard PRD
