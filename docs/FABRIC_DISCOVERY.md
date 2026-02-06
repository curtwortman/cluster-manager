# Fabric Discovery Documentation

Objective: Network Topology Discovery & Analytics for HPC Fabrics

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Components](#components)
- [Quick Start](#quick-start)
- [Output Files](#output-files)
- [Configuration](#configuration)
- [Advanced Features](#advanced-features)
- [Troubleshooting](#troubleshooting)

---

## Overview

The **Fabric Discovery** toolset provides comprehensive network topology discovery and health analytics for HPC clusters with SONiC-based Ethernet fabrics. It automatically discovers multi-tier topologies, validates fabric health, and generates actionable reports.

### Key Capabilities

- **Automated Discovery**: Collects LLDP, interface status, and error counters from all devices
- **Multi-Tier Topology**: Automatically identifies Host → Leaf → Spine → Superspine hierarchies
- **Rail-Aware Analytics**: Tracks multi-rail connections and validates balance
- **Dynamic Rules Generation**: Auto-discovers fabric patterns and creates validation specifications
- **Health Validation**: Detects link failures, speed mismatches, rail imbalances, port errors
- **Rich Visualizations**: Interactive HTML dashboards with topology graphs and connection matrices
- **Multi-Format Export**: JSON, CSV, Markdown, HTML, DOT

---

## Architecture

The toolset is organized into three main Python scripts that form a processing pipeline:

```text

┌─────────────────────────────────────────┐
│        fabric_discovery.yaml            │
│          (Ansible Playbook)             │
└────────────────────┬────────────────────┘
                     │
        ┌────────────┴────────────┐
        │                         │
        ▼                         ▼
┌───────────────┐          ┌──────────────┐
│   Ubuntu      │          │   SONiC      │
│   Servers     │          │   Switches   │
│               │          │              │
│ • lldpcli     │          │ • show lldp  │
│ • ip -j addr  │          │ • show int   │
└───────┬───────┘          └──────┬───────┘
        │                         │
        │     sonic_parser.py     │
        │            ▼            │
        └────────────┬────────────┘
                     │
                     ▼
            ┌────────────────┐
            │   hostvars     │
            │    (JSON)      │
            └───────┬────────┘
                    │
                    ▼
          ╔═══════════════════════╗
          ║ fabric_discovery.py   ║  ← Discovery & Aggregation
          ╚══════════┬════════════╝
                     │
         ┌───────────┴────────────────────┐
         │                                │
         ▼                                ▼
  fabric_topology.json           fabric_rules.yaml
  (Source of Truth)               (Dynamic Specs)
         │
         ▼
  ╔═══════════════════════╗
  ║  fabric_analyzer.py   ║  ← Intelligence & Validation
  ╚══════════┬════════════╝
             │
             ▼
  fabric_validation.json
  (Validation Results)
             │
             ▼
  ╔═══════════════════════╗
  ║  fabric_report.py     ║  ← Report Generation
  ╚══════════┬════════════╝
             │
    ┌────────┴──────────┐
    ▼                   ▼
Reports (MD/CSV/DOT)  Dashboard (HTML)
```

---

## Components

### 1. `fabric_discovery.py` - Core Discovery Engine

**Purpose**: Discovers fabric topology, generates source of truth, and dynamic validation rules

**Responsibilities**:

- Load and normalize data from Ansible hostvars
- Build fabric graph (devices and links)
- Assign device roles (leaf, spine, superspine, host)
- Detect rail mappings and IP patterns
- Auto-discover MTU, Speed, and FEC settings from switches
- Generate `fabric_topology.json` (source of truth)
- Generate `fabric_rules.yaml` (dynamic validation specifications)

**Key Functions**:

- `analyze_fabric()` - Main topology construction
- `generate_dynamic_rules()` - Auto-generates validation specs
- `validate_fabric()` - Basic health checks (link status, speed)

**Inputs**:

- `results/fabric_discovery/raw_data/hostvars_dump.json`

**Outputs**:

- `fabric_topology.json` - Complete topology model
- `fabric_rules.yaml` - Auto-generated validation rules

**Usage**:

```bash
python3 scripts/networking/fabric_discovery.py \
  --input results/fabric_discovery/raw_data/hostvars_dump.json \
  --output-dir results/fabric_discovery/
```

### 2. `fabric_analyzer.py` - Intelligence & Validation Engine

**Purpose**: Deep validation and analysis against design specifications

**Responsibilities**:

- Load topology from `fabric_topology.json`
- Load validation rules from `fabric_rules.yaml`
- Perform comprehensive validation checks:
  - Connectivity validation (expected link counts)
  - Physical layer validation (speed, FEC, errors)
  - Topology consistency (Topology graph rules)
  - Capacity analysis (oversubscription)
  - Rail balance analysis
  - Architecture & Multi-Plane consistency
  - BGP session validation (Establishment and AS alignment)
  - Congestion management audit (PFC/ECN configuration)
  - Missing link diagnosis and remediation
  - Intelligent Cable Swap Analysis (Minimum Graph Difference)
- Generate validation results JSON

**Key Classes**:

- `FabricModel` - Data model wrapper
- `FabricDesignSpec` - Validation rules loader
- `FabricValidator` - Main validation engine

**Validation Checks**:

1. **Connectivity**: Expected vs actual link counts
2. **Physical Layer**: Speed/FEC mismatches, port errors
3. **Topology**: Leaf-spine link patterns, rail topology
4. **Capacity**: Uplink/downlink ratio, oversubscription
5. **Balance**: Host distribution across leaves
6. **BGP**: Routing session health and session count
7. **Congestion**: PFC/DCQCN configuration audit
8. **Remediation**: Intelligent cable swap plans (MGD)

**Inputs**:

- `fabric_topology.json`
- `fabric_rules.yaml` (optional, uses defaults if missing)

**Outputs**:

- `fabric_validation.json` - Structured validation results

**Usage**:

```bash
python3 scripts/fabric_analyzer.py \
  --features results/fabric_discovery/fabric_topology.json \
  --output-dir results/fabric_discovery/
```

### 3. `fabric_report.py` - Report Generator

**Purpose**: Generate all user-facing reports from topology and validation data

**Responsibilities**:

- Load topology and validation JSON files
- Generate markdown reports (summary, validation, topology)
- Generate CSV exports (inventory, links, connections, issues, port_errors, health_score)
- Generate DOT topology diagrams
- Does NOT perform analysis - pure reporting

**Report Types**:

#### Markdown Reports:

- **fabric_summary.md** (Discovery Report):
  - Executive summary with health metrics
  - Key statistics (devices, links, rails, errors)
  - Critical issues list
  - Connection matrices (switch-to-switch, host-to-leaf)
  - Rail balance tables
  - Port error details

- **fabric_validation.md** (Validation Report):
  - Fabric efficiency metrics
  - Validation checks summary table
  - Topology validation details
  - Physical layer findings
  - Missing links analysis with remediation
  - Cable swap recommendations
  - Architecture & rail topology
  - Capacity & oversubscription
  - IP configuration validation
  - BGP and congestion audits
  - Prioritized action checklist

- **fabric_topology.md** (Topology Details):
  - Comprehensive topology breakdown
  - Leaf-spine link patterns
  - Spine-superspine mappings
  - Per-host connection patterns

#### CSV Exports (in `exports/`)

- `devices.csv` - Device inventory
- `links.csv` - All fabric links
- `connections.csv` - Point-to-point connections
- `issues.csv` - Detected issues
- `port_errors.csv` - Port-level error counters
- `health_score.csv` - Health metrics breakdown

#### Graphviz Diagrams:

- `fabric_topology.dot` - Visual topology diagram

**Inputs**:

- `fabric_topology.json`
- `fabric_validation.json`

**Outputs**:

- All markdown, CSV, and DOT files

**Usage**:

```bash
python3 scripts/networking/fabric_report.py \
  --topology results/fabric_discovery/fabric_topology.json \
  --validation results/fabric_discovery/fabric_validation.json \
  --output-dir results/fabric_discovery/
```

---

## Quick Start

### 1. Run the Complete Pipeline

```bash
cd /path/to/scaleout-utils
ansible-playbook -i config/inventory.ini fabric_discovery.yaml
```

This executes the full pipeline:

1. Collects data from hosts and switches
2. Runs `fabric_discovery.py` to build topology
3. Runs `fabric_analyzer.py` to validate fabric
4. Runs `fabric_report.py` to generate all reports
5. Runs `fabric_dashboard.py` to create interactive HTML

### 2. Review Results

```bash
# Quick health check
cat results/fabric_discovery/fabric_summary.md

# Detailed validation
cat results/fabric_discovery/fabric_validation.md

# Open dashboard
xdg-open results/fabric_discovery/fabric_dashboard.html
```

---

## Output Files

### Primary Outputs

| File                     | Type     | Generated By        | Description                                     |
| ------------------------ | -------- | ------------------- | ----------------------------------------------- |
| `fabric_topology.json`   | JSON     | fabric_discovery.py | Source of truth - complete topology model       |
| `fabric_rules.yaml`      | YAML     | fabric_discovery.py | Auto-generated validation specifications        |
| `fabric_validation.json` | JSON     | fabric_analyzer.py  | Structured validation results                   |
| `fabric_summary.md`      | Markdown | fabric_report.py    | Executive summary report                        |
| `fabric_validation.md`   | Markdown | fabric_report.py    | Detailed validation report with recommendations |
| `fabric_topology.md`     | Markdown | fabric_report.py    | Granular topology breakdown                     |
| `fabric_dashboard.html`  | HTML     | fabric_dashboard.py | Interactive web dashboard                       |

### CSV Exports

All located in `results/fabric_discovery/exports/`:

| File               | Description      | Columns                                                                              |
| ------------------ | ---------------- | ------------------------------------------------------------------------------------ |
| `devices.csv`      | Device inventory | Device, Role, Management_IP, Tier                                                    |
| `links.csv`        | All links        | Link_ID, Source, Source_Port, Target, Target_Port, Speed, Status, Health, Rail, Type |
| `connections.csv`  | P2P connections  | a_node, a_port, a_portname, a_type, z_node, z_port, z_portname, z_type               |
| `issues.csv`       | Detected issues  | Issue_Type, Description, Severity, Device                                            |
| `port_errors.csv`  | Port errors      | Device, Port, RX_ERR, TX_ERR, RX_DRP, TX_DRP, Total_Errors                           |
| `health_score.csv` | Health metrics   | Category, Metric, Value, Status, Description                                         |

---

## Configuration

### `fabric_rules.yaml` Structure

Auto-generated on first run, can be customized:

```yaml

validation_rules:
  # GLOBAL - Network-wide settings
  global:
    transport_mode: uec # Transport: uec, roce_lossless, roce_lossy
    mtu: 9100 # Auto-discovered from switches
    speed: "400G" # Auto-discovered from links
    fec: "rs" # Auto-discovered from switches
    host_nics: 10 # Average NICs per host
    total_host_links: 72 # Total host-switch links
    total_switch_links: 144 # Total inter-switch links

  # NODES - Discovered device counts
  nodes:
    hosts: 9
    leaves: 4
    spines: 4
    superspines: 2

  # LINKS - Expected link counts per connection type
  links:
    leaf_spine_l1: 8 # Links from L1 leaves to spines
    leaf_spine_l2: 10 # Links from L2 leaves to spines
    spine_superspine: 18 # Links from spines to superspines
    hosts_per_leaf: 4 # Expected hosts per leaf

  # RAILS - Expected definition of rails
  rails:
    groups: 2 # Number of rail groups

    # Rail Alignment - Grouping of RDMA devices by network rail
    alignment:
      Rail1: [ionic_4, ionic_5, ionic_7, ionic_8]
      Rail2: [ionic_0, ionic_1, ionic_2, ionic_3]

    # Rail Balance - Host distribution rules across leaf switches
    balance:
      allowed_host_counts: [4, 5]
      enforce_balance: true

  # ERROR THRESHOLDS - Validation criteria for physical layer
  error_thresholds:
    symbol_errors: 0
    crc_errors: 0
    flaps: 5

  # IP PATTERN - Expected IP addressing scheme
  ip_pattern: "172.<RailSubnet>.<LeafGroup>.<HostID>"

  # RDMA SUBNETS - Mapping of RDMA devices to IP subnets
  rdma_subnets:
    ionic_0: 1
    ionic_1: 225
    # ...

  # TOPOLOGY - Port range definitions for switch interconnections
  topology:
    leaf_spine_ports:
      l1_s1: { start: 256, end: 288, step: 4 }
      l1_s2: { start: 312, end: 344, step: 4 }
      # ...

  # HOST EXCEPTIONS - Hosts to exclude from validation
  host_exceptions:
    problem-host-01: ignore # Exclude from all checks
    maintenance-host-02: warning # Downgrade errors to warnings
```

### Customization Example

To adapt for a different fabric design:

```yaml

# Custom fabric with 6 ports to each spine

links:
  leaf_spine_l1: 6 # Changed from 8
  leaf_spine_l2: 6 # Changed from 10

topology:
  leaf_spine_ports:
    l1_s1: { start: 128, end: 152, step: 4 } # Custom port range
```

---

## Advanced Features

### Dynamic Rule Generation

`fabric_discovery.py` automatically:

- Detects primary link speed (most common)
- Discovers MTU and FEC settings from switches
- Calculates expected link counts from actual topology
- Identifies rail alignment from switch naming
- Generates IP address patterns
- Maps RDMA devices to subnets

### Rail Detection

Rails are identified by:

1. Switch naming convention (Rail1-L1, Rail2-S1, etc.)
2. RDMA device connectivity patterns
3. IP subnet analysis

### Health Scoring

```text

Health % = (Healthy Links / Total Links) * 100

Healthy Link Criteria:

- Status: UP
- No RX/TX errors
- No drops
- Speed matches expected
- FEC configured correctly
```

### Validation Flow

```text

fabric_discovery.py
    ↓ Discovers topology
    ↓ Generates fabric_rules.yaml
    ↓
fabric_analyzer.py
    ↓ Loads fabric_rules.yaml
    ↓ Validates against specifications
    ↓ Generates fabric_validation.json
    ↓
fabric_report.py
    ↓ Loads topology + validation
    ↓ Generates all reports
```

---

## Troubleshooting

### Missing Links

**Symptom**: Validation report shows missing links

**Diagnosis**:

1. Check `fabric_summary.md` Critical Issues section
2. Review `fabric_validation.md` Missing Links section
3. Look for "Admin Up, Oper Down" (physical issue) vs "Admin Down" (config issue)

**Resolution**:

- Physical issues: Check cables, transceivers
- Config issues: Enable ports with `config interface startup <port>`

### Incorrect Rail Balance

**Symptom**: ⚠️ Imbalanced shown in Rail Balance section

**Diagnosis**:

1. Check `fabric_summary.md` Rail Balance table
2. Verify `fabric_rules.yaml` alignment section matches actual cabling

**Resolution**:

- Review `fabric_validation.md` Cable Swap Analysis
- Physical cable swaps may be needed

### Speed Mismatches

**Symptom**: Speed Mismatch warnings

**Resolution**:

```bash
# On switch with mismatch
config interface speed Ethernet<X> 400000
```

### BGP Session Failures

**Symptom**: BGP sessions in `Idle` or `Active` state (not `Established`)

**Diagnosis**:

1. Check `fabric_validation.md` BGP Configuration section
2. Run `vtysh -c 'show ip bgp summary'` on the switch

**Resolution**:

- Check IP connectivity between peers
- Verify AS numbers in `fabric_rules.yaml` match switch config

### PFC/Congestion Issues

**Symptom**: Warnings in Congestion Audit section

**Resolution**:

- Ensure PFC is disabled for UEC mode
- Verify ECN thresholds match design specs

### Custom Topology Not Recognized

**Issue**: Validation errors for non-standard topology

**Resolution**:
Edit `fabric_rules.yaml` to match your design:

```yaml

links:
  leaf_spine_l1: <your_count>
  hosts_per_leaf: <your_count>
```

---

## Integration

### Continuous Monitoring

```bash
# Cron job for daily health checks
0 6 * * * cd /path/to/scaleout-utils && \
  ansible-playbook -i config/iansible-playbook playbooks/networking/fabric_discovery.yaml --tags validatel -s "Fabric Health Report" admin@example.com < results/fabric_discovery/fabric_summary.md
```

### CI/CD Integration

```yaml

# GitLab CI example

fabric_validation:
  script:
    - ansible-playbook playbooks/networking/fabric_discovery.yaml --tags discovery.yaml
    - python3 -c "import json; data=json.load(open('results/fabric_discovery/fabric_topology.json')); exit(1 if data['summary']['critical'] > 0 else 0)"
  artifacts:
    paths:
      - results/fabric_discovery/
```

---

## Best Practices

1. **Version Control**: Keep `fabric_rules.yaml` in git to track topology changes
2. **Baseline**: Save `fabric_topology.json` after initial deployment as baseline
3. **Regular Runs**: Schedule discovery daily to catch issues early
4. **Exception Handling**: Use `host_exceptions` for planned maintenance
5. **Documentation**: Keep topology diagrams updated with each change

---

## See Also

- [FABRIC_ANALYZER.md](FABRIC_ANALYZER.md) - Deep dive into validation engine
- [fabric_discovery.yaml](fabric_discovery.yaml) - Ansible playbook details
- [fabric_rules.yaml](results/fabric_discovery/fabric_rules.yaml) - Validation specifications
