# Fabric Discovery Documentation

**Network Topology Discovery & Analytics for HPC Fabrics**

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Quick Start](#quick-start)
- [Usage Examples](#usage-examples)
- [Output Files Details](#output-files-details)
- [Advanced Analytics](#advanced-analytics)
- [Troubleshooting](#troubleshooting)
- [Integration Examples](#integration-examples)
- [Best Practices](#best-practices)
- [FAQ](#faq)

---

## Overview

The **Fabric Discovery** toolset provides comprehensive network topology discovery and health analytics for HPC clusters with SONiC-based Ethernet fabrics. It replicates core functionality of commercial tools like NVIDIA UFM, Topograph, and NEO Network Map while remaining fully open-source and customizable.

### Key Capabilities

- **Automated Discovery**: Collects LLDP, interface status, and error counters from all devices
- **Multi-Tier Topology**: Automatically identifies Host → Leaf → Spine → Superspine hierarchies
- **Rail-Aware Analytics**: Tracks multi-rail connections and validates balance
- **Health Validation**: Detects link failures, speed mismatches, duplicate rail landings, port errors
- **Rich Visualizations**: Interactive HTML dashboards with status indicators, connection matrices, and heatmaps
- **Multi-Format Export**: JSON, CSV (5 files), Markdown, HTML, DOT, ASCII

---

## Features

### Discovery & Collection

| Feature | Description | Data Source |
|---------|-------------|-------------|
| **Host Discovery** | IPs, interfaces, LLDP neighbors, Deep NIC Stats (FEC, Bad Packets) | `ip -j addr`, `lldpcli`, `nicctl` |
| **Switch Discovery** | Interface status, counters, LLDP neighbors | SONiC CLI commands |
| **Automatic Role Detection** | Identifies Leaf/Spine/Superspine based on naming | Inventory groups + patterns |
| **Rail Mapping** | Assigns rail IDs to host NICs | Interface enumeration |
| **Link Deduplication** | Consolidates bidirectional links and merges LLDP details | fabric_analyzer.py |

### Health & Validation

| Check | Description | Severity |
|-------|-------------|----------|
| **Link Status** | Detects down/failed links (Red/Green indicators) | 🔴 Critical |
| **Deep NIC Health** | Monitors FEC Uncorrectable, Rx/Tx Bad packets on Hosts | 🔴 Critical |
| **Switch Errors** | Aggregates RX/TX errors and drops from Switch counters | 🔴 Critical |
| **Speed Mismatch** | Finds asymmetric speed reporting across link endpoints | 🟡 Warning |
| **Duplicate Rail Landing** | Detects multiple rails from same host on same leaf (detects Split Rail) | 🟡 Warning |
| **Rail Balance** | Validates even distribution of host connections | 🟡 Warning |
| **RDMA Consistency** | Ensures interfaces map to correct RDMA devices across hosts | 🟡 Warning |
| **Congestion Audit** | (v2.0) Validates ECN vs PFC thresholds and Headroom | 🟡 Warning |
| **Topology Architecture** | (v2.0) Detects Rail-Only vs Leaf-Spine | ℹ️ Info |
| **Physical Consistency** | (v2.0) Checks RS-FEC mode and Pre-FEC BER (using Symbol Errors) | 🔴 Critical |

### Visualization & Export

| Format | File | Description | Primary Use Case |
|--------|------|-------------|------------------|
| **HTML Dashboard** | `fabric_dashboard.html` | Interactive graph, connection matrices, rail heatmap with info summary | Daily health monitoring |
| **Summary Report** | `fabric_summary.md` | Executive report with matrices and detailed audits | Team sharing, reports |
| **Topology Details** | `fabric_topology.md` | Granular topology breakdown, port mappings, and per-host patterns | Deep dive investigation |
| **Validation Recommendations**| `fabric_validation.md`| Logic-driven recommendations and remediation guidance | Advanced troubleshooting |
| **JSON Topology** | `topology.json` | Complete structured model (Source of Truth) | API integration |
| **CSV Suite** | `exports/*.csv` | 7 files: devices, links, issues, port_errors, connections, health_score, missing_links | Excel/CMDB analysis |
| **Graphviz DOT** | `fabric_topology.dot` | Graph diagram source | Printed diagrams |


---

## Architecture

```
┌─────────────────────────────────────────┐
│          fabric_discovery.yaml          │
│            (Ansible Playbook)           │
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
│ • nicctl      │          │ • show int   │
│ • ip -j addr  │          │              │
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
          scripts/fabric_discovery.py ◄─── (Main Aggregator & Reporter)
                    │
        ┌───────────┴────────────────────────────┐
        │                                        │
        ▼                                        ▼
  topology.json                          Reports & Dashboard
(Source of Truth)                 (Summary, Details, HTML, CSVs)
        │
        ▼
  scripts/fabric_analyzer.py ◄────────── (Intelligence Engine)
        │
        ▼
  fabric_validation.md
(Deep Dive Intelligence)
```

---

## Requirements

### Control Node
- Python 3.8+
- Ansible 2.9+
- Python packages: `pandas`, `tabulate`, `networkx` (optional for advanced graph ops)

### Managed Nodes
- **Servers**: Ubuntu 20.04/22.04 LTS, `lldpd` service, `nicctl` (proprietary tool, optional)
- **Switches**: SONiC OS, `lldp` enabled

### Inventory Setup

Ensure your `config/inventory.ini` has two groups:

```ini
[ubuntu_servers]
node01 ansible_host=10.1.1.1
node02 ansible_host=10.1.1.2
# ... more hosts

[switch_servers]
Rail1-L1 ansible_host=10.2.1.1
Rail1-S1 ansible_host=10.2.2.1
SSP1 ansible_host=10.2.3.1
# ... more switches
```

**Naming Conventions** (for auto-role detection):
- Leaf switches: `*-L*` or `*leaf*`
- Spine switches: `*-S*` or `*spine*`
- Superspine switches: `*SSP*` or `*superspine*`

---

---

## Quick Start

### 1. Run Discovery

```bash
cd /path/to/scaleout-utils
ansible-playbook -i config/inventory.ini fabric_discovery.yaml
```

**Expected Output:**
```
PLAY [Discovery on Linux Nodes] ************************************************
ok: [node01]
ok: [node02]
...

PLAY [Discovery on Switches] ***************************************************
ok: [Rail1-L1]
ok: [Rail1-S1]
...

PLAY [Aggregate, Analyze and Visualize] ***************************************
TASK [Execute Advanced Fabric Analytics Engine] *******************************
Loading fabric data...
Analyzing topology...
Validating fabric health...
Generating reports...
Fabric analysis complete!
Statistics:
   • Devices: 13
   • Links: 48
   • Health: 98.5%
   • Issues: 1
   • Port Errors: 3
```

### 2. Review Results

**Quick Health Check:**
```bash
cat results/fabric_discovery/fabric_summary.md
```

**Interactive Dashboard:**
```bash
# Open in browser
xdg-open results/fabric_discovery/fabric_dashboard.html
# Or on macOS:
open results/fabric_discovery/fabric_dashboard.html
```



---

## Usage Examples

### Example 1: Daily Health Monitoring

**Scenario**: Quick daily check for fabric issues

```bash
# Run discovery
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# Check health score
grep "Health" results/fabric_discovery/fabric_summary.md
```

**Sample Output:**
```markdown
## Overall Health
- ✅ **47** healthy links (97.9%)
- ⚠️ **1** warnings (2.1%)
- ❌ **0** critical issues (0.0%)
```

### Example 2: Troubleshooting Link Issues

**Scenario**: Identify and fix a reported connectivity problem

```bash
# Run discovery
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# Check critical issues
grep "Critical Issues" results/fabric_discovery/fabric_summary.md -A 10
```

**Sample Output:**
```markdown
## Critical Issues (2)
| # | Issue | Severity |
|---|-------|----------|
| 1 | ❌ Link Down: Rail1-L1:Ethernet0<->node01:enp1s0 | 🔴 Critical |
| 2 | ⚠️ Speed Mismatch: Rail1-S1<->SSP1: Asymmetric speeds ['200000', '100000'] | 🟡 Warning |
```

**Remediation:**
1. Check physical cable on Rail1-L1 port Ethernet0
2. Verify speed configuration on Rail1-S1 and SSP1 (set both to 200G)

### Example 3: Cable Replacement Planning

**Scenario**: Identify cables/ports with high error rates for replacement

```bash
# Export port errors
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# Sort by total errors
sort -t',' -k7 -nr results/fabric_discovery/exports/port_errors.csv | head -10
```

**Sample Output:**
```csv
Device,Port,RX_ERR,TX_ERR,RX_DRP,TX_DRP,Total_Errors
Rail1-L1,Ethernet16,1234,567,89,12,1902
Rail2-S1,Ethernet48,890,234,45,6,1175
Rail1-L2,Ethernet8,456,123,34,2,615
```

**Action**: Replace cables on top 3 ports

### Example 4: Validate Post-Maintenance

**Scenario**: Ensure no new issues after firmware upgrade

```bash
# Backup current state
cp results/fabric_discovery/topology.json results/fabric_discovery/topology_pre_upgrade.json

# Perform maintenance (upgrade firmware, etc.)
# ...

# Re-run discovery
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# Compare link counts
jq '.links | length' results/fabric_discovery/topology_pre_upgrade.json
jq '.links | length' results/fabric_discovery/topology.json

# Check for new issues
diff <(jq -r '.summary.issues[]' results/fabric_discovery/topology_pre_upgrade.json | sort) \
     <(jq -r '.summary.issues[]' results/fabric_discovery/topology.json | sort)
```

### Example 5: Rail Balance Validation

**Scenario**: Ensure rails are evenly distributed across leaf switches

```bash
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# Check rail balance section
grep "Rail Balance" results/fabric_discovery/fabric_summary.md -A 20
```

**Sample Output:**
```markdown
## Rail Balance (Hosts per Leaf per Rail)
| Leaf | Rail 0 | Rail 1 | Rail 2 | Rail 3 | Status |
|------|--------|--------|--------|--------|--------|
| Rail1-L1 | 3 | 3 | 3 | 0 | ✅ Balanced |
| Rail1-L2 | 3 | 3 | 3 | 0 | ✅ Balanced |
| Rail2-L1 | 3 | 2 | 3 | 0 | ⚠️ Imbalanced |
| Rail2-L2 | 3 | 3 | 3 | 0 | ✅ Balanced |
```

**Action**: Investigate Rail2-L1 - one host may have a disconnected NIC on Rail 1

### Example 6: Export for CMDB Integration

**Scenario**: Import device inventory into ServiceNow

```bash
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# Use devices.csv for CMDB import
cat results/fabric_discovery/exports/devices.csv
```

**Sample CSV:**
```csv
Device,Role,Management_IP,Tier
node01,host,10.1.1.1,host
node02,host,10.1.1.2,host
Rail1-L1,leaf,10.2.1.1,leaf
Rail1-S1,spine,10.2.2.1,spine
SSP1,superspine,10.2.3.1,superspine
```

### Example 7: Generate Printable Topology Diagram

**Scenario**: Create a PDF diagram for documentation

```bash
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# Render DOT to SVG
dot -Tsvg results/fabric_discovery/topology_debug.dot -o topology.svg

# Render DOT to PDF
dot -Tpdf results/fabric_discovery/topology_debug.dot -o topology.pdf
```

**Result**: `topology.pdf` with color-coded nodes and health-aware link colors

---

## Output Files Details

### 1. `fabric_summary.md` (Summary Report)

**Purpose**: Human-readable executive summary and detailed audit report
**Format**: GitHub-flavored Markdown
**Sections**:
1. **Executive Summary**: Overall health scores, topology type, and key statistics
2. **Critical Issues**: Prioritized list of Red/Critical failures
3. **Fabric Topology Overview**: Connection matrices for Switch-to-Switch and Host-to-Leaf links
4. **Configuration Audits**: Rail Balance and RDMA consistency checks
5. **Port Error Details**: Comprehensive lists of all Host and Switch port errors
6. **Full Connection Breakdown**: Granular neighbor list for every device

**Sample Content:**
```markdown
# Fabric Summary Report
**Generated**: 2026-01-04 12:45:00

## Executive Summary
### Overall Health
- ✅ **48** healthy links (100.0%)
- ⚠️ **0** warnings (0.0%)
- ❌ **0** critical issues (0.0%)
- **Architecture**: Rail-Optimized

### Key Statistics
- **Total Devices**: 19
- **Total Links**: 242
- **Port Errors**: 68

## Critical Issues (0)
| # | Issue | Severity |
|---|-------|----------|

## Fabric Topology Overview

### Switch to Switch Connection Matrix
| Device | SSP1 | SSP2 | Rail1-S1 | ...
|---|---|---|---|...
| **SSP1** | . |  | 18 | ...

## Configuration Audits
### Rail Balance
| Leaf | Rail 0 | Rail 1 | Rail 2 | Rail 3 | Status |
|------|--------|--------|--------|--------|--------|
| Rail1-L1 | 4 | 4 | 4 | 4 | ✅ Balanced |

## Port Error Details

### Switch Port Error Details
| Device | Port | RX_ERR | TX_ERR | RX_DRP | ...
|---|---|---|---|---|...

### Host Port Error Details
| Device | Port | FEC Uncorr | Rx Bad | Tx Bad | Total |
|---|---|---|---|---|---|
| node01 | eth0 | 100 | 0 | 0 | **100** |
```

#### 2. `fabric_topology.md` (Topology Details)

**Purpose**: Granular per-device topology breakdown and wiring patterns.
**Format**: Markdown with detailed tables.
**Sections**:
1. **Devices and Roles**: Comprehensive inventory by tier.
2. **Leaf–Spine Links**: Per-rail summaries with exact port ranges and wiring patterns.
3. **Spine–SuperSpine Links**: Detailed uplink mappings including SSP port allocation.
4. **Leaf–Host Links**: Per-leaf connectivity coverage.
5. **Per-Host Patterns**: Logical view of how each host is cabled across rails (e.g., nodeX → Rail1-L1 & Rail2-L1).

#### 3. `fabric_validation.md` (Validation Recommendations)

**Purpose**: High-fidelity automated validation and remediation guidance using the Fabric Intelligence Engine.
**Format**: Markdown with actionable insights.
**Key Features**:
- **Impact Assessment**: Analyzes how failures affect fabric redundancy and bandwidth.
- **Guidance & Recommendations**: Provides specific CLI commands or physical actions to resolve detected issues.
- **Topology Verification**: Confirms the discovered physical state against intended architecture.
- **Pass/Fail Clarity**: Explicit "✅ No Action Required" for passing sections, "💡 Recommendations" for issues.

**Enhanced Reporting** (v2.0+):
- **Executive Summary Table**: Overview of all validation checks with pass/fail status and links to details
- **Status Standardization**: Consistent use of ✅ PASS, ❌ FAIL, ⚠️ WARN icons
- **Actionable Recommendations**: Every section includes specific remediation steps when issues are found

**See Also**: [`FABRIC_ANALYZER.md`](FABRIC_ANALYZER.md) for comprehensive analyzer documentation

#### 3b. `fabric_rules.yaml` (Validation Configuration)

**Purpose**: Externalized validation rules and topology specifications for configurable fabric analysis.
**Format**: YAML configuration file.
**Location**: `results/fabric_discovery/fabric_rules.yaml`

**Key Features**:
- **Auto-Generated**: Created automatically on first run if not present
- **Topology-Agnostic**: Customize for different fabric designs without code changes
- **Version Controlled**: Keep different specs for different environments
- **Comprehensive**: Covers port ranges, expected counts, thresholds, RDMA mappings

**Structure**:
```yaml
validation_rules:
  # Topology Specifications (NEW in v2.0)
  topology:
    leaf_spine_ports:          # Port ranges per leaf type and spine
      l1_s1: {start: 256, end: 288, step: 4}   # L1 to S1: 8 ports
      l1_s2: {start: 312, end: 344, step: 4}   # L1 to S2: 8 ports
      l2_s1: {start: 256, end: 296, step: 4}   # L2 to S1: 10 ports
      l2_s2: {start: 312, end: 352, step: 4}   # L2 to S2: 10 ports

    spine_superspine_ports:    # Spine to SuperSpine range
      start: 256
      end: 328
      step: 4                  # 18 ports total

    expected_links:            # Expected connection counts
      leaf_spine_l1: 8         # L1 leaf to each spine
      leaf_spine_l2: 10        # L2 leaf to each spine
      spine_superspine: 18     # Spine to superspine
      hosts_per_leaf: 4        # Hosts per leaf switch

    error_thresholds:          # Acceptable error levels
      symbol_errors: 0
      crc_errors: 0
      flaps: 5

  # Global Fabric Settings
  global:
    mtu: 9100
    speed: '400G'
    fec: 'rs'
    switch_links: 32
    host_nics: 8
    total_host_links: 72
    total_switch_links: 144

  # Rail Balance Configuration
  rail_balance:
    allowed_rails_per_leaf: [4, 5]  # Valid host counts per leaf
    enforce_balance: true

  # RDMA Subnet Mappings
  rdma_subnets:
    ionic_0: 1
    ionic_1: 225
    ionic_2: 161
    ionic_3: 193
    ionic_4: 129
    ionic_5: 97
    ionic_7: 33
    ionic_8: 65

  # Rail Alignment (Interface to Rail mapping)
  rail_alignment:
    Rail1: ['ionic_4', 'ionic_5', 'ionic_7', 'ionic_8']
    Rail2: ['ionic_0', 'ionic_1', 'ionic_2', 'ionic_3']

  # IP Address Pattern
  ip_pattern: "172.<RailID><PodID>.<LeafGroup>.<HostID>"

  # Host-Specific Exceptions
  host_exceptions:
    problematic-host-01: 'ignore'  # Skip validation for specific hosts (Excluded from Critical Count)
    slow-link-host-02: 'warning'   # Downgrade critical errors to warning
```

**Customization Example**:
```yaml
# For a different fabric design with 6 ports to each spine
topology:
  expected_links:
    leaf_spine_l1: 6          # Changed from 8
    leaf_spine_l2: 6          # Changed from 10

  leaf_spine_ports:
    l1_s1: {start: 128, end: 152, step: 4}  # Custom port range
    l1_s2: {start: 256, end: 280, step: 4}
```

**Benefits**:
- ✅ No hardcoded topology constraints in code
- ✅ Easy adaptation to different fabric architectures
- ✅ Clear documentation of expected design
- ✅ Version-controlled fabric specifications

#### 4. `health_score.csv` (NEW in v2.0)

**Purpose**: Structured health metrics for each rail, suitable for monitoring systems and trend analysis.
**Format**: CSV with rail-level granularity.
**Location**: `results/fabric_discovery/exports/health_score.csv`

**Schema**:
```csv
rail,leaf_spine_pass,leaf_spine_warn,leaf_spine_fail,spine_ssp_pass,spine_ssp_warn,spine_ssp_fail,leaf_host_pass,leaf_host_warn,leaf_host_fail,total_links,active_links,issues
Rail1,32,0,0,36,0,0,16,0,0,84,84,0
Rail2,32,0,2,34,2,0,16,0,0,84,80,4
```

**Use Cases**:
- Time-series monitoring (import into Grafana, Prometheus)
- Trend analysis (track health over time)
- Automated alerting (parse for threshold violations)
- Capacity planning (correlate with utilization metrics)

**Integration Example**:
```bash
# Import to InfluxDB
while IFS=, read -r rail ls_p ls_w ls_f ss_p ss_w ss_f lh_p lh_w lh_f total active issues; do
    [ "$rail" = "rail" ] && continue  # Skip header
    curl -XPOST 'http://influxdb:8086/write?db=fabric' \
      --data-binary "fabric_health,rail=$rail leaf_spine_pass=$ls_p,spine_ssp_pass=$ss_p,active_links=$active"
done < health_score.csv
```

#### 5. `fabric_dashboard.html`

**Purpose**: Interactive web-based dashboard for single-pane-of-glass fabric visibility.
**Features**:
- **D3.js Topology Graph**: Force-directed layout with role-based node coloring and health-based link coloring.
- **KPI Cards**: 6 high-level metrics (Total Devices, Links, Critical Issues, Warnings, Port Errors, Health Score) with one-click CSV drill-down.
- **Connectivity Matrices**:
    - **Switch-to-Switch**: Heatmap of inter-switch link density.
    - **Host-to-Leaf**: Visualization of compute-to-fabric edge connectivity.
- **Rail Balance Heatmap**:
    - Per-leaf distribution of host rails (Rail 0–3).
    - **rail-stats Summary**: Real-time count of "Balanced" vs "Imbalanced" leaf switches.
- **Report Integration**:
    - Interactive row of cards to view **Summary**, **Details**, and **Validation Recommendations** directly in the dashboard.
- **Nested Connection Details**:
    - Multi-level collapsible view (Device → Neighbor → Port Pair).
    - **Deep Stats**: Includes Link Speed, Status, and full counter sets (RX/TX OK, BPS, Utilization).
    - **Host Specifics**: Dedicated grid view for Interface, RDMA Device, and IP Address mappings.
- **UX Controls**: Theme toggle (Dark/Light), Global Expand/Collapse, and interactive tooltips.

**Usage**: Open directly in any modern browser (Chrome, Firefox, Safari)

#### 5. `topology.json`

**Purpose**: Machine-readable topology model
**Schema**:
```json
{
  "devices": {
    "node01": {
      "id": "node01",
      "role": "host",
      "mgmt_ip": "10.1.1.1",
      "metadata": {...}
    },
    ...
  },
  "links": [
    {
      "id": "node01:eth0<->Rail1-L1:Ethernet0",
      "source": "node01",
      "source_port": "eth0",
      "target": "Rail1-L1",
      "target_port": "Ethernet0",
      "speed": "200000",
      "status": "up",
      "health": "healthy",
      "rail": 0,
      "type": "host-link"
    },
    ...
  ],
  "summary": {
    "healthy_links": 48,
    "warnings": 0,
    "critical": 0,
    "issues": [],
    "speed_mismatches": [],
    "duplicate_rail_landings": []
  },
  "timestamp": "2026-01-02T11:45:00"
}
```

#### 6. CSV Export Files

##### `exports/devices.csv`
```csv
Device,Role,Management_IP,Tier
node01,host,10.1.1.1,host
Rail1-L1,leaf,10.2.1.1,leaf
```

##### `exports/links.csv`
```csv
Link_ID,Source,Source_Port,Target,Target_Port,Speed,Status,Health,Rail,Type
node01:eth0<->Rail1-L1:Ethernet0,node01,eth0,Rail1-L1,Ethernet0,200000,up,healthy,0,host-link
```

##### `exports/issues.csv`
```csv
Issue_Type,Description,Severity
Link Down,❌ Link Down: Rail1-L1:Ethernet0<->node01:eth0,Critical
Speed Mismatch,⚠️ Speed Mismatch: Rail1-S1<->SSP1: Asymmetric speeds ['200000' '100000'],Warning
```

##### `exports/port_errors.csv`
```csv
Device,Port,RX_ERR,TX_ERR,RX_DRP,TX_DRP,Total_Errors
Rail1-L1,Ethernet16,1234,567,89,12,1902
```

```csv
a_node,a_port,a_portname,a_type,z_node,z_port,z_portname,z_type
Rail1-L1,1,Ethernet0,Leaf,smci355-06,enp1s0,,Host
Rail1-S1,33,Ethernet32,Spine,SSP1,1,Ethernet0,Superspine
```

##### `exports/health_score.csv`
```csv
Category,Metric,Value,Status,Description
Overall Health,Total Links,234,100.0%,Total discovered links in fabric
Overall Health,Healthy Links,234,100.0%,Links with UP status and no errors
...
Issues,Ignored Links,10,Info,Links excluded due to host exceptions
```

#### 7. `topology_debug.dot`

**Purpose**: Graphviz diagram source
**Rendering**:
```bash
# SVG (web viewing)
dot -Tsvg results/fabric_discovery/fabric_topology.dot -o topology.svg

# PNG (embedding in docs)
dot -Tpng results/fabric_discovery/fabric_topology.dot -o topology.png -Gdpi=300

# PDF (printing)
dot -Tpdf results/fabric_discovery/fabric_topology.dot -o topology.pdf
```

**Sample DOT:**
```dot
digraph fabric {
  rankdir=TB;
  node [style=filled];
  "node01" [fillcolor=lightblue, label="node01\nhost"];
  "Rail1-L1" [fillcolor=lightgreen, label="Rail1-L1\nleaf"];
  "node01" -> "Rail1-L1" [color=black];
}
```



---

## Advanced Analytics

### Health Scoring Algorithm

The fabric health scoring uses a multi-tier status calculation to categorize links as **Healthy (Green)**, **Warning (Yellow)**, or **Critical (Red)**.

**Criteria for RED (Critical):**
- **Link Status**: Reported as "Down" or "Disconnected" by either endpoint.
- **Speed Mismatch**: Physical speed differs from expected (e.g., 200G port running at 100G).
- **FEC Errors**: Any non-zero `rsfec_uncorrectable_word` on host interfaces.
- **Packet Corruption**: Non-zero `TxBad` or `RxBad` frames.
- **Switch Errors**: Non-zero `RX_ERR` or `TX_ERR` on switch ports.

**Criteria for YELLOW (Warning):**
- **Flow Control**: Presence of `TxPause` or `RxPause` frames (indicates congestion).
- **Imbalance**: Detected rail imbalance or duplicate rail landings.

**Fabric Health Score Calculation:**
```
Health % = (Count(Green Links) / Total Links) * 100
```

**Sample Output:**
- 100% = Perfect fabric
- 95-99% = Good (minor warnings)
- 90-94% = Fair (investigate warnings)
- <90% = Poor (immediate action required)

### Rail Balance Scoring

**Definition**: Measures the distribution of host rail connections across a leaf switch.

**Formula**:
```
For each leaf L:
  counts = [hosts_on_rail_0, hosts_on_rail_1, hosts_on_rail_2, hosts_on_rail_3]
  non_zero_counts = [v for v in counts if v > 0]
  imbalance = max(non_zero_counts) - min(non_zero_counts)

Status:
  ✅ Balanced: imbalance <= 1
  ⚠️ Imbalanced: imbalance > 1
```

**Example**:
- Leaf01: `[3, 3, 3, 0]` → `non_zero=[3, 3, 3]`, `diff=0` → ✅ Balanced
- Leaf02: `[4, 2, 4, 4]` → `non_zero=[4, 2, 4, 4]`, `diff=2` → ⚠️ Imbalanced
- Leaf03: `[2, 2, 2, 2]` → `non_zero=[2, 2, 2, 2]`, `diff=0` → ✅ Balanced

### Speed Mismatch Detection

**Logic**: Compare speeds reported by both endpoints of a link

```python
# Normalized link: sort endpoints alphabetically
link_key = f"{min(dev1,dev2)}<->{max(dev1,dev2)}"

# Collect speeds from both directions
speeds[link_key].append(speed_from_dev1)
speeds[link_key].append(speed_from_dev2)

# Check for mismatch
if len(set(speeds[link_key])) > 1:
    issue = f"Speed Mismatch: {link_key}: {speeds[link_key]}"
```

**Common Causes**:
- One port auto-negotiated to lower speed
- Configuration mismatch (one side 100G, other 200G)
- Faulty cable/transceiver

### Duplicate Rail Landing Detection

**Logic**: Track which rails from each host connect to each leaf

```python
for link in host_links:
    host = link['source']
    leaf = link['target']
    rail = link['rail']

    host_leaf_rails[host][leaf].append(rail)

# Check for duplicates

### Intelligent Fixation (Minimum Graph Difference)

**Definition**: (v2.0) Algorithm to determine the minimal set of physical cable moves required to fix a miswired topology.

**Logic**:
1. Identify **Missing Links** (Expected but not found).
2. Identify **Unexpected Links** (Found but not expected).
3. Correlate Missing vs Unexpected on the same source node.
4. Generate **Fixation Plan**:
   - **REWIRE**: If Port X connects to Switch B (Unexpected) but should connect to Switch A (Missing).
   - **CONNECT**: If Port X is disconnected but should be connected.

**Result**: Precise instructions like "Rewire Host01:Port1 from Spine2 to Spine1".
for host, leafs in host_leaf_rails.items():
    for leaf, rails in leafs.items():
        if len(rails) > 1:
            issue = f"Host {host}: {len(rails)} rails land on {leaf}"
```

**Impact**:
- Loss of fault tolerance (single leaf failure affects multiple rails)
- Reduced aggregate bandwidth
- Violates best practices for multi-rail fabrics

---

## Troubleshooting

### Issue: "No LLDP neighbors found on hosts"

**Symptoms**: Empty `lldp_info` in hostvars, no host-to-switch links

**Causes**:
1. `lldpd` not installed
2. `lldpd` service not running
3. LLDP disabled on switch ports

**Fix**:
```bash
# On each host
sudo apt install lldpd
sudo systemctl enable lldpd
sudo systemctl start lldpd

# Wait 30 seconds for LLDP advertisements
sleep 30

# Verify
lldpcli show neighbors
```

### Issue: "Switch data collection fails"

**Symptoms**: Empty `switch_lldp_data`, error in Ansible output

**Causes**:
1. SSH authentication failure
2. SONiC CLI commands not available
3. Insufficient permissions

**Fix**:
```bash
# Test SSH connectivity
ssh admin@<switch_ip> "show version"

# Verify SONiC CLI works
ssh admin@<switch_ip> "show lldp neighbors --verbose"

# Check Ansible can reach switch
ansible -i config/inventory.ini Rail1-L1 -m ping
```

### Issue: "Speed mismatch warnings on correct links"

**Symptoms**: Warnings for links known to be configured correctly

**Cause**: Speed reporting inconsistency (e.g., "200000" vs "200G")

**Fix**: Normalize speed representations in `fabric_analyzer.py`:
```python
def normalize_speed(speed_str):
    # Convert "200G" -> "200000", "100000" -> "100G", etc.
    ...
```

### Issue: "Dashboard doesn't load in browser"

**Symptoms**: Blank page or JavaScript errors

**Causes**:
1. Browser blocks external scripts (D3.js from CDN)
2. File opened with `file://` protocol

**Fix**:
```bash
# Option 1: Use a local web server
cd results/fabric_discovery
python3 -m http.server 8000
# Open http://localhost:8000/fabric_dashboard.html

# Option 2: Download D3.js locally
wget https://d3js.org/d3.v7.min.js -O d3.min.js
# Update HTML to use local D3
```

---

## Integration Examples

### Integration 1: Daily Cron Job

**Objective**: Run discovery daily, alert on issues

```bash
#!/bin/bash
# /etc/cron.daily/fabric-discovery

cd /opt/scaleout-utils
ansible-playbook -i config/inventory.ini fabric_discovery.yaml > /tmp/fabric.log 2>&1

# Check for critical issues
CRITICAL=$(jq -r '.summary.critical' results/fabric_discovery/topology.json)

if [ "$CRITICAL" -gt 0 ]; then
    # Send alert
    echo "Fabric has $CRITICAL critical issues!" | \
        mail -s "Fabric Alert" ops@example.com -A results/fabric_discovery/fabric_summary.md
fi
```

### Integration 2: Grafana Dashboard

**Objective**: Visualize fabric health over time

```bash
#!/bin/bash
# Extract metrics and push to Prometheus pushgateway

TIMESTAMP=$(date +%s)
HEALTH=$(jq -r '.summary.healthy_percentage' results/fabric_discovery/topology.json)
ISSUES=$(jq -r '.summary.issues | length' results/fabric_discovery/topology.json)
DEVICES=$(jq -r '.devices | length' results/fabric_discovery/topology.json)

cat <<EOF | curl --data-binary @- http://pushgateway:9091/metrics/job/fabric_discovery
fabric_health_percentage{cluster="hpc01"} $HEALTH $TIMESTAMP
fabric_issues_total{cluster="hpc01"} $ISSUES $TIMESTAMP
fabric_devices_total{cluster="hpc01"} $DEVICES $TIMESTAMP
EOF
```

### Integration 3: ServiceNow CMDB Sync

**Objective**: Keep CMDB updated with discovered devices

```python
#!/usr/bin/env python3
import csv
import requests

# Read devices.csv
with open('results/fabric_discovery/exports/devices.csv') as f:
    reader = csv.DictReader(f)
    devices = list(reader)

# Update ServiceNow CMDB
for device in devices:
    payload = {
        'name': device['Device'],
        'u_role': device['Role'],
        'ip_address': device['Management_IP']
    }

    response = requests.post(
        'https://instance.service-now.com/api/now/table/cmdb_ci_netgear',
        auth=('admin', 'password'),
        json=payload
    )

    print(f"Updated {device['Device']}: {response.status_code}")
```

---

## Best Practices

### 1. Run Regularly

**Recommendation**: Daily automated runs
- Detect issues before they impact workloads
- Track topology changes
- Build historical trends

### 2. Archive Results

**Recommendation**: Keep last 30 days of topology.json
```bash
# In playbook or cron job
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
cp artifacts/topology.json archives/topology_${TIMESTAMP}.json

# Keep last 30 days
find archives/ -name "topology_*.json" -mtime +30 -delete
```

### 3. Validate After Changes

**Recommendation**: Always run after:
- Firmware upgrades
- Cable replacements
- Configuration changes
- Adding/removing nodes

### 4. Review Warnings Promptly

**Recommendation**: Don't ignore yellow flags
- Speed mismatches → performance degradation
- Rail imbalance → reduced fault tolerance
- Port errors → cable/transceiver issues

### 5. Export for Stakeholders

**Recommendation**: Share appropriate formats
- Network engineers → `fabric_dashboard.html`
- Management → `fabric_summary.md`
- Automation teams → `topology.json`
- Cable techs → `port_errors.csv`

---

## FAQ

### Q: How long does a discovery run take?

**A**: Typically 2-5 minutes for a 100-device fabric, depending on network latency and switch response times.

### Q: Can I discover non-SONiC switches?

**A**: Partially. The playbook would need modifications to use different CLI commands (e.g., Cisco IOS, Arista EOS). The `sonic_parser.py` script is SONiC-specific.

### Q: What if I have more than 4 rails?

**A**: The analyzer supports unlimited rails. The rail balance table shows Rail 0-3 by default but can be extended by modifying the heatmap generation code.

### Q: Can I customize the HTML dashboard?

**A**: Yes! Edit `scripts/fabric_analyzer.py` in the `generate_enhanced_dashboard()` function. It's standard HTML/CSS/JavaScript.

### Q: How do I add custom health checks?

**A**: Extend the `validate_fabric()` function in `fabric_analyzer.py`. Add your check logic and append issues to `summary['issues']`.

### Q: Does this work with InfiniBand fabrics?

**A**: No, this is designed for Ethernet/SONiC. For InfiniBand, use `ibdiagnet` or similar tools.

### Q: Can I run discovery from a remote location?

**A**: Yes, as long as the Ansible control node can SSH to all targets. Use VPN or jump host if needed.

### Q: What if a switch doesn't support JSON output?

**A**: The `sonic_parser.py` script falls back to text parsing. Most features will still work, though accuracy may vary.

---

## Support & Contributing

### Getting Help

1. **Check logs**: Review Ansible output for errors
2. **Validate inventory**: Ensure all devices are reachable
3. **Test manually**: Run discovery commands manually on a few devices
4. **Review documentation**: Check this file and inline code comments

### Reporting Issues

Include in your report:
- Ansible version: `ansible --version`
- Playbook output (sanitize IPs/hostnames if sensitive)
- Sample of affected device CLI output
- Expected vs actual behavior

### Enhancement Requests

See `.agent/fabric_discovery_enhancements.md` for planned features and roadmap.


---

## Changelog

### Version 2.1 (2026-01-07)
- ✅ **NEW**: `fabric_rules.yaml` - Externalized validation configuration
- ✅ **NEW**: `health_score.csv` - Structured health metrics export
- ✅ **ENHANCED**: `fabric_validation.md` - Comprehensive recommendations for all sections
- ✅ **ENHANCED**: Status icons standardized (✅ PASS, ❌ FAIL, ⚠️ WARN)
- ✅ **ENHANCED**: Executive Summary with validation checks table
- ✅ **FIXED**: Port range definitions based on actual topology (Ethernet256-324)
- ✅ **FIXED**: Rail balance validation (allowed_rails_per_leaf: [4, 5])
- ✅ **IMPROVED**: Explicit "No Action Required" for passing validation sections
- 📚 **NEW DOC**: `FABRIC_ANALYZER.md` comprehensive analyzer documentation

### Version 2.0 (2026-01-04)
- ✅ Enhanced dashboard with modal report viewers
- ✅ Interactive topology graph with D3.js
- ✅ Rail balance heatmap and summary
- ✅ CSV export suite (5 files)
- ✅ Detailed fabric_validation.md with intelligence engine

### Version 1.0 (2026-01-02)
- Initial release
- Basic topology discovery
- HTML dashboard
- JSON/Markdown reports

---

**Last Updated**: 2026-01-07
**Version**: 2.1
**Maintainer**: HPC Fabric Team

**Related Documentation**:
- [`FABRIC_ANALYZER.md`](FABRIC_ANALYZER.md) - Comprehensive validation engine documentation
- [`SWITCH_GUIDE.md`](SWITCH_GUIDE.md) - SONiC switch configuration guide

