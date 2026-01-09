# Fabric Analyzer Documentation

**Advanced Fabric Validation & Intelligence Engine for HPC Networks**

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Features](#features)
- [Validation Checks](#validation-checks)
- [Implementation Details](#implementation-details)
- [Output Format](#output-format)
- [Configuration](#configuration)
- [Usage Guide](#usage-guide)
- [Troubleshooting Guide](#troubleshooting-guide)
- [API Reference](#api-reference)

---

## Overview

The **Fabric Analyzer** is an intelligent validation engine that performs deep analysis of HPC fabric topologies, identifying issues, assessing impact, and providing actionable remediation guidance. It operates on topology data collected by `fabric_discovery.py` and generates comprehensive validation reports.

### Key Capabilities

- **✅ Comprehensive Validation**: 7 major validation categories with 100+ individual checks
- **🎯 Smart Diagnosis**: Root cause analysis distinguishes physical vs. configuration issues
- **💡 Actionable Recommendations**: Specific remediation steps for each category of issues
- **📊 Impact Assessment**: Evaluates how failures affect redundancy and bandwidth
- **🔧 Topology-Aware**: Validates against expected design specifications
- **📈 Health Scoring**: Quantifies fabric health with detailed breakdowns

### Design Philosophy

1. **Fail-Fast Validation**: Catch issues early before they impact workloads
2. **Zero False Positives**: Filters expected scenarios (e.g., "Transceiver Not Present")
3. **Clear Action Items**: Every issue includes specific remediation steps
4. **Pass/Fail Clarity**: Explicit "No Action Required" for passing sections

---

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    fabric_topology.json                      │
│              (Input: Discovered Topology)                    │
└───────────────────────────┬──────────────────────────────────┘
                            │
                            ▼
        ┌────────────────────────────────────────┐
        │           FabricDesignSpec             │
        │    (Loads from fabric_rules.yaml)      │
        │                                        │
        │  • Port Ranges (L1, L2, Spine-SSP)     │
        │  • Expected Link Counts (Dynamic)      │
        │  • Error Thresholds                    │
        │  • Port Policies (Speed/FEC discovered)│
        └───────────────┬────────────────────────┘
                        │
                        ▼
        ┌────────────────────────────────────────┐
        │        FabricValidator                 │
        │     (Intelligence Engine)              │
        │                                        │
        │  │  1. Connectivity Validation      │  │
        │  │  2. MGD / Fixation Analysis      │  │
        │  │  3. Congestion Audit (DCQCN)     │  │
        │  │  4. Rail Topology & Balance      │  │
        │  │  5. Physical Layer (BER/FEC)     │  │
        │  │  6. Capacity Analysis            │  │
        │  └──────────────────────────────────┘  │
        └───────────────┬────────────────────────┘
                        │
        ┌───────────────┴────────────────┐
                                         │
                                         ▼
                                ┌──────────────────────┐
                                │ fabric_validation.md │
                                │                      │
                                │ Executive Summary    │
                                │ Detailed  Analysis   │
                                │ Recommendations      │
                                └──────────────────────┘
```

---

## Features

### 1. Multi-Tier Connectivity Validation

| Tier | Validation | Expected | Actual Check |
|------|-----------|----------|--------------|
| **Leaf-Spine (L1)** | 8 ports per spine | Ethernet256-284, 312-340 | ✅ Per-spine port validation |
| **Leaf-Spine (L2)** | 10 ports per spine | Ethernet256-292, 312-348 | ✅ Per-spine port validation |
| **Spine-SuperSpine** | 18 ports | Ethernet256-324 | ✅ Full port range check |
| **Leaf-Host** | 4 hosts per leaf | - | ✅ Balance validation |

### 2. Missing Link Analysis

- **Diagnosis**: Automatically classifies as "Bad Cable/Transceiver" vs. "Configuration Issue"
- **Triaging**: Prioritizes by impact (critical vs. degraded performance)
- **Port Details**: Shows Admin/Oper status, Type, Speed, FEC, MTU for both ends
- **Recommendations**: Specific troubleshooting steps per diagnosis type

### 3. Configuration Health

- **RDMA/IP Consistency**: Ensures interface → RDMA device → IP mappings are correct
- **Speed Validation**: Checks 400G compliance across all fabric links
- **FEC Validation**: Verifies RS-FEC configuration
- **MTU Validation**: Confirms jumbo frame support (9100 bytes)

### 4. Cable Swap Detection

- **Smart Inference**: Compares expected vs actual LLDP neighbor topology
- **Swap Recommendations**: Generates "Swap cable from X to Y" instructions
- **Physical Reference**: Includes AMD MI355X server port layout diagram
- **Verification**: Provides post-swap validation commands

### 5. Physical Layer Monitoring

- **Symbol Errors**: Detects FEC uncorrectable errors and Pre-FEC BER issues.
- **CRC Errors**: Monitors packet corruption
- **Speed Mismatches**: Finds asymmetric link configurations
- **FEC Mismatches**: Identifies incompatible FEC settings
- **Error Thresholds**: Configurable limits (default: 0 tolerance)

### 6. Congestion Audit (v2.0)

- **Transport Mode**: Validates UEC (Lossy) vs RoCE (Lossless) settings.
- **DCQCN**: Audits ECN vs PFC thresholds (placeholder for future expansion).
- **Headroom**: Dynamic calculation of buffer requirements based on cable length.

### 7. Capacity & Oversubscription

- **Bandwidth Calculations**: Uplink vs. downlink ratios per device
- **Oversubscription Detection**: Identifies > 1:1 ratios
- **No-Uplink Alerts**: Critical warnings for isolated devices
- **Capacity Planning**: Recommendations for expansion

### 8. Intelligent Fixation (v2.0)

- **Minimum Graph Difference (MGD)**: Advanced algorithm to determine cable moves.
- **Auto-Correction**: Correlates "Missing" vs "Unexpected" links.
- **Fixation Plan**: Generates discrete steps (REWIRE, CONNECT) to restore topology.

### 8. Topology Consistency

- **Rail Integrity**: Validates rail assignments match design
- **Port Mapping**: Confirms port ranges align with specifications
- **Hierarchical Validation**: Ensures proper tier relationships
- **Naming Conventions**: Verifies device role assignments

---

## Validation Checks

### Check Categories

#### 1. Connectivity Checks (LS-XXX, SS-XXX)

**Purpose**: Validate all expected links exist and are operational

**Implementation**:
```python
def validate_leaf_spine(self):
    """Validate Leaf-to-Spine Connectivity."""
    for leaf in leafs:
        for spine in spines:
            # Determine spine (S1 or S2) and select appropriate port set
            is_s1 = 'S1' in spine
            expected_ports = self.spec.l1_s1_ports if is_l1 and is_s1 else ...

            actual_ports = self.actual_ports_map[(spine, leaf)]
            missing = expected_ports - actual_ports

            if missing:
                # Create issue records for each missing port
                for port in missing:
                    self.create_link_gap_record(...)
```

**Checks**:
- ✅ **LS-001 to LS-999**: Leaf-Spine connections (L1: 8 per spine, L2: 10 per spine)
- ✅ **SS-001 to SS-999**: Spine-SuperSpine connections (18 per spine)

**Statuses**:
- `✅ PASS`: Expected == Actual, no missing ports
- `⚠️ WARN`: 9+ links present (degraded)
- `❌ FAIL`: < 9 links (critical)

#### 2. Missing Link Analysis

**Purpose**: Provide detailed diagnosis and remediation for each missing link

**Implementation**:
```python
def diagnose_link(self, port_a_info, port_b_info):
    """Diagnose root cause of missing link.""" # Check for transceiver presence
    if "Transceiver Not Present" in port_a_info.get('type', ''):
        return "Transceiver Not Present (Expected - not a real issue)"

    # Check Admin/Oper status
    if port_a_info['admin'] == 'down':
        return "Configuration Issue: Admin Down"

    if port_a_info['oper'] == 'down' and port_a_info['admin'] == 'up':
        return "Bad Cable/Transceiver/Port: Admin up but Oper down"

    return "Unknown Issue"
```

**Diagnosis Categories**:
1. **Transceiver Not Present**: Filtered out (expected missing links)
2. **Configuration Issue**: Admin status down → Enable port
3. **Bad Cable/Transceiver**: Admin up, Oper down → Physical replacement
4. **Unknown**: Requires manual investigation

**Output Format**:
```markdown
### Missing Link: Rail1-S1 (Ethernet256) ↔ Rail1-L1

**Diagnosis**: Bad Cable/Transceiver/Port

| Side | Device | Port | Admin | Oper | Type | Speed | FEC |
|------|--------|------|-------|------|------|-------|-----|
| A | Rail1-S1 | Ethernet256 | up | down | 400G-CR8 | 400G | rs |
| B | Rail1-L1 | Ethernet256 | up | up | 400G-CR8 | 400G | rs |

**Troubleshooting Steps**:
1. **Bad Cable/Transceiver**: Most likely a physical layer issue
   - Reseat transceiver on both ends
   - Check fiber/cable for damage
   - Try cable replacement if reseating doesn't resolve
```

#### 3. Configuration & Health Issues

**Purpose**: Detect RDMA/IP mismatches and configuration inconsistencies

**Implementation**:
```python
# Inherited from fabric_discovery.py validation
config_issues = [i for i in all_raw_issues if "Mismatch" in i or "Inconsistent" in i]
```

**Checks**:
- RDMA device to subnet ID mapping (e.g., ionic_0 → subnet 1)
- Interface IP address patterns (172.<RailID><PodID>.<LeafGroup>.<HostID>)
- Rail alignment (Rail1 vs. Rail2 interface assignments)

**Recommendations**:
1. Check netplan configuration (`/etc/netplan/*.yaml`)
2. Verify RDMA device to subnet mappings align with `fabric_rules.yaml`
3. Use fixed MAC addresses to prevent interface renumbering

#### 4. Cable Swap Detection

**Purpose**: Identify incorrectly connected cables and provide swap instructions

**Implementation**:
```python
swap_issues = [i for i in all_raw_issues if "Cable Swap" in i]

# Parse format: "🔧 Cable Swap: Host <host>:<iface> (<rdma>) currently on <current>,
# should be on <recommended>"
swap_pat = re.compile(
    r"Host\s+(?P<host>\S+):(?P<iface>\S+)\s+\((?P<rdma>\S+)\)\s+"
    r"currently on\s+(?P<current>[^,]+),\s+should be on\s+(?P<rec>.+)"
)
```

**Output Format**:
```markdown
| Host:Interface | RDMA Dev | Current Link | Recommended Link |
|----------------|----------|--------------|------------------|
| node01:enp81s0 | ionic_0 | Rail2-L1:Ethernet16 | Rail1-L1:Ethernet16 |
```

**Recommendations**:
1. Physically swap cable from Current to Recommended port
2. Verify with `ip addr` and `ibstat` after swap
3. Update physical documentation
4. Review cabling process if swaps are frequent

#### 5. Rail Balance Analysis

**Purpose**: Ensure even distribution of host connections across leaf switches

**Implementation**:
```python
def validate_rail_balance(self):
    """Validate host distribution per leaf."""
    for leaf in leafs:
        count = len(leaf_hosts[leaf])
        status = "✅ BALANCED" if count == 4 else "⚠️ IMBALANCED"

        if count != 4:
            self.rail_stats[r_name]['lh_status'] = False
```

**Expected**: 4 hosts per leaf switch

**Statuses**:
- `✅ BALANCED`: Exactly 4 hosts connected
- `⚠️ IMBALANCED`: != 4 hosts (overloaded or underutilized)

**Recommendations**:
1. Redistribute hosts to achieve 4 per leaf
2. Verify physical topology matches design
3. Check LLDP neighbors
4. Assess impact on failover capacity

#### 6. Physical Layer Validation

**Purpose**: Monitor link quality and configuration consistency

**Implementation**:
```python
def validate_physical_layer(self):
    """Validate speed, FEC, and error counters."""
    for link in self.model.links:
        issues = []

        if link['speed'] != '400G':
            issues.append("Speed Mismatch")

        if link.get('fec') != 'rs':
            issues.append("FEC Mismatch")

        if link.get('errors', {}).get('symbol_errors', 0) > self.spec.threshold_symbol_errors:
            issues.append("Symbol Errors")
```

**Checks**:
- Speed consistency (both ends report 400G)
- FEC mode (RS-FEC expected)
- Symbol/CRC error counters
- Transceiver type compatibility

**Recommendations**:
1. Fix speed mismatches (verify both ends configured for 400G)
2. Standardize FEC to RS-FEC
3. Replace cables/transceivers with errors
4. Ensure compatible transceiver types

#### 6. Congestion Audit (DCQCN)

**Purpose**: Validate Flow Control usage and Congestion Management settings.

**Checks**:
- **Transport Mode**: `uec` (PFC Disabled) vs `roce_lossless` (PFC Enabled)
- **ECN Thresholds**: Ensure ECN triggers before PFC (if applicable)

**Notes**:
- Requires `fabric_rules.yaml` transport_mode setting.
- Some checks strictly informational until deeper telemetry (buffer depth) is available.

#### 8. Capacity & Oversubscription

**Purpose**: Identify bandwidth bottlenecks and oversubscription

**Implementation**:
```python
def validate_capacity(self):
    """Calculate uplink/downlink ratios."""
    for leaf in leafs:
        uplink_bw = sum(link['speed'] for link in uplinks)
        downlink_bw = sum(link['speed'] for link in downlinks)

        ratio = downlink_bw / uplink_bw if uplink_bw > 0 else 0

        if ratio > 1.0:
            status = f"⚠️ WARN ({ratio:.1f}:1 Oversubscribed)"
        elif ratio == 0:
            status = "❌ FAIL (No Uplink)"
        else:
            status = "✅ PASS (1:1)"
```

**Ratios**:
- **1:1**: No oversubscription (ideal)
- **> 1:1**: Oversubscribed (monitor utilization)
- **< 1:1**: Undersubscribed (capacity available)
- **0**: No uplink (critical)

**Recommendations**:
1. Fix devices with no uplink immediately
2. Monitor oversubscribed devices
3. Consider capacity expansion if near saturation
4. Review QoS and flow control configuration

---

## Implementation Details

### 1. FabricDesignSpec Class

**Purpose**: Define expected "golden state" topology specifications

**Configurable via**: `fabric_rules.yaml`

**Attributes**:
```python
class FabricDesignSpec:
    def __init__(self, rules_path=None):
        # Load from YAML or use defaults

        # Port Ranges (spine-specific)
        self.l1_s1_ports = {Ethernet256-284}  # 8 ports
        self.l1_s2_ports = {Ethernet312-340}  # 8 ports
        self.l2_s1_ports = {Ethernet256-292}  # 10 ports
        self.l2_s2_ports = {Ethernet312-348}  # 10 ports
        self.spine_ssp_ports = {Ethernet256-324}  # 18 ports

        # Expected Counts
        self.exp_leaf_spine_links_l1 = 8
        self.exp_leaf_spine_links_l2 = 10
        self.exp_spine_ssp_links = 18
        self.exp_hosts_per_leaf = 4

        # Error Thresholds
        self.threshold_symbol_errors = 0
        self.threshold_crc_errors = 0
        self.threshold_flaps = 5
```

**Benefits**:
- ✅ **Dynamic Defaults**: Uses discovered values for MTU, FEC, Speed, and Link Counts
- ✅ **No hardcoded values**: All policies loaded from `fabric_rules.yaml`
- ✅ **Adaptable**: Automatically fits the current topology size and shape
- ✅ **Version-controlled**: Specifications can be saved and versioned

### 2. FabricValidator Class

**Purpose**: Execute validation checks and generate reports

**Key Methods**:

```python
class FabricValidator:
    def __init__(self, model, output_dir):
        self.model = model                    # Topology data
        self.spec = FabricDesignSpec(...)     # Expected specs
        self.issues = []                      # Issue tracking
        self.checks = []                      # Check results

    def _build_indices(self):
        """Pre-compute lookup maps for fast validation."""
        self.actual_ports_map       # {(device_a, device_b): {ports}}
        self.rails                  # {rail_name: {L1: [...], L2: [...], S1: [...], S2: [...]}}
        self.ssps                   # [superspine devices]
        self.hosts                  # [host devices]

    def validate_leaf_spine(self):
        """Validate Leaf-Spine connectivity."""
        # Compare actual vs expected ports per spine

    def validate_spine_superspine(self):
        """Validate Spine-SuperSpine connectivity."""
        # Check all 18 expected ports

    def validate_rail_balance(self):
        """Validate host distribution."""
        # Ensure 4 hosts per leaf

    def diagnose_link(self, port_a_info, port_b_info):
        """Classify issue type."""
        # Physical vs Configuration

    def create_link_gap_record(self, dev_a, port_a, dev_b, ...):
        """Standard issue record format."""
        # Filters "Transceiver Not Present" (zero false positives)

    def generate_report(self):
        """Create fabric_validation.md."""
        # Executive summary
        # Detailed analysis
        # Actionable recommendations
```

### 3. Port Status Extraction

**Purpose**: Gather detailed port information from topology model

```python
def extract_port_status(self, device, port):
    """Extract comprehensive port details."""
    device_data = self.model.devices.get(device, {})
    interfaces = device_data.get('interfaces', {})
    port_data = interfaces.get(port, {})

    return {
        'interface': port,
        'admin': port_data.get('admin_status', 'Unknown'),
        'oper': port_data.get('oper_status', 'Unknown'),
        'type': port_data.get('transceiver_type', 'Unknown'),
        'speed': port_data.get('speed', 'Unknown'),
        'fec': port_data.get('fec', 'Unknown'),
        'mtu': port_data.get('mtu', 'Unknown'),
        'lanes': port_data.get('lanes', 'Unknown'),
        'alias': port_data.get('alias', 'Unknown'),
        'vlan': port_data.get('vlan', 'Unknown')
    }
```

### 4. Issue Record Format

**Standard Structure**:
```python
{
    'id': 'ML-001',              # Missing Link ID
    'rail': 'Rail1',             # Rail assignment
    'connection_type': 'Leaf-Spine',
    'device_a': 'Rail1-S1',
    'port_a': 'Ethernet256',
    'port_a_info': {             # Full port details
        'admin': 'up',
        'oper': 'down',
        'type': '400G-CR8',
        'speed': '400G',
        'fec': 'rs',
        ...
    },
    'device_b': 'Rail1-L1',
    'port_b': 'Unknown',         # Or detailed info if available
    'port_b_info': {...},
    'expected': 8,               # Expected link count
    'diagnosis': 'Bad Cable/Transceiver/Port: Admin up but Oper down',
    'troubleshooting': [         # Specific steps
        'Reseat transceiver on both ends',
        'Check cable for damage',
        'Try cable replacement'
    ]
}
```

---

## Output Format

### fabric_validation.md Structure

```markdown
# Fabric Validation & Recommendations

**Generated**: 2026-01-07 10:30:00

---

## Executive Summary

**Fabric Efficiency**: 98.5% (142/144 leaf-spine links active)

### Rail Status Summary
| Rail | Leaf-Spine | Spine-SSP | Leaf-Host | Active Links |
|------|------------|-----------|-----------|--------------|
| Rail1 | ✅ | ✅ | ✅ | 72 / 72 |
| Rail2 | ✅ | ⚠️ | ✅ | 70 / 72 |

### Validation Checks Performed
| Category | Status | Pass | Warn | Fail | Detail |
|----------|--------|------|------|------|--------|
| Connectivity | ✅ PASS | 96 | 0 | 0 | [Details](#connectivity-checks) |
| Missing Links | ❌ FAIL | 0 | 0 | 2 | [Details](#detailed-analysis-of-missing-links) |
| Configuration | ✅ PASS | 16 | 0 | 0 | [Details](#configuration--health-issues) |
| Cable Swaps | ⚠️ WARN | 0 | 1 | 0 | [Details](#cable-swap-analysis) |
| Physical Layer | ✅ PASS | 144 | 0 | 0 | [Details](#physical-layer-validation) |
| Topology | ✅ PASS | 144 | 0 | 0 | [Details](#topology-consistency) |
| Rail Balance | ✅ PASS | 4 | 0 | 0 | [Details](#rail-balance-analysis) |
| Capacity | ✅ PASS | 24 | 0 | 0 | [Details](#capacity--oversubscription) |

---

## Configuration & Health Issues

✅ **No Action Required**: All hosts have consistent configuration with no RDMA/IP mismatches detected.

---

## Cable Swap Analysis

### Detected Cable Swaps (1)

| Host:Interface | RDMA Dev | Current Link | Recommended Link |
|----------------|----------|--------------|------------------|
| node01:enp81s0 | ionic_0 | Rail2-L1:Ethernet16 | Rail1-L1:Ethernet16 |

**💡 Recommendations**:
1. **Physical Cable Swaps**: For each entry above, physically swap the cable from the 'Current Link' to the 'Recommended Link'
2. **Verification**: After swapping, verify with `ip addr` and `ibstat` that IP and RDMA device align correctly
3. **Documentation**: Update physical cable documentation to reflect correct topology
4. **Root Cause**: If swaps are frequent, review initial cabling process and labeling standards

---

## Detailed Analysis of Missing Links

### Missing Link: Rail2-S1 (Ethernet256) ↔ Rail2-L1

**Rail**: Rail2
**Connection Type**: Leaf-Spine
**Expected**: 8 links
**Diagnosis**: Bad Cable/Transceiver/Port: Admin up but Oper down

#### Port Status Details

| Side | Device | Port | Admin | Oper | Type | Speed | Lanes | MTU | FEC | Alias | VLAN |
|------|--------|------|-------|------|------|-------|-------|-----|-----|-------|------|
| **A (Spine)** | Rail2-S1 | Ethernet256 | up | down | 400G-CR8 | 400G | 0,1,2,3,4,5,6,7 | 9100 | rs | Eth1/1 | - |
| **B (Leaf)** | Rail2-L1 | Ethernet256 | up | up | 400G-CR8 | 400G | 0,1,2,3,4,5,6,7 | 9100 | rs | Eth1/1 | - |

**Troubleshooting Steps**:

1. **Bad Cable/Transceiver**: Most likely a physical layer issue
   - Reseat transceiver on both ends
   - Check fiber/cable for damage
   - Try cable replacement if reseating doesn't resolve

---

**💡 Overall Recommendations for Missing Links**:
1. **Priority**: Address 1 bad cable connections first (physical layer)
2. **Configuration**: Fix 0 configuration issues (admin down ports)
3. **Systematic Approach**: Work through missing links by rail to minimize disruption
4. **Verification**: After fixes, re-run fabric validation to confirm resolution
5. **Documentation**: Update topology diagrams if physical changes are made

---

## Rail Balance Analysis

✅ **No Action Required**: All leaf switches have the expected distribution of 4 hosts each.

---

## Physical Layer Validation

✅ **No Action Required**: All links have matching speed, FEC settings, and no errors detected.

---

## Congestion Audit
✅ **No Action Required**: Congestion management checks passed (Transport: uec).

---

## Intelligent Fixation Plan
✅ **No Action Required**: No cable swaps or rewiring necessary.

---

## Capacity & Oversubscription

✅ **No Action Required**: All devices have adequate uplink capacity with 1:1 or better ratios.

---

## Topology Validation Table

### Connectivity Checks (96 total)

| ID | Connection | Exp | Act | Status | Details |
|----|------------|-----|-----|--------|---------|
| LS-001 | Rail1-L1 ↔ Rail1-S1 | 8 | 8 | ✅ PASS | All links OK |
| LS-002 | Rail1-L1 ↔ Rail1-S2 | 8 | 8 | ✅ PASS | All links OK |
...
| SS-001 | Rail1-S1 ↔ SSP1 | 18 | 18 | ✅ PASS | All links OK |
...

```

---

## Configuration

### fabric_rules.yaml

**Location**: `results/fabric_discovery/fabric_rules.yaml`

**Structure**:
```yaml
validation_rules:
  # GLOBAL - Network-wide settings
  global:
    mtu: 9100        # Dynamically discovered from switch ports
    speed: '400G'    # Dynamically discovered from links
    fec: 'rs'        # Dynamically discovered from switch ports
    host_nics: 8
    total_host_links: 208
    total_switch_links: 116

  # NODES - Discovered device counts
  nodes:
    hosts: 26
    leaves: 4
    spines: 4
    superspines: 2

  # LINKS - Expected link counts per connection type
  links:
    leaf_spine_l1: 14
    leaf_spine_l2: 14
    spine_superspine: 18
    hosts_per_leaf: 7

  # ERROR THRESHOLDS - Validation criteria for physical layer
  error_thresholds:
    symbol_errors: 0
    crc_errors: 0
    flaps: 5

  # IP PATTERN - Expected IP addressing scheme
  ip_pattern: "172.<RailSubnet>.<LeafGroup>.<HostID>"

  # RAIL ALIGNMENT - Grouping of RDMA devices by network rail (based on IP subnets)
  rail_alignment:
    Rail1: ['ionic_4', 'ionic_5', 'ionic_7', 'ionic_8']
    Rail2: ['ionic_0', 'ionic_1', 'ionic_2', 'ionic_3']

  # RAIL BALANCE - Host distribution rules across leaf switches
  rail_balance:
    allowed_rails_per_leaf: [6, 7, 8]
    enforce_balance: true

  # RDMA SUBNETS - Mapping of RDMA devices to IP subnets (second octet)
  rdma_subnets:
    ionic_0: 65
    ionic_1: 129
    # ...

  # TOPOLOGY - Port range definitions for switch interconnections
  topology:
    leaf_spine_ports:
      l1_s1: {start: 1, end: 32, step: 1}
      # ...

  # HOST EXCEPTIONS - Hosts to exclude from validation (add manually if needed)
  host_exceptions: {}
```

**Customization**:
1. Edit `fabric_rules.yaml` to match your design
2. Adjust port ranges, expected counts, thresholds
3. Re-run validation - automatically uses new rules

---

## Usage Guide

### Basic Usage

```bash
# Run fabric discovery (includes analysis)
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# View validation report
cat results/fabric_discovery/fabric_validation.md

# View health metrics
cat results/fabric_discovery/health_score.csv
```

### Advanced Usage

#### 1. Standalone Analysis

```bash
# Run analyzer on existing topology.json
cd /path/to/scaleout-utils
python3 scripts/fabric_analyzer.py results/fabric_discovery/topology.json results/fabric_discovery/
```

#### 2. Custom Rules

```bash
# 1. Generate default rules
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# 2. Edit rules
vi results/fabric_discovery/fabric_rules.yaml

# 3. Re-run validation
python3 scripts/fabric_analyzer.py results/fabric_discovery/topology.json results/fabric_discovery/
```

#### 3. Integration with CI/CD

```bash
#!/bin/bash
# validate-fabric.sh

# Run discovery
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# Check for critical issues
CRITICAL=$(jq -r '.summary.critical' results/fabric_discovery/topology.json)

if [ "$CRITICAL" -gt 0 ]; then
    echo "❌ Fabric validation failed: $CRITICAL critical issues"
    cat results/fabric_discovery/fabric_validation.md
    exit 1
else
    echo "✅ Fabric validation passed"
    exit 0
fi
```

#### 4. Diff Before/After Changes

```bash
# Before maintenance
cp results/fabric_discovery/fabric_validation.md validation_before.md
cp results/fabric_discovery/health_score.csv health_before.csv

# Perform maintenance
# ...

# After maintenance
ansible-playbook -i config/inventory.ini fabric_discovery.yaml

# Compare
diff validation_before.md results/fabric_discovery/fabric_validation.md
diff health_before.csv results/fabric_discovery/health_score.csv
```

---

## Troubleshooting Guide

### Issue: False Positive Missing Links

**Symptom**: Links reported as missing that are intentionally not connected

**Cause**: Expected port range doesn't match actual design

**Fix**:
```yaml
# Edit fabric_rules.yaml
topology:
  expected_links:
    leaf_spine_l1: 6  # Changed from 8
```

### Issue: Incorrect Port Ranges

**Symptom**: All links show as "unexpected" ports

**Cause**: Port range definitions don't match switch configuration

**Fix**:
```yaml
# Edit fabric_rules.yaml
topology:
  leaf_spine_ports:
    l1_s1: {start: 128, end: 160, step: 4}  # Custom range
```

### Issue: Cable Swap Recommendations Incorrect

**Symptom**: Swap recommendations don't align with physical reality

**Cause**: LLDP data may be stale or incorrect

**Fix**:
1. Restart lldpd on affected hosts: `sudo systemctl restart lldpd`
2. Wait 30 seconds for LLDP convergence
3. Re-run discovery

### Issue: Too Many Configuration Warnings

**Symptom**: Many RDMA/IP mismatch warnings on working cluster

**Cause**: `fabric_rules.yaml` doesn't match your IP scheme

**Fix**:
```yaml
# Edit fabric_rules.yaml
validation_rules:
  rdma_subnets:
    ionic_0: <your_subnet_id>  # Update to match your design
```

---

## API Reference

### Command Line

```bash
python3 scripts/fabric_analyzer.py <topology_json> <output_dir>
```

**Arguments**:
- `topology_json`: Path to `fabric_topology.json` (required)
- `output_dir`: Directory for output files (required)

**Output Files**:
- `fabric_validation.md`: Comprehensive validation report


### Python API

```python
from fabric_analyzer import FabricValidator, FabricModel, FabricDesignSpec

# Load topology
model = FabricModel('results/fabric_discovery/topology.json')

# Create validator with custom rules
validator = FabricValidator(
    model=model,
    output_dir='results/fabric_discovery'
)

# Run validation
validator.validate_leaf_spine()
validator.validate_spine_superspine()
validator.validate_rail_balance()
validator.validate_redundancy()
validator.validate_capacity()

# Generate report
validator.generate_report()

# Access results
print(f"Total Issues: {len(validator.issues)}")
print(f"Health Score: {validator.calculate_health()}")
```

---

## Best Practices

### 1. Regular Validation

- **Daily**: Run automated checks via cron
- **Post-Change**: Validate after any configuration or cabling changes
- **Pre-Deployment**: Validate before rolling out new workloads

### 2. Baseline Establishment

```bash
# Capture known-good state
ansible-playbook -i config/inventory.ini fabric_discovery.yaml
cp results/fabric_discovery/fabric_validation.md baseline_validation.md
cp results/fabric_discovery/health_score.csv baseline_health.csv
```

### 3. Progressive Fixes

- Address critical issues first (no uplink, admin down ports)
- Fix bad cables/transceivers next
- Optimize configuration issues last
- Validate after each fix iteration

### 4. Documentation

- Keep `fabric_rules.yaml` in version control
- Document any exceptions in `host_exceptions`
- Maintain changelog of topology modifications

### 5. Monitoring Integration

```bash
# Extract metrics for time-series monitoring
jq -r '.[] | "\(.rail),\(.leaf_spine_pass),\(.spine_ssp_pass),\(.issues)"' \
  results/fabric_discovery/health_score.csv
```

---

## Changelog

### Version 2.0 (2026-01-07)
- ✅ Externalized topology rules to `fabric_rules.yaml`
- ✅ Added comprehensive recommendations for all sections
- ✅ Implemented "No Action Required" for passing sections
- ✅ Fixed port range definitions based on actual topology
- ✅ Standardized status icons (✅ PASS, ❌ FAIL, ⚠️ WARN)
- ✅ Enhanced Executive Summary with validation checks table
- ✅ Added health_score.csv export
- ✅ Improved missing link diagnosis logic

### Version 1.0 (2026-01-05)
- Initial class-based implementation
- Multi-tier connectivity validation
- Physical layer monitoring
- Redundancy checks
- Capacity analysis

---

## Support

For issues, feature requests, or questions:
1. Review this documentation
2. Check `fabric_rules.yaml` configuration
3. Examine `fabric_validation.md` detailed output
4. Consult troubleshooting guide above

---

**End of Documentation**
