# Scaleout Utilities — Product Requirements Document

> **Version**: 1.0
> **Last updated**: 2026-03-09

---

## 1. Purpose

Scaleout Utilities is a production-ready automation toolkit that manages the full lifecycle of AMD ROCm and AI-NIC (Pollara) clusters — from bare-metal provisioning through fabric diagnostics and performance benchmarking.

**Problem**: Deploying and operating large-scale AMD GPU clusters involves dozens of interdependent configuration steps across BIOS, OS, drivers, networking, and runtime tuning. Manual execution is error-prone, slow, and impossible to reproduce at scale.

**Solution**: A unified framework of Ansible playbooks and support scripts orchestrated by purpose-built runner scripts, producing standardized results and providing deep visibility into hardware and fabric health.

---

## 2. Target Audience

| Persona | Role | Primary Workflows |
| :--- | :--- | :--- |
| **Cluster Operator** | Day-to-day fleet management | Install, Monitor, Ops |
| **Network Engineer** | Fabric bring-up and troubleshooting | Network, Debug (NIC/Switch) |
| **Performance Engineer** | Benchmark validation and regression detection | Test, Debug (GPU) |
| **Site Reliability Engineer** | Health monitoring and incident response | Monitor, Debug, Ops |
| **Solutions Architect** | Cluster design and qualification | Test, Network (Discovery) |

---

## 3. Product Overview

### 3.1 Architecture

```text
                    ┌─────────────────────────────────────────────────┐
                    │               Runner Scripts                     │
                    │  install.sh  network.sh  test.sh  monitor.sh     │
                    │  debug.sh    ops.sh                              │
                    └────────────────────┬────────────────────────────┘
                                         │
                    ┌────────────────────▼────────────────────────────┐
                    │            Ansible Playbooks                     │
                    │  playbooks/{install,network,test,monitor,        │
                    │             debug,ops}/                          │
                    └────────────────────┬────────────────────────────┘
                                         │
                    ┌────────────────────▼────────────────────────────┐
                    │         Support Scripts (Python / Bash)          │
                    │  scripts/{install,network,rap,test,monitor,      │
                    │           debug}/                                │
                    └────────────────────┬────────────────────────────┘
                                         │
                    ┌────────────────────▼────────────────────────────┐
                    │              Target Cluster                      │
                    │  node_servers · switch_servers · bmc_servers     │
                    └─────────────────────────────────────────────────┘
                                         │
                                         ▼
                                    results/
```

### 3.2 Design Principles

- **Idempotent**: Every playbook can be re-run safely without side effects.
- **Modular**: Each runner script maps to a domain; each mode within a runner maps to a specific playbook.
- **Composable**: Modes can run individually or chained via `all`.
- **Observable**: All output lands in `results/` with consistent structure and timestamps.
- **Scale-aware**: Inventory-driven execution via Ansible, supporting 1 to 3,000+ nodes with the same playbooks.

---

## 4. Workflow Phases

```text
SETUP ──→ INSTALL ──→ NETWORK ──→ TEST ──→ MONITOR ──→ DEBUG
  ↑                                                       │
  └───────────── Continuous Operations (ops.sh) ──────────┘
```

| Phase | Runner | Purpose |
| :--- | :--- | :--- |
| **Setup** | `setup.sh` | Bootstrap venv, install dependencies, generate inventory |
| **Install** | `install.sh` | Full-stack provisioning: OS, ROCm, AI-NIC, networking libs |
| **Network** | `network.sh` | Fabric discovery, switch config, RDMA tuning |
| **Test** | `test.sh` | Health checks (CPU/GPU/Net) and benchmarks (IB/RCCL) |
| **Monitor** | `monitor.sh` | Inventory, health, and telemetry collection |
| **Debug** | `debug.sh` | Deep-dive diagnostics for CPU, GPU, NIC, and switches |
| **Ops** | `ops.sh` | Maintenance: shell commands, file sync, reboots, power mgmt |

---

## 5. Functional Requirements

### 5.1 Setup (`setup.sh`)

| ID | Requirement | Priority |
| :--- | :--- | :--- |
| S-01 | Create and activate a Python virtual environment with all dependencies from `requirements.txt` | P0 |
| S-02 | Install system packages: `sshpass`, `ipmitool`, `python3-venv` | P0 |
| S-03 | Generate default `config/inventory.ini` with `node_servers` group | P0 |
| S-04 | Create `.env` file with `PROJECT`, `RESULTS_DIR`, `CONFIG_DIR` | P0 |
| S-05 | Register the `ap` smart alias (via `.project_rc`) for running `ansible-playbook` from any directory | P0 |

### 5.2 Install (`install.sh`)

| ID | Requirement | Priority |
| :--- | :--- | :--- |
| I-01 | System updates and essential packages (`update`, `packages`) | P0 |
| I-02 | User account creation and SSH key setup (`user`) | P0 |
| I-03 | GRUB configuration for IOMMU, hugepages, and PCIe tuning (`grub`) | P0 |
| I-04 | NVMe RAID and filesystem configuration (`nvme`) | P1 |
| I-05 | ROCm stack installation from AMD repositories (`rocm`) | P0 |
| I-06 | AI-NIC (Pollara) driver and firmware installation (`ainic`) | P0 |
| I-07 | AI-NIC firmware upgrade path (`ainic` upgrade variant) | P1 |
| I-08 | Network library stack: UCX, OpenMPI, RCCL (`networking`) | P0 |
| I-09 | Server-level configuration: hostname, DNS, NTP (`server`) | P1 |
| I-10 | RDMA Auto-Provisioning (RAP) systemd service: ACS, QoS, PFC, DCQCN, ulimits (`rap`) | P0 |
| I-11 | Prometheus exporters for GPU, NIC, and node metrics (`metrics`) | P1 |
| I-12 | Runtime performance tuning: CPU governor, NUMA, IRQ affinity (`perf`) | P0 |
| I-13 | Full ordered deployment via `all` mode | P0 |
| I-14 | Redfish-based out-of-band operations: OS install, BIOS update, BMC update, firmware (`redfish_*`) | P1 |

### 5.3 Network (`network.sh`)

| ID | Requirement | Priority |
| :--- | :--- | :--- |
| N-01 | NIC and switch information gathering (`info`) | P0 |
| N-02 | Automated fabric topology discovery and mapping (`discovery`) | P0 |
| N-03 | SONiC/Mellanox switch configuration from YAML spec (`config`) | P0 |
| N-04 | Switch telemetry and metrics collection (`metrics`) | P1 |
| N-05 | Network and fabric diagnostics (`debug`) | P0 |
| N-06 | Fabric analysis: fault detection, consistency checks, reporting (`fabric_analyzer.py`, `fabric_check.py`, `fabric_report.py`) | P0 |
| N-07 | Switch config comparison: running vs golden (`switch_compare.py`) | P1 |
| N-08 | Connection breakdown and RDMA/TCP analysis | P2 |

### 5.4 Test (`test.sh`)

| ID | Requirement | Priority |
| :--- | :--- | :--- |
| T-01 | CPU health checks: core counts, frequencies, governor validation (`cpu`) | P0 |
| T-02 | GPU health checks: device visibility, memory, thermals, PCIe link width (`gpu`) | P0 |
| T-03 | Network health checks: NIC status, link state, RDMA readiness (`net`) | P0 |
| T-04 | AMD GPU Fabric Health Check — AGFHC (`agfhc`) | P0 |
| T-05 | InfiniBand pairwise bandwidth and latency benchmarks (`ib`) | P0 |
| T-06 | RCCL collective communication benchmarks: all-reduce, all-gather (`rccl`) | P0 |
| T-07 | RCCL result visualization and plotting (`plot-rccl.py`) | P1 |
| T-08 | Full-stack pairwise IB sweep with aggregated results (`run_ib_all.sh`) | P0 |
| T-09 | Primus and Grok workload benchmarks (`primus`, `grok`) | P2 |

### 5.5 Monitor (`monitor.sh`)

| ID | Requirement | Priority |
| :--- | :--- | :--- |
| M-01 | System inventory: hostname, OS, kernel, CPU, memory (`sys`) | P0 |
| M-02 | GPU inventory and status: device list, utilization, temperature (`gpu`) | P0 |
| M-03 | IPMI sensor data collection (`ipmi`) | P1 |
| M-04 | NIC and switch status collection (`net`, `switch`) | P0 |
| M-05 | Redfish out-of-band data: power, fan mode, event logs (`redfish_*`) | P1 |
| M-06 | BIOS settings comparison across nodes (`compare_bios.py`) | P1 |
| M-07 | Log aggregation and parsing (`logs`) | P2 |
| M-08 | HuggingFace model cache scan (`hf_scan`) | P2 |

### 5.6 Debug (`debug.sh`)

| ID | Requirement | Priority |
| :--- | :--- | :--- |
| D-01 | CPU diagnostics: topology, C-states, frequency, NUMA health (`cpu`) | P0 |
| D-02 | GPU diagnostics: PCIe link, VRAM, RAS errors, interconnect topology (`gpu`) | P0 |
| D-03 | NIC diagnostics: driver state, firmware, RDMA counters, carrier check (`nic`) | P0 |
| D-04 | Switch diagnostics: SONiC and Cisco CLI-based port/route/BGP analysis (`switch`) | P0 |
| D-05 | Fabric-level diagnostics: end-to-end path validation (`fabric`) | P1 |
| D-06 | RCCL diagnostics: environment, topology detection, hang analysis (`rccl_diag.sh`) | P1 |

### 5.7 Operations (`ops.sh`)

| ID | Requirement | Priority |
| :--- | :--- | :--- |
| O-01 | Execute arbitrary shell commands across nodes (`shell`) | P0 |
| O-02 | File synchronization: push files to nodes (`sync`, `rsync`, `scp`) | P0 |
| O-03 | Controlled reboot and shutdown (`reboot`) | P0 |
| O-04 | IPMI power management: power on/off/cycle (`power`) | P1 |
| O-05 | Host reachability check (`ping`) | P0 |
| O-06 | History and log archival (`archive`) | P2 |
| O-07 | Password management for user accounts | P2 |

---

## 6. Configuration

### 6.1 Inventory (`config/inventory.ini`)

Three primary host groups drive all playbook targeting:

| Group | Purpose |
| :--- | :--- |
| `[node_servers]` | Compute and AI nodes (primary target for most workflows) |
| `[switch_servers]` | Managed network switches (SONiC or Cisco) |
| `[bmc_servers]` | Baseboard Management Controllers for out-of-band operations |

### 6.2 Environment (`.env`)

| Variable | Purpose |
| :--- | :--- |
| `PROJECT` | Project identifier (`scaleout-utils`) |
| `RESULTS_DIR` | Root directory for all output (`results/`) |
| `CONFIG_DIR` | Configuration directory (`config/`) |

### 6.3 Switch Configuration (`config/switch_config_spec.yaml`)

Declarative YAML schema defining per-switch and global settings: VLANs, interfaces, BGP peers, QoS policies, PFC, and DCQCN parameters. Consumed by `switch_config.py` to generate device-specific SONiC configurations.

### 6.4 BIOS Reference (`config/bios-goldenfile.json`)

Golden BIOS configuration used by `compare_bios.py` to detect drift across nodes.

---

## 7. Key Components

### 7.1 Runner Scripts

Each runner follows a consistent pattern:

```text
./runner.sh [mode] [-- extra-ansible-args]
```

- **Mode selection**: Maps to one or more Ansible playbooks.
- **`all` mode**: Runs the full sequence, skipping destructive modes (`reboot`, `config`) for safety.
- **Pass-through args**: Everything after `--` is forwarded to `ansible-playbook` (e.g., `--limit`, `--tags`, `-e`).

### 7.2 Smart Alias (`ap`)

Defined in `.project_rc` and injected into the venv activation script. Wraps `ansible-playbook` to:
- Automatically resolve paths relative to the project root.
- Allow running playbooks from any subdirectory.

### 7.3 RDMA Auto-Provisioning (RAP)

A systemd oneshot service that runs at boot to apply:
- PCIe ACS disable (`disable_acs.sh`)
- RoCE QoS and PFC configuration (`qos_config_pfc.sh`, `qos_cfg.sh`)
- DCQCN congestion control (`dcqcn_config.sh`)
- Resource limits (`set_ulimits.sh`)

### 7.4 Fabric Discovery Engine

`scripts/network/fabric_discovery.py` is the core topology mapping tool. It:
- Discovers LLDP neighbors across all nodes and switches.
- Builds a graph of host-to-switch and switch-to-switch connections.
- Identifies multi-rail topology (e.g., 8 NICs × 8 switches per node).
- Outputs structured topology data consumed by the analyzer, checker, and dashboard.

### 7.5 Fabric Analysis Pipeline

```text
fabric_discovery.py ──→ fabric_analyzer.py ──→ fabric_report.py
                                │
                                ├──→ fabric_check.py (validation)
                                └──→ fabric_dashboard.py (visualization)
```

---

## 8. Results and Outputs

All playbooks write to `results/` with a consistent directory structure:

| Path | Contents |
| :--- | :--- |
| `results/networking/` | Fabric discovery data, topology maps, NIC info |
| `results/test/` | Benchmark results: IB bandwidth/latency, RCCL performance |
| `results/switch_config/` | Generated switch configurations and diffs |
| `results/monitor/` | System inventories, GPU status, IPMI data |
| `results/debug/` | Diagnostic dumps, register reads, log extracts |

---

## 9. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Orchestration** | Ansible (inventory, playbooks, roles, tags) |
| **Scripting** | Python 3 (fabric, analysis, reporting), Bash (install, test, tuning) |
| **GPU** | AMD ROCm, `amd-smi`, RCCL, AGFHC |
| **Networking** | UCX, OpenMPI, RDMA perftest, RoCE, InfiniBand |
| **AI-NIC** | Pollara drivers, firmware, udev rules |
| **Switches** | SONiC CLI, Cisco IOS, LLDP |
| **Out-of-band** | Redfish API, IPMI (`ipmitool`) |
| **Monitoring** | Prometheus exporters (amdgpu, amdnic, node, sonic) |
| **Visualization** | matplotlib (RCCL plots), fabric dashboard |
| **Dependencies** | `ansible`, `requests`, `jinja2`, `pyyaml`, `pandas`, `matplotlib` |

---

## 10. Scale Targets

| Metric | Current | Design Target |
| :--- | :--- | :--- |
| Compute nodes | 9 | 3,125 |
| GPUs per node | 8 | 8 |
| Total GPUs | 72 | 25,000 |
| NICs per node | 8 | 8 |
| Switches | 10 | 500+ |
| Ports per switch | 64 | 64 |

---

## 11. Project Structure

```text
scaleout-utils/
├── setup.sh                        # Environment bootstrap
├── install.sh                      # Installation runner
├── network.sh                      # Network/fabric runner
├── test.sh                         # Validation/benchmark runner
├── monitor.sh                      # Monitoring runner
├── debug.sh                        # Debug runner
├── ops.sh                          # Operations runner
├── ansible.cfg                     # Ansible configuration
├── .project_rc                     # Smart 'ap' alias definition
├── requirements.txt                # Python dependencies
├── .env                            # Environment variables (generated)
│
├── config/                         # Configuration files
│   ├── inventory.ini               # Active Ansible inventory (symlink)
│   ├── local-inventory.ini         # Default generated inventory
│   ├── switch_config_spec.yaml     # Switch configuration schema
│   ├── bios-goldenfile.json        # BIOS reference configuration
│   └── bios-delta-attributes.json  # BIOS delta overrides
│
├── playbooks/                      # Ansible playbooks by domain
│   ├── install/                    # Provisioning (20+ playbooks)
│   ├── network/                    # Fabric and switch management
│   ├── test/                       # Health checks and benchmarks
│   ├── monitor/                    # Inventory and telemetry
│   ├── debug/                      # Deep-dive diagnostics
│   └── ops/                        # Maintenance operations
│
├── scripts/                        # Support scripts by domain
│   ├── install/                    # Install helpers (ainic, rocm, mpi)
│   ├── network/                    # Fabric discovery, switch config, tuning
│   ├── rap/                        # RDMA Auto-Provisioning scripts
│   ├── test/                       # Benchmark runners and plotters
│   ├── monitor/                    # System and BIOS summary tools
│   └── debug/                      # CPU, GPU, NIC, switch diagnostics
│
├── docs/                           # Documentation (23 guides)
│   ├── INSTALL.md                  # Installation guide
│   ├── TEST.md                     # Testing and validation guide
│   ├── DEBUG.md                    # Troubleshooting methodology
│   ├── ANSIBLE.md                  # Ansible best practices
│   ├── FABRIC_DISCOVERY.md         # Topology mapping guide
│   ├── SWITCH_*.md                 # Switch configuration and management
│   ├── AINIC_*.md                  # AI-NIC installation and diagnostics
│   ├── GPU_DEBUG.md                # GPU diagnostic reference
│   ├── NIC_DEBUG.md                # Network diagnostic reference
│   ├── CPU_DEBUG.md                # CPU diagnostic reference
│   └── TELEMETRY_PRD.md           # Grafana dashboard PRD
│
└── results/                        # Output directory (timestamped)
    ├── networking/                 # Fabric discovery and topology
    ├── test/                       # Benchmark results
    ├── switch_config/              # Generated switch configs
    ├── monitor/                    # Inventories and status
    └── debug/                      # Diagnostic dumps
```

---

## 12. Documentation Map

| Document | Scope |
| :--- | :--- |
| [`README.md`](../README.md) | Project overview and quick start |
| [`docs/INSTALL.md`](INSTALL.md) | Full installation guide |
| [`docs/TEST.md`](TEST.md) | Testing and benchmarking guide |
| [`docs/DEBUG.md`](DEBUG.md) | Troubleshooting methodology |
| [`docs/ANSIBLE.md`](ANSIBLE.md) | Ansible usage patterns and tips |
| [`docs/FABRIC_DISCOVERY.md`](FABRIC_DISCOVERY.md) | Fabric topology mapping |
| [`docs/FABRIC_ANALYZER.md`](FABRIC_ANALYZER.md) | Fabric fault analysis |
| [`docs/SWITCH_GUIDE.md`](SWITCH_GUIDE.md) | Multi-rail fabric design |
| [`docs/SWITCH_CONFIG.md`](SWITCH_CONFIG.md) | Switch configuration automation |
| [`docs/SWITCH_CONFIG_SPEC.md`](SWITCH_CONFIG_SPEC.md) | YAML schema reference |
| [`docs/SWITCH_COMPARE.md`](SWITCH_COMPARE.md) | Config drift detection |
| [`docs/SWITCH_DEBUG.md`](SWITCH_DEBUG.md) | Switch diagnostic procedures |
| [`docs/AINIC_INSTALL.md`](AINIC_INSTALL.md) | Pollara NIC setup |
| [`docs/AINIC_UPGRADE.md`](AINIC_UPGRADE.md) | NIC firmware upgrade |
| [`docs/AINIC_DIAGNOSTICS.md`](AINIC_DIAGNOSTICS.md) | NIC diagnostic reference |
| [`docs/AINIC_TEST.md`](AINIC_TEST.md) | NIC validation tests |
| [`docs/GPU_DEBUG.md`](GPU_DEBUG.md) | GPU troubleshooting |
| [`docs/NIC_DEBUG.md`](NIC_DEBUG.md) | Network troubleshooting |
| [`docs/CPU_DEBUG.md`](CPU_DEBUG.md) | CPU troubleshooting |
| [`docs/TELEMETRY_PRD.md`](TELEMETRY_PRD.md) | Grafana dashboard PRD |

---

## 13. Implementation Status

| Component | Status | Notes |
| :--- | :--- | :--- |
| Setup (`setup.sh`) | Done | Venv, deps, inventory generation |
| Install — System | Done | Updates, packages, user, grub, nvme, server |
| Install — ROCm | Done | AMD repo-based installation |
| Install — AI-NIC | Done | Driver install and firmware upgrade |
| Install — Networking | Done | UCX, OpenMPI, RCCL build from source |
| Install — RAP | Done | Systemd service with QoS/PFC/DCQCN |
| Install — Metrics | Done | Prometheus exporters |
| Install — Perf | Done | CPU governor, NUMA, IRQ tuning |
| Install — Redfish | Done | OS install, BIOS/BMC update |
| Network — Info | Done | NIC and switch inventory |
| Network — Discovery | Done | Fabric topology mapping |
| Network — Config | Done | SONiC switch config generation |
| Network — Analysis | Done | Fault detection, consistency checks, reports |
| Network — Dashboard | Done | Fabric visualization |
| Test — Health Checks | Done | CPU, GPU, Net, AGFHC |
| Test — IB Benchmarks | Done | Pairwise bandwidth and latency |
| Test — RCCL Benchmarks | Done | All-reduce, all-gather |
| Test — Plotting | Done | matplotlib RCCL visualization |
| Monitor — System | Done | Inventory and status collection |
| Monitor — BIOS | Done | Cross-node comparison |
| Monitor — Redfish | Done | Power, fans, event logs |
| Debug — All domains | Done | CPU, GPU, NIC, Switch, Fabric |
| Ops — All modes | Done | Shell, sync, reboot, power, archive |
| Telemetry Dashboard | Planned | Grafana agent-based dashboard (see TELEMETRY_PRD) |

---

## 14. Related

- [`README.md`](../README.md) — Quick start and overview
- [`docs/TELEMETRY_PRD.md`](TELEMETRY_PRD.md) — Grafana networking dashboard PRD
- [`project-instructions.md`](../project-instructions.md) — Coding standards and conventions
