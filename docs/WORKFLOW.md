---
title: Workflow & Architecture Guide
description: End-to-end cluster lifecycle workflow — from bare-metal provisioning through fabric validation, executive presentation, and continuous operations
date: 2026-03-09
status: active
owner: scaleout-team
category: architecture
tags:
  - workflow
  - architecture
  - dashboard
  - fabric
  - validation
  - e2e
---

# Workflow & Architecture Guide

This document describes the complete cluster lifecycle workflow — from initial provisioning through network configuration, validation testing, health monitoring, deep diagnostics, fabric intelligence, and executive presentation — and how the dashboard orchestrates each phase.

## Table of Contents

1. [Scope](#scope)
2. [Dashboard Workflow](#dashboard-workflow)
3. [System Architecture](#system-architecture)
4. [Execution Pipeline](#execution-pipeline)
5. [Data Flow](#data-flow)
6. [Fabric Intelligence Pipeline](#fabric-intelligence-pipeline)

Related documentation:

- [[PRD]] — Product requirements and functional specification
- [[DASHBOARD]] — Dashboard architecture, theming, and recreation guide
- [[INSTALL]] — Full installation guide
- [[TEST]] — Testing and benchmarking guide
- [[DEBUG]] — Troubleshooting methodology
- [[FABRIC_DISCOVERY]] — Fabric topology mapping
- [[FABRIC_ANALYZER]] — Fabric fault analysis
- [[TELEMETRY_PRD]] — Grafana networking dashboard PRD
- [[../README]] — Project overview and documentation map

---

## Scope

Scaleout Utilities automates the full lifecycle of AMD ROCm and AI-NIC (Pollara) clusters:

| Scope | What | Triggered by |
| :--- | :--- | :--- |
| **Provisioning** | OS, drivers, ROCm, AI-NIC, networking libraries, tuning | Engineer via dashboard or `./install.sh` |
| **Networking** | Fabric discovery, switch config, RDMA tuning | Engineer via dashboard or `./network.sh` |
| **Validation** | Health checks (CPU/GPU/Net), benchmarks (IB/RCCL/AGFHC) | Engineer via dashboard or `./test.sh` |
| **Monitoring** | System inventory, GPU status, IPMI, Redfish telemetry | Continuous or on-demand via `./monitor.sh` |
| **Diagnostics** | Deep-dive CPU, GPU, NIC, switch, fabric analysis | Incident response via `./debug.sh` |
| **Fabric Intel** | Discover → Analyze → Report → Visualize | Engineer via dashboard or CLI pipeline |
| **Presentation** | Executive slide deck from cluster validation results | Dashboard Present tab |

---

## Dashboard Workflow

The unified dashboard (`pages/index.html`) implements a seven-phase workflow, each mapped to a tab:

```text
INSTALL ──→ NETWORK ──→ TEST ──→ MONITOR ──→ DEBUG ──→ FABRIC ──→ PRESENT
  ↑                                                                   │
  └─────────────────── Continuous Operations ─────────────────────────┘
```

### Phase 1: Install

**Tab**: Install | **Page**: `pages/install.html` | **Runner**: `./install.sh`

Full-stack deployment from bare metal to production-ready.

| Activity | Description |
| :--- | :--- |
| System Update | `apt update/upgrade` across all nodes |
| GRUB Config | IOMMU, hugepages, PCIe tuning |
| Packages | Essential system packages and dependencies |
| Server Setup | Hostname, DNS, NTP, system-level config |
| NVMe Config | NVMe RAID and filesystem configuration |
| User Setup | User accounts, SSH keys, sudoers |
| ROCm Stack | AMD ROCm driver and runtime installation |
| Networking Stack | Build UCX, OpenMPI, RCCL from source |
| AI-NIC Drivers | Pollara AI-NIC driver and firmware upgrade |
| Metrics Exporters | Prometheus exporters for GPU, NIC, node |
| Performance Tuning | CPU governor, NUMA, IRQ affinity |
| RAP Service | RDMA Auto-Provisioning: ACS, QoS, PFC, DCQCN |

**Output**: Fully provisioned cluster nodes with ROCm, networking stack, and RDMA configuration.

### Phase 2: Network

**Tab**: Network | **Page**: `pages/network.html` | **Runner**: `./network.sh`

Fabric management with five operating modes.

| Mode | Description |
| :--- | :--- |
| Info | NIC and switch inventory collection |
| Discovery | Automated LLDP fabric topology detection |
| Config | SONiC/Mellanox switch configuration from YAML spec |
| Metrics | Switch port counters and transceiver telemetry |
| Debug | NIC and switch diagnostic deep-dive |

**Output**: Fabric topology data, switch configurations, NIC inventories in `results/networking/`.

### Phase 3: Test

**Tab**: Test | **Page**: `pages/test.html` | **Runner**: `./test.sh`

Health checks and performance benchmarks.

| Category | Tests |
| :--- | :--- |
| Health Checks | CPU (cores, governor), GPU (visibility, thermals, PCIe), Network (NIC, RDMA) |
| AGFHC | AMD GPU Fabric Health Check — comprehensive interconnect test |
| IB Benchmark | Pairwise InfiniBand bandwidth and latency across all node pairs |
| RCCL Benchmark | Collective communication — all-reduce, all-gather performance |
| Workloads | Primus and Grok large-scale model benchmarks |

**Output**: Test results and benchmark data in `results/test/`.

### Phase 4: Monitor

**Tab**: Monitor | **Page**: `pages/monitor.html` | **Runner**: `./monitor.sh`

Cluster-wide health monitoring and inventory.

| Source | Data Collected |
| :--- | :--- |
| System Inventory | Hostname, OS, kernel, CPU, memory, disk |
| GPU Status | Device list, utilization, temperature, VRAM, PCIe |
| IPMI Sensors | Temperatures, voltages, fan speeds |
| NIC Status | Link state, speed, firmware, RDMA readiness |
| Switch Status | Port health, BGP, LLDP neighbors, errors |
| Redfish / BMC | Power consumption, fan mode, event logs |
| BIOS Compare | Cross-node BIOS settings comparison |

**Output**: Cluster inventories and health snapshots in `results/monitor/`.

### Phase 5: Debug

**Tab**: Debug | **Page**: `pages/debug.html` | **Runner**: `./debug.sh`

Deep-dive diagnostics for incident response and troubleshooting.

| Domain | Scope |
| :--- | :--- |
| CPU | Topology, C-states, frequency, NUMA health |
| GPU | PCIe link, VRAM, RAS errors, interconnect, thermal throttling |
| NIC | Driver state, firmware, RDMA counters, carrier, AI-NIC tests |
| Switch | SONiC and Cisco — port errors, BGP, routes, FEC, optics |
| Fabric | End-to-end path validation via fabric re-discovery |
| RCCL | Environment validation, topology detection, hang analysis |

**Output**: Diagnostic dumps and summaries in `results/debug/`.

### Phase 6: Fabric

**Tab**: Fabric | **Page**: `pages/fabric.html` | **Pipeline**: Discover → Analyze → Report → Visualize

End-to-end fabric intelligence pipeline — the culmination of network discovery and analysis into actionable reports.

| Stage | Script | Purpose |
| :--- | :--- | :--- |
| Discover | `fabric_discovery.py` | LLDP neighbor scan, topology graph construction |
| Analyze | `fabric_analyzer.py` + `fabric_check.py` | Fault detection, consistency validation |
| Report | `fabric_report.py` | Structured report generation (Markdown, CSV, JSON) |
| Visualize | `fabric_dashboard.py` | Interactive topology visualization |

**Output**: Fabric topology map, analysis findings, health report, exportable artifacts.

### Phase 7: Present

**Tab**: Present | **Page**: `pages/present.html` | **Entry**: Fabric tab "Present" button

Executive-ready slide deck for cluster readiness reviews — designed for Lead Architect + Exec audience to drive procurement approval and operational sign-off.

| Slide | Content |
| :--- | :--- |
| Title | Report name, date, cluster scope |
| Executive Summary | 4 KPI cards — Nodes, GPUs, NICs, Fabric Health |
| Infrastructure Validation | Per-check table with pass/fail status |
| Performance Benchmarks | IB, RCCL, AGFHC results vs baselines |
| Recommendations | Action items based on validation outcomes |
| Decision | Production approval / defer CTA with next steps |

**Controls**: Keyboard navigation (←/→/Space), PDF print (Ctrl+P), PPTX export (PptxGenJS + html2canvas).

**Output**: Live walkthrough deck + downloadable PDF/PPTX for offline distribution.

---

## System Architecture

```text
┌─────────────────────────────────────────────────────────────────────┐
│              Unified Dashboard (pages/index.html)                   │
│   ┌─────────┬─────────┬──────┬─────────┬───────┬────────┬────────┐│
│   │ Install │ Network │ Test │ Monitor │ Debug │ Fabric │Present ││
│   │ iframe  │ iframe  │iframe│ iframe  │ iframe│ iframe │ iframe ││
│   └─────────┴─────────┴──────┴─────────┴───────┴────────┴────────┘│
│   Theme controls: skin selector + dark/light toggle                │
│   http://host:8787/dashboard                                       │
└────────────────────────────┬────────────────────────────────────────┘
                             │ same-origin HTTP
┌────────────────────────────▼────────────────────────────────────────┐
│                      API Server                                     │
│                                                                     │
│   Static routing:                                                   │
│     /dashboard → pages/index.html                                  │
│     /<page>.html → pages/<page>.html                               │
│     /css/** → css/ (base.css, skins/, fonts/)                      │
│                                                                     │
│   REST API:                                                         │
│     POST /api/install/run        Run an install phase               │
│     GET  /api/install/status     Phase completion status             │
│     POST /api/network/run        Run a network mode                 │
│     POST /api/test/run           Run a test suite                   │
│     GET  /api/monitor/collect    Trigger monitor collection          │
│     POST /api/debug/run          Run a debug domain                 │
│     GET  /api/fabric/discover    Trigger fabric discovery            │
│     GET  /api/fabric/report      Get fabric report                  │
│     GET  /api/health             Server health check                 │
└────────────────────────────┬────────────────────────────────────────┘
                             │ calls
┌────────────────────────────▼────────────────────────────────────────┐
│                    Runner Scripts                                    │
│                                                                     │
│   install.sh [mode]  → ansible-playbook playbooks/install/*.yaml   │
│   network.sh [mode]  → ansible-playbook playbooks/network/*.yaml   │
│   test.sh [mode]     → ansible-playbook playbooks/test/*.yaml      │
│   monitor.sh [mode]  → ansible-playbook playbooks/monitor/*.yaml   │
│   debug.sh [mode]    → ansible-playbook playbooks/debug/*.yaml     │
│   ops.sh [mode]      → ansible-playbook playbooks/ops/*.yaml       │
└────────────────────────────┬────────────────────────────────────────┘
                             │ orchestrates
┌────────────────────────────▼────────────────────────────────────────┐
│                 Ansible Playbooks                                    │
│                                                                     │
│   playbooks/install/  (12 playbooks)                               │
│   playbooks/network/  (8 playbooks)                                │
│   playbooks/test/     (8 playbooks)                                │
│   playbooks/monitor/  (8 playbooks)                                │
│   playbooks/debug/    (5 playbooks)                                │
│   playbooks/ops/      (10 playbooks)                               │
│                                                                     │
│   → scripts/install/  (Python/Bash install helpers)                │
│   → scripts/network/  (fabric discovery, switch config, tuning)    │
│   → scripts/rap/      (RDMA Auto-Provisioning)                     │
│   → scripts/test/     (benchmark runners, plotters)                │
│   → scripts/monitor/  (system/BIOS summary tools)                 │
│   → scripts/debug/    (CPU/GPU/NIC/switch diagnostics)             │
└────────────────────────────┬────────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────────┐
│                    Target Cluster                                    │
│                                                                     │
│   [node_servers]    — Compute/AI nodes (ROCm, GPUs, NICs)          │
│   [switch_servers]  — Managed switches (SONiC, Cisco)              │
│   [bmc_servers]     — BMC management (Redfish, IPMI)               │
│                                                                     │
│   Defined in: config/inventory.ini                                 │
└─────────────────────────────────────────────────────────────────────┘
```

### Technology Stack

| Layer | Technology | Notes |
| :--- | :--- | :--- |
| Dashboard | Vanilla HTML/CSS/JS | Zero build step, no framework, no npm |
| Theming | CSS custom properties + skin files | 6 skins, dark/light toggle, see [[DASHBOARD]] |
| Composition | Shell page + iframes | Each tab is a standalone page |
| Orchestration | Ansible | Inventory-driven, idempotent, tags for partial runs |
| Scripting | Python 3 + Bash | Fabric analysis, summaries, install/test helpers |
| GPU Stack | AMD ROCm, amd-smi, RCCL | GPU runtime and collective communication |
| Networking | UCX, OpenMPI, RDMA perftest | High-performance networking |
| AI-NIC | Pollara drivers, firmware, udev | AMD AI-NIC management |
| Switches | SONiC CLI, Cisco IOS, LLDP | Switch configuration and discovery |
| Out-of-band | Redfish API, IPMI | BMC management |
| Monitoring | Prometheus exporters | amdgpu, amdnic, node, sonic |
| Client state | `localStorage` | Theme prefs, presentation data |
| Presentation | PptxGenJS + html2canvas | PPTX export from slide HTML |

---

## Execution Pipeline

When a phase is triggered from the dashboard or CLI, the following chain runs:

```text
Dashboard UI
    │
    ├── POST /api/{domain}/run { phase: "rocm" }
    │
    ▼
API Server
    │
    ├── Builds CLI command: ./install.sh rocm
    │
    ▼
Runner Script (install.sh)
    │
    ├── Resolves mode → playbook mapping:
    │     rocm → playbooks/install/rocm_install.yaml
    │
    ├── ansible-playbook playbooks/install/rocm_install.yaml
    │     │
    │     ├── Targets: [node_servers] from config/inventory.ini
    │     ├── Executes tasks across all nodes in parallel
    │     └── Calls support scripts as needed
    │
    └── Results → results/ directory
```

### Runner Pattern

All six runner scripts follow the same pattern:

```bash
./runner.sh [mode] [-- extra-ansible-args]
```

| Runner | Modes | Default |
| :--- | :--- | :--- |
| `install.sh` | update, grub, packages, server, nvme, user, rocm, networking, ainic, metrics, perf, rap, all | all |
| `network.sh` | info, discovery, config, metrics, debug, all | all |
| `test.sh` | cpu, gpu, net, agfhc, ib, rccl, primus, grok, all | all |
| `monitor.sh` | sys, gpu, ipmi, net, switch, logs, all | all |
| `debug.sh` | cpu, gpu, nic, switch, fabric, all | all |
| `ops.sh` | shell, sync, rsync, scp, reboot, archive, ping, power, all | all |

Safety: `all` mode skips destructive operations (`reboot` in ops, `config` in network).

---

## Data Flow

```text
config/inventory.ini
        │
        ▼
┌─── Runner Scripts ───────────────────────────────────────┐
│                                                           │
│   install.sh ──→ playbooks/install/ ──→ Provisioned      │
│   network.sh ──→ playbooks/network/ ──→ Configured       │
│   test.sh    ──→ playbooks/test/    ──→ Validated        │
│   monitor.sh ──→ playbooks/monitor/ ──→ Inventoried      │
│   debug.sh   ──→ playbooks/debug/   ──→ Diagnosed        │
│   ops.sh     ──→ playbooks/ops/     ──→ Maintained       │
│                                                           │
└──────────────────────┬────────────────────────────────────┘
                       │
                       ▼
              results/ directory
              ├── networking/    ← fabric topology, NIC info
              ├── test/          ← IB, RCCL, health check results
              ├── switch_config/ ← generated switch configs
              ├── monitor/       ← system inventories, GPU status
              └── debug/         ← diagnostic dumps
                       │
                       ▼
              Fabric Pipeline
              ├── fabric_discovery.py  → topology graph
              ├── fabric_analyzer.py   → fault analysis
              ├── fabric_check.py      → consistency validation
              ├── fabric_report.py     → structured report
              └── fabric_dashboard.py  → visualization
                       │
                       ▼
              Present Tab
              └── Slide deck → PDF / PPTX export
```

### Artifact Summary

| Artifact | Producer | Consumer |
| :--- | :--- | :--- |
| `config/inventory.ini` | Engineer (manual) | All runner scripts via Ansible |
| `config/switch_config_spec.yaml` | Engineer (manual) | `switch_config.py` |
| `config/bios-goldenfile.json` | Engineer (manual) | `compare_bios.py` |
| `results/networking/*` | `network.sh`, fabric pipeline | Fabric tab, Monitor tab |
| `results/test/*` | `test.sh` | Test tab, Present tab |
| `results/switch_config/*` | `switch_config.py` | Network tab |
| `results/monitor/*` | `monitor.sh` | Monitor tab |
| `results/debug/*` | `debug.sh` | Debug tab |
| `su-present` (localStorage) | Fabric tab (slide builder) | Present tab (slide renderer) |
| `su-skin` / `su-theme` (localStorage) | Dashboard shell | All child pages |

---

## Fabric Intelligence Pipeline

The Fabric tab implements a specialized four-stage pipeline that synthesizes network discovery into actionable intelligence:

```text
                  fabric_discovery.py
                        │
                        ▼
                  Topology Graph
              (nodes, switches, links)
                        │
            ┌───────────┼───────────┐
            │           │           │
            ▼           ▼           ▼
    fabric_analyzer.py  fabric_check.py  fabric_graph.py
    (fault detection)   (consistency)    (graph analysis)
            │           │           │
            └───────────┼───────────┘
                        │
                        ▼
                fabric_report.py
              (Markdown / CSV / JSON)
                        │
                        ▼
              fabric_dashboard.py
              (interactive visualization)
                        │
                        ▼
                  Present Tab
              (executive slide deck)
```

### Discovery Phase

`fabric_discovery.py` performs:
1. LLDP neighbor discovery across all nodes and switches
2. Graph construction of host-to-switch and switch-to-switch links
3. Multi-rail topology identification (e.g., 8 NICs × N switches per node)
4. Structured output of topology data for downstream consumers

### Analysis Phase

`fabric_analyzer.py` detects:
- Missing or unexpected LLDP neighbors
- Link speed mismatches across rails
- Switch firmware version inconsistencies
- Port error rate anomalies

`fabric_check.py` validates:
- Topology matches expected multi-rail design
- All expected host-to-switch links are present
- No orphaned or dangling connections
- BGP session health (where applicable)

### Report Phase

`fabric_report.py` generates:
- Markdown summary with findings and recommendations
- CSV export of per-link health data
- JSON topology snapshot for programmatic consumption

### Presentation Phase

The Fabric tab's "Present" button:
1. Serializes findings into `localStorage` (`su-present`)
2. Switches the parent dashboard to the Present tab
3. Renders an executive-ready slide deck with KPIs, validation tables, benchmarks, and decision CTAs

---

## Related

- [[../README]] — Project overview and documentation map
- [[PRD]] — Product requirements and functional specification
- [[DASHBOARD]] — Dashboard architecture, theming, recreation guide
- [[INSTALL]] — Full installation guide
- [[TEST]] — Testing and benchmarking guide
- [[DEBUG]] — Troubleshooting methodology
- [[FABRIC_DISCOVERY]] — Fabric topology mapping
- [[FABRIC_ANALYZER]] — Fabric fault analysis
- [[TELEMETRY_PRD]] — Grafana networking dashboard PRD
