# Switch Diagnostics & Fabric Optimization Strategy

This guide provides a comprehensive handbook for diagnosing, validating, debugging, and optimizing 5-stage CLOS Layer 3 Ethernet/RoCE fabrics (Leaf, Spine, Superspine) running SONiC OS. It moves beyond reactive troubleshooting to a systematic engineering approach for achieving production-grade, lossless RDMA fabrics.

---

## Table of Contents

1. [Fabric Design Strategy](#fabric-design-strategy)
2. [Configuration Normalization](#configuration-normalization)
3. [Role-Based Architecture](#role-based-architecture)
4. [RoCEv2 Lossless QoS Design](#rocev2-lossless-qos-design)
5. [WRED/ECN Standardization](#wredecn-standardization)
6. [ARS Adaptive Routing](#ars-adaptive-routing)
7. [Validation Workflow](#validation-workflow)
8. [Observability & Telemetry](#observability--telemetry)
9. [Automation & Lifecycle](#automation--lifecycle)
10. [Diagnostic Phases Reference](#diagnostic-phases-reference)

---

## Fabric Design Strategy

### 1. Establish Target Fabric Design

**Objective**: Document a reference 5-stage CLOS architecture as the single source of truth for configuration and validation.

#### 5-Stage CLOS Architecture

```text
┌──────────────────────────────────────────────────────────────┐
│                    SUPERSPINE (Tier 5)                       │
│  Role: Global aggregation, shared ASN per layer              │
│  Ports: 400G, Full-mesh to all Spine Pods                    │
└──────────────────────────────────────────────────────────────┘
                             ▲
                             │ (ECMP paths)
                             ▼
┌──────────────────────────────────────────────────────────────┐
│                      SPINE (Tier 3/4)                        │
│  Role: Transit-only, ECMP routing, shared ASN per pod        │
│  Ports: 400G, Full-mesh to Leaves + Superspines              │
└──────────────────────────────────────────────────────────────┘
                             ▲
                             │ (ECMP paths)
                             ▼
┌──────────────────────────────────────────────────────────────┐
│                       LEAF (Tier 1/2)                        │
│  Role: Access to hosts, EVPN VTEPs, unique ASN per switch    │
│  Downlinks: 100G/200G to servers                             │
│  Uplinks: 400G to Spines                                     │
└──────────────────────────────────────────────────────────────┘
```

#### Per-Tier Design Parameters

| Tier           | BGP ASN Model                           | Port Speeds              | Oversubscription    | ECMP Paths |
| -------------- | --------------------------------------- | ------------------------ | ------------------- | ---------- |
| **Leaf**       | Unique ASN per leaf (e.g., 65001-65032) | Down: 100/200G, Up: 400G | 2:1 or non-blocking | 32-64      |
| **Spine**      | Shared ASN per pod (e.g., 65100)        | 400G uniform             | Non-blocking        | 32-64      |
| **Superspine** | Single ASN per layer (e.g., 65200)      | 400G uniform             | Non-blocking        | 16-32      |

#### BGP/EVPN Underlay/Overlay Model

**eBGP Underlay**:

- Each leaf has a unique ASN (e.g., `65001`, `65002`, ...)
- Spines share an ASN per pod (e.g., `65100`)
- Superspines use a single ASN (e.g., `65200`)
- BFD enabled for sub-second failure detection
- Point-to-point /31 or /30 addressing on inter-switch links

**EVPN Overlay** (if applicable):

- iBGP EVPN sessions to route reflectors or eBGP EVPN over underlay
- Type-2 (MAC/IP) and Type-5 (IP Prefix) routes for Layer 2/3 VPN services
- VTEPs on leaves for tenant overlay networks

---

## Configuration Normalization

### 2. Normalize Base SONiC Configuration

**Problem**: Current configuration has accumulated via ad-hoc `vi` edits, `chmod 777`, and manual CLI sessions, leading to drift across switches.

**Solution**: Rebuild from clean, version-controlled templates stored in Git.

#### Steps

1. **Disable ZTP** (Zero Touch Provisioning):

   ```bash
   sudo config ztp disable

   ```

2. **Create Golden Template**:
   - Start with a minimal `config_db.json` containing only:
     - Management interface (`eth0`) configuration
     - Hostname convention: `{role}-{pod}-{index}` (e.g., `leaf-01-01`, `spine-02-03`)
     - Loopback addressing: `/32` from reserved management block
     - NTP/DNS/Syslog servers

3. **Deploy via Config Reload**:

   ```bash
   sudo config reload -y /path/to/config_db.json

   ```

4. **Standardize Interface Naming**:
   - Use SONiC MF-CLI (Management Framework CLI) conventions
   - Map physical ports to logical `Ethernet0`, `Ethernet4`, etc.
   - Document breakout modes in templates (e.g., `1x400G`, `4x100G`)

5. **Version Control**:

   ```bash
   # Store templates in Git
   git add config_templates/{leaf,spine,superspine}_base.json
   git commit -m "Initial golden configs per tier"

   ```

---

## Role-Based Architecture

### 3. Standard Leaf / Spine / Superspine Roles

#### Leaf Configuration Template

**Responsibilities**:

- Access-facing: VLANs, VRFs, EVPN VTEPs
- eBGP sessions to all local spines
- RoCE QoS ingress classification and PFC enablement

**Template Components**:

```json
{
    "DEVICE_METADATA": {
        "localhost": {
            "hostname": "leaf-01-01",
            "type": "ToRRouter",
            "bgp_asn": "65001"
        }
    },
    "LOOPBACK_INTERFACE": {
        "Loopback0|10.255.0.1/32": {}
    },
    "BGP_NEIGHBOR": {
        "10.1.1.0": {
            "asn": "65100",
            "name": "spine-01-01"
        }
    },
    "PFC_PRIORITY": {
        "Ethernet0": {
            "3": "on",
            "4": "on"
        }
    }
}
```

#### Spine Configuration Template

**Responsibilities**:

- Pure transit: No VLANs, no host-facing services
- ECMP routing with dedicated loopbacks
- eBGP to leaves (downlinks) and superspines (uplinks)

**Template Components**:

```json
{
    "DEVICE_METADATA": {
        "localhost": {
            "hostname": "spine-01-01",
            "type": "SpinRouter",
            "bgp_asn": "65100"
        }
    },
    "LOOPBACK_INTERFACE": {
        "Loopback0|10.255.1.1/32": {}
    },
    "BGP_NEIGHBOR": {
        "10.2.1.0": {
            "asn": "65001",
            "name": "leaf-01-01"
        }
    }
}
```

#### Superspine Configuration Template

**Responsibilities**:

- Aggregate spine pods
- Single ASN per layer
- No host traffic, pure inter-pod routing

**Generate Role-Specific Templates**:

- BGP neighbors with BFD
- Interface descriptions: `"description": "to-spine-02-01-Ethernet4"`
- Route-maps for traffic engineering (if needed)

---

## RoCEv2 Lossless QoS Design

### 4. Design RoCEv2 Lossless QoS Policy

**Problem**: Iterative CLI tuning has resulted in inconsistent QoS profiles across the fabric.

**Solution**: Define a single, fabric-wide RoCEv2 lossless profile based on published guidelines.

#### Lossless Ethernet Design Principles

1. **PFC Enablement**:
   - Enable on **Priority 3** (or 3 & 4) for RoCE traffic
   - **Do NOT** enable on all priorities (causes deadlock)

2. **PFC Watchdog**:
   - Detect PFC storms and take corrective action
   - Recommended: `action: drop`, `detect_time: 200ms`, `restore_time: 400ms`

3. **Buffer Sizing**:
   - Size based on: **RTT × Bandwidth / 8**
   - Example for 400G, 10µs RTT: `(10 × 10^-6 s) × (400 × 10^9 bps) / 8 = 500KB`
   - Add margin for bursts: 1-2MB per port

#### Config DB Implementation

```json
{
    "PFC_PRIORITY": {
        "Ethernet0-508": {
            "3": "on",
            "4": "on"
        }
    },
    "PFC_WD": {
        "Ethernet0-508": {
            "action": "drop",
            "detection_time": "200",
            "restoration_time": "400"
        }
    },
    "BUFFER_PG": {
        "Ethernet0|3-4": {
            "profile": "pg_lossless_400g"
        }
    },
    "BUFFER_PROFILE": {
        "pg_lossless_400g": {
            "pool": "ingress_lossless_pool",
            "size": "1048576",
            "dynamic_th": "0",
            "xon": "18432",
            "xoff": "184320"
        }
    },
    "QUEUE": {
        "Ethernet0|3": {
            "scheduler": "scheduler.0",
            "wred_profile": "ROCE"
        }
    }
}
```

**Apply Fabric-Wide**:

- Use Ansible templates to deploy identical QoS profiles to all leaves
- Spines/Superspines: Match lossless behavior to avoid asymmetry

---

## WRED/ECN Standardization

### 5. Standardize WRED/ECN and Queue Thresholds

**Problem**: Dozens of conflicting threshold values (e.g., `min: 1`, `max: 4096-16384`) from experimentation.

**Solution**: Derive thresholds analytically from BDP and target queueing delay.

#### WRED/ECN Threshold Derivation

**Target**: Keep queue depth ≤ 1 RTT to minimize latency inflation.

**Formula**:

- `min_threshold` = **BDP × 0.25** (start marking early)
- `max_threshold` = **BDP × 1.0** (aggressive marking)
- `drop_probability` = **10-20%** (for excess traffic)

**Example** (400G link, 10µs RTT):

- BDP = `(10 × 10^-6 s) × (400 × 10^9 bps) / 8 / 1500 bytes ≈ 333 packets`
- `min_threshold` = `256 packets` (round down)
- `max_threshold` = `1024 packets` (4× min)
- `drop_probability` = `20%`

**Config DB Implementation:**

```json
{
    "WRED_PROFILE": {
        "ROCE": {
            "ecn": "ecn_green",
            "green_drop_probability": "20",
            "green_max_threshold": "1024",
            "green_min_threshold": "256",
            "wred_green_enable": "true"
        }
    }
}
```

**SONiC CLI Equivalent**:

```bash
config qos wred-policy ROCE \
  --ecn green \
  --green_min_threshold 256 \
  --green_max_threshold 1024 \
  --green_drop_probability 20
```

**Apply to Queue 3 (RoCE)**:

```bash
config queue wred Ethernet0-508 3 ROCE
```

**Validation**:

```bash
show qos wred-policy ROCE

# Verify: min=256, max=1024, drop=20%, ecn=green
```

---

## ARS Adaptive Routing

### 6. Rationalize ARS (Adaptive Routing) Configuration

**Problem**: Switching between `packet-random`, `fixed`, `packet-quality`, and `flowlet-quality` modes without systematic testing.

**Solution**: Select one mode based on vendor recommendations and validate under load.

#### ARS Mode Selection

| Mode                | Use Case             | Pros                     | Cons                            |
| ------------------- | -------------------- | ------------------------ | ------------------------------- |
| **fixed**           | Static ECMP          | Simple, predictable      | No adaptation to congestion     |
| **packet-random**   | Per-packet spray     | Max entropy              | Reordering issues               |
| **packet-quality**  | Per-packet + quality | Better than random       | Still reorders                  |
| **flowlet-quality** | Flow-aware + quality | **Recommended for RoCE** | Requires flowlet timeout tuning |

**Recommendation**: **`flowlet-quality`** for RoCE fabrics.

**Config DB Implementation:**

```json
{
    "ARS": {
        "global": {
            "mode": "flowlet-quality",
            "flowlet_timeout": "512"
        }
    },
    "ARS_TABLE": {
        "Ethernet0-508": {
            "priority": "3,4",
            "mode": "flowlet-quality"
        }
    }
}
```

**SONiC CLI**:

```bash
config ars mode flowlet-quality
config ars flowlet-timeout 512
```

**Bind to RoCE Queues Only**:

- Apply ARS only on inter-switch fabrics (leaf↔spine, spine↔superspine)
- **Do NOT** apply to host-facing ports (causes reordering on single flows)

**Validation**:

```bash
show ars

# Expected: mode=flowlet-quality, flowlet_timeout=512
```

---

## Validation Workflow

### 7. Implement Repeatable Validation Workflow

**Goal**: Replace manual `show` commands with automated, SLO-driven tests.

#### Validation Phases

Use `switch_debug.yaml` with tags for phased validation:

```bash
# Phase 1: Physical link health
ansible-playbook switch_debug.yaml --tags phase1

# Phase 2: BGP underlay convergence
ansible-playbook switch_debug.yaml --tags phase2

# Phase 3: PFC and congestion
ansible-playbook switch_debug.yaml --tags phase3

# Phase 4: Signal integrity (FEC, errors)
ansible-playbook switch_debug.yaml --tags phase4

# Phase 5: Optimized settings (WRED, PFC, ARS)
ansible-playbook switch_debug.yaml --tags phase5

# All phases
ansible-playbook switch_debug.yaml
```

#### Pass/Fail SLOs

| Check            | SLO                             | Severity |
| ---------------- | ------------------------------- | -------- |
| **Link Status**  | All ports UP/UP                 | FAIL     |
| **BGP Sessions** | All neighbors Established       | FAIL     |
| **ECMP Paths**   | ≥32 paths per destination       | WARN     |
| **PFC RX/TX**    | 0 frames (no congestion)        | FAIL     |
| **Queue Drops**  | 0 drops on UC3/UC4              | FAIL     |
| **ECN Marks**    | <1% of total packets            | WARN     |
| **WRED Policy**  | Matches target thresholds       | FAIL     |
| **ARS Mode**     | Configured as `flowlet-quality` | FAIL     |
| **Telemetry**    | Service active                  | WARN     |

#### Synthetic Load Testing

After configuration changes, run controlled load tests:

```bash
# Generate RoCE traffic with rccl-tests or ib_write_bw
# Monitor PFC counters in real-time
watch -n1 'show pfc counters | grep -v "^Interface"'

# Clear counters before test
sonic-clear pfccounters
sonic-clear queuecounters

# Run test workload
./rccl-tests/build/all_reduce_perf -b 8M -e 1G -f 2 -g 8

# Check for PFC storms or queue drops
show pfc counters
show queue counters | grep UC3
```

---

## Observability & Telemetry

### 8. Telemetry, Logging, and Observability

**Goal**: Continuous monitoring instead of reactive `show` commands.

#### Enable SONiC Telemetry Service

```bash
# Check status
sudo systemctl status telemetry

# Enable if inactive
sudo systemctl enable telemetry
sudo systemctl start telemetry
```

#### Telemetry Exports

Configure gNMI/streaming telemetry to export:

| Metric                 | Path                                                                                   | Purpose                    |
| ---------------------- | -------------------------------------------------------------------------------------- | -------------------------- |
| **Interface Counters** | `/interfaces/interface[name=*]/state/counters`                                         | RX/TX bytes, errors, drops |
| **Queue Counters**     | `/qos/queues/queue[name=*]/state`                                                      | Per-queue depth, drops     |
| **PFC Counters**       | `/qos/interfaces/interface[id=*]/output/priority-groups`                               | PFC RX/TX frames           |
| **ECN Marks**          | `/qos/interfaces/interface[id=*]/output/queues/queue[name=*]/state/ecn-marked-packets` | ECN marking rate           |
| **BGP Sessions**       | `/network-instances/network-instance[name=*]/protocols/protocol[identifier=BGP]`       | Session state, prefixes    |
| **CPU/Memory**         | `/system/processes`, `/system/memory`                                                  | Health monitoring          |

#### Dashboard by Tier

**Leaf Dashboard**:

- Host-facing port utilization
- PFC RX (backpressure from hosts)
- ECN marking rate on UC3/UC4

**Spine Dashboard**:

- Transit utilization (leaf↔superspine)
- Queue depth across all ports
- BGP session count (should be constant)

**Superspine Dashboard**:

- Inter-pod traffic patterns
- ECMP hash distribution
- Any anomalies (drops, errors)

#### Alerting Rules

```yaml
# Example Prometheus alerting rules

groups:
  - name: sonic_fabric
    rules:
      - alert: PFCStorm
        expr: rate(sonic_pfc_rx_frames[1m]) > 100
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "PFC storm detected on {{ $labels.interface }}"

      - alert: QueueDrops
        expr: increase(sonic_queue_drops[5m]) > 0
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: "Queue drops on {{ $labels.interface }} queue {{ $labels.queue }}"
```

---

## Automation & Lifecycle

### 9. Automation and Lifecycle Management

**Goal**: Zero manual CLI work. All changes via Git → CI/CD → Ansible.

#### Ansible Role Structure

```text
roles/
├── sonic_base/
│   ├── tasks/
│   │   └── main.yml
│   └── templates/
│       └── config_db.j2
├── sonic_leaf/
│   ├── vars/
│   │   └── main.yml
│   └── templates/
│       ├── bgp_neighbors.j2
│       └── qos_policy.j2
├── sonic_spine/
└── sonic_superspine/
```

#### Example Playbook

```yaml
---
- name: Deploy SONiC Configuration
  hosts: leaf_switches
  roles:
    - sonic_base
    - sonic_leaf

  tasks:
    - name: Validate config syntax
      shell: |
        sonic-cfggen -j {{ config_db_path }} --print-valid
      delegate_to: localhost

    - name: Deploy config via config replace
      shell: |
        sudo config replace {{ config_db_path }}
      when: config_mode == "replace"

    - name: Deploy config via config reload
      shell: |
        sudo config reload -y -l {{ config_db_path }}
      when: config_mode == "reload"

    - name: Verify deployment
      include_role:
        name: switch_debug
```

#### Change Control Pipeline

```mermaid

graph LR
    A[Edit Template in Git] --> B[Syntax Validation]
    B --> C[Virtual SONiC Test]
    C --> D{Tests Pass?}
    D -->|No| E[Reject PR]
    D -->|Yes| F[Merge to Main]
    F --> G[Deploy via Ansible]
    G --> H[Run switch_debug.yaml]
    H --> I{SLOs Met?}
    I -->|No| J[Rollback]
    I -->|Yes| K[Success]
```

#### New Switch Onboarding

```bash
# 1. Add to inventory
vim inventory/hosts.ini

[leaf_switches]
leaf-01-05 ansible_host=10.0.0.105

# 2. Generate config from template
ansible-playbook generate_config.yaml --limit leaf-01-05

# 3. Deploy config
ansible-playbook deploy_config.yaml --limit leaf-01-05

# 4. Validate
ansible-playbook switch_debug.yaml --limit leaf-01-05
```

---

## Diagnostic Phases Reference

### Tool Matrix

| Debug Phase          | Primary Playbook     | Key Checks                            | Tags                     |
| -------------------- | -------------------- | ------------------------------------- | ------------------------ |
| **Physical Link**    | `switch_debug.yaml`  | Interface status, speed, zombie links | `phase1`, `physical`     |
| **Routing**          | `switch_debug.yaml`  | BGP sessions, ECMP paths              | `phase2`, `routing`      |
| **Congestion**       | `switch_debug.yaml`  | PFC counters, queue drops             | `phase3`, `congestion`   |
| **Signal Integrity** | `switch_debug.yaml`  | FEC, transceiver DOM, errors          | `phase4`, `si`           |
| **Optimization**     | `switch_debug.yaml`  | WRED, PFC, ARS validation             | `phase5`, `optimization` |
| **Host Diagnostics** | `nic_debug.yaml`     | PCIe, RDMA state, ECN                 | All                      |
| **Config Backup**    | `switch_config.yaml` | Save running config to JSON           | Default                  |
| **Config Restore**   | `switch_config.yaml` | Load configs (merge/replace)          | `--tags load`            |

### Phase 1: Physical & Data Link

**Goal**: All links UP/UP at correct speed (400G).

**Checks**:

- Interface status (`show interfaces status`)
- Transceiver presence (`show interfaces transceiver presence`)
- Link flapping (`show interface counters -a | grep Down`)

**Output**: PASS/FAIL for zombie links and port speeds.

### Phase 2: Routing & ECMP

**Goal**: BGP sessions established, ECMP paths available.

**Checks**:

- BGP summary (`show ip bgp summary`)
- Route table ECMP paths (`ip route show | grep nexthop`)
- EVPN routes (if applicable)

**Output**: PASS/FAIL for BGP sessions and ECMP.

### Phase 3: Congestion & PFC

**Goal**: Zero PFC activity and queue drops under normal load.

**Checks**:

- PFC counters (`show pfc counters`)
- Queue drops (`show queue counters`)
- Interface error counters

**Output**: PASS/FAIL for PFC activity and drops.

### Phase 4: Signal Integrity

**Goal**: Zero RX/TX errors, FEC enabled.

**Checks**:

- Interface error counters (`show interface counters errors`)
- FEC mode (`show interfaces status | grep FEC`)
- Transceiver DOM (`show interfaces transceiver dom`)

**Output**: PASS/FAIL/WARN for errors and FEC.

### Phase 5: Optimization Validation

**Goal**: Verify optimized QoS, WRED, PFC, and ARS settings.

**Checks**:

- WRED ROCE policy (`show qos wred-policy ROCE`)
- PFC priorities and watchdog (`show pfc priority`)
- ARS mode (`show ars`)
- UC3 queue health (`show queue counters | grep UC3`)
- Config DB consistency
- Telemetry service status

**Output**: Detailed compliance report with PASS/FAIL/WARN per setting.

---

## Quick Reference Commands

### SONiC Switch Commands

```bash
# Physical Layer
show interfaces status
show interfaces transceiver presence
show interfaces transceiver dom

# Routing
show ip bgp summary
show ip route
vtysh -c 'show ip bgp neighbors'

# QoS & PFC
show pfc counters
show pfc priority
show queue counters
show buffer priority-group
show qos wred-policy ROCE

# ARS
show ars
show running-configuration | grep ars

# Diagnostics
show interface counters errors
show lldp neighbors
sonic-clear pfccounters
sonic-clear queuecounters

# Configuration
show running-configuration
config save -y
config reload -y
sudo cat /etc/sonic/config_db.json | jq
```

### Ansible Commands

```bash
# Run all diagnostic phases
ansible-playbook switch_debug.yaml

# Run specific phase
ansible-playbook switch_debug.yaml --tags phase5

# Target specific switches
ansible-playbook switch_debug.yaml --limit leaf-01-*

# Backup configs
ansible-playbook playbooks/networking/switch_config.yaml

# Restore configs
ansible-playbook playbooks/networking/switch_config.yaml --tags backupload
```

---

## Summary

This strategy moves from reactive troubleshooting to proactive optimization:

1. **Design First**: Document reference architecture before touching CLI
2. **Templates Over CLI**: All config via version-controlled JSON
3. **Roles Not Switches**: Think in leaf/spine/superspine roles
4. **Analytics Over Guesses**: WRED thresholds from BDP calculations
5. **One Profile, Not Many**: Single QoS/WRED/ARS config per tier
6. **Test Don't Hope**: SLO-driven validation after every change
7. **Observe Don't React**: Continuous telemetry vs. manual `show` commands
8. **Automate Don't Type**: Ansible/Git for all lifecycle operations
9. **Validate Then Deploy**: CI/CD pipeline with virtual SONiC tests

**Result**: A predictable, debuggable, optimized RoCE fabric that scales from 10 to 1000+ switches.
