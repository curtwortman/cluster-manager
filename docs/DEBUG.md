# Cluster Manager: Debugging Guide & Handbook

## Overview

This master handbook details the unified debugging workflow used to identify and resolve issues across the Cluster Manager environment. It serves as the central entry point for diagnosing health, configuration, and performance issues across Compute (CPU/GPU) and Network (NIC/Switch) subsystems.

The workflow is orchestrated by `debug.sh`, which triggers specific Ansible playbooks to collect data, validate configurations against baselines, and flag potential hardware or software failures.

## Usage - Running the Debug Suite

```bash
# Execute the full debug suite (Discovery + Checks)
./debug.sh

# The script performs the following phases:
# 1. Hardware Discovery (Inventory generation)
# 2. Basic Health Checks (Ping, SSH, Service status)
# 3. Component Diagnostics (CPU, GPU, NIC, Switch)
# 4. Global Analysis (Topology verification)
```

Logs and reports are generated in the `results/` directory, organized by hostname and timestamp.

---

## Detailed Debugging Workflow

The `debug.sh` wrapper orchestrates the following specialized diagnostics. Refer to the specific handbooks below for detailed interpretation of results (Symptom, Issue, Fix).

### Specialized Debug Handbooks

| Subsystem            | Guide                                | Focus Area                                                                     |
| :------------------- | :----------------------------------- | :----------------------------------------------------------------------------- |
| **Compute (CPU)**    | [`CPU_DEBUG.md`](CPU_DEBUG.md)       | BIOS settings, NUMA topology, Frequency jitter, cTDP profiles.                 |
| **Compute (GPU)**    | [`GPU_DEBUG.md`](GPU_DEBUG.md)       | AMD Instinct health, ROCm stack, PCIe/XGMI link status, Thermal throttling.    |
| **Network (NIC)**    | [`NIC_DEBUG.md`](NIC_DEBUG.md)       | Host networking, Ionic drivers, RDMA/RoCE transfers, Signal integrity (BER).   |
| **Network (Switch)** | [`SWITCH_DEBUG.md`](SWITCH_DEBUG.md) | SONiC OS capability, BGP routing, Congestion control (PFC/ECN), Drop counters. |

### Diagnostic Phases

#### Phase 1: Discovery & Baseline

Collects configuration to ensure all components are visible and reporting correctly.

- **Tools**: `sys_info.yaml`, `gpu_info.yaml`, `nic_info.yaml`, `switch_info.yaml`
- **Goal**: Verify inventory matches physical reality (cable map, component counts).

#### Phase 2: Metrics & Performance

Captures point-in-time performance indicators to identify degradation.

- **Tools**: `switch_metrics.yaml`, `nic_info.yaml --tags stats`
- **Goal**: Identify active congestion (drops, pauses) or error rate growth.

#### Phase 3: Root Cause Analysis (RCA)

Performs deep-dive logic to validate configuration against golden rules.

- **Tools**: `cpu_debug.yaml`, `gpu_debug.yaml`, `nic_debug.yaml`, `switch_debug.yaml`
- **Goal**: Output specific PASS/FAIL verdicts with actionable fix instructions.

---

## Troubleshooting References

- **Fabric Issues**: See [`FABRIC_DISCOVERY.md`](FABRIC_DISCOVERY.md) and [`FABRIC_ANALYZER.md`](FABRIC_ANALYZER.md) for help interpreting topology maps and identifying cabling errors.
- **SONiC CLI**: Refer to [`SONIC_COMMANDS.md`](SONIC_COMMANDS.md) for manual verification commands on switches.

## Interpreting Debug Results

- **Log Location**: Checks `results/<hostname>/` for detailed logs from each run.
- **Consolidated Summary**: `debug.sh` outputs a summary table at the end of execution. Look for `FAIL` or `WARN` indicators.
- **Common Failures**:
  - **PCIe Link Degradation**: Check `nic_debug.yaml` logs for link width/speed downgrades (e.g., x8 instead of x16).
  - **RDMA Connection Issues**: Check `ainic_debug.yaml` output for `GID` table errors or QP state issues.
  - **Packet Loss**: Correlate `switch_metrics.yaml` drop counters with application performance drops.

---

## GUI Requirements — Debug Summary Status

The Debug tab (`pages/debug.html`) SHALL provide an **elegant summary status view** for the four core diagnostic sections (CPU, GPU, NIC, Switch), surfacing test outcomes and details derived from the summary report logs produced by the debug playbooks.

### Purpose

- Give operators a single-pane view of diagnostic health across CPU, GPU, NIC, and Switch without opening logs.
- Display rollup status (PASS / WARN / FAIL / SKIP) per section and, on demand, the **test details** from the summary report (the same lines that appear in consolidated summary logs).

### Four-Section Summary

| Section | Playbook / Source | Summary Data |
| :--- | :--- | :--- |
| **CPU** | `playbooks/debug/cpu_debug.yaml` | `cpu_debug_summary` (or equivalent) — list of lines like `Phase N: <check>: PASS/WARN/FAIL - ...` |
| **GPU** | `playbooks/debug/gpu_debug.yaml` | `gpu_debug_summary` — phase/check lines with PASS/WARN/FAIL |
| **NIC** | `playbooks/debug/nic_debug.yaml` | `nic_debug_summary` — phase/check lines with PASS/WARN/FAIL |
| **Switch** | `playbooks/debug/switch_debug.yaml` | Per-host JSON: `results/switch_debug/<host>/switch_debug_summary.<timestamp>.json` with `all_checks`, `failed_checks`, `warning_checks`, `has_failures`, `has_warnings` |

Where playbooks do not yet write a summary JSON file, the GUI MAY consume the **detail log** (e.g. `*_debug_details.<timestamp>.log`) and parse lines matching `^(PASS|WARN|FAIL|SKIP) - .*` to build the list of test details.

### Status Display Requirements

1. **Section cards (4)**  
   One card per section: CPU, GPU, NIC, Switch. Each card SHALL show:
   - **Rollup status**: One of `PASS` (green), `WARN` (amber), `FAIL` (red), `SKIP` (muted), or `Not run` (neutral), derived from the presence of FAIL/WARN in that section’s summary.
   - **Counts** (when available): e.g. `PASS: n | WARN: n | FAIL: n`.
   - **Last run** (optional): Timestamp of the summary/log used (e.g. from JSON `timestamp` or log filename).

2. **Test details from summary report**  
   Each section card SHALL expose the **test details** from the summary report:
   - Either inline (expandable list under the card) or in a side panel/modal.
   - Each line SHALL be displayed as written in the summary (e.g. `Phase 1: Optical Health: PASS`, `Phase 2: BGP Sessions: WARN - ...`).
   - **Visual encoding**: Prefix or badge by outcome — green for PASS, amber for WARN, red for FAIL, muted for SKIP — so the list is scannable.

3. **Elegance and consistency**  
   - Use the existing dashboard theming (e.g. `--ui-*` / skin variables, Material Symbols where applicable).
   - Typography and spacing consistent with other tabs (e.g. Test tab status badges, Monitor grid).
   - No clutter: default to rollup + counts; details on expand or “View details” action.

4. **Data source and API**  
   - Summary data SHALL be read from the **results** directory (or from an API that serves the same). Path pattern: `results/<section>_debug/` (e.g. `results/switch_debug/<host>/switch_debug_summary.<timestamp>.json`).
   - If the dashboard is served with an API, a single endpoint (e.g. `GET /api/debug/summary`) MAY aggregate the latest summary JSONs for CPU, GPU, NIC, and Switch and return a unified payload for the four sections; the GUI then consumes this endpoint for the status view and test details.

### Example Payload (for Switch, from existing playbook)

The switch playbook already writes per-host JSON in this form; the GUI (or API) can use it as a reference for structure and naming:

```json
{
  "hostname": "switch01",
  "timestamp": "20260315_143022",
  "detail_log": "/path/to/results/switch_debug/switch01/switch_debug_details.20260315_143022.log",
  "has_failures": false,
  "has_warnings": true,
  "all_checks": [
    "Phase 1: Reload Reason: ...",
    "Phase 1: Optical Health: PASS",
    "Phase 2: BGP Sessions: WARN - ..."
  ],
  "failed_checks": [],
  "warning_checks": ["Phase 2: BGP Sessions: WARN - ..."]
}
```

CPU, GPU, and NIC summaries SHALL follow the same conceptual shape (list of check strings, PASS/WARN/FAIL/SKIP derivable from each line) so the GUI can render all four sections with one consistent component.

### Out of Scope (for this requirement)

- Fabric and RCCL diagnostics may remain as separate actions/cards without mandatory inclusion in the four-section summary status.
- Actual implementation of the API or file reader is left to the codebase; this section defines only the GUI requirements and the data semantics from summary report logs.
