#!/usr/bin/env python3
"""
Fabric Report Generator
Generates comprehensive Markdown, and CSV reports from discovered fabric topology
and validation analysis data. This script consumes JSON output from fabric_discovery.py
and fabric_analyzer.py.
"""

import json
import argparse
import os
import re
import csv
from datetime import datetime
from collections import defaultdict, Counter
from itertools import groupby
from operator import itemgetter
from types import SimpleNamespace

# ==============================================================================
# Helper Functions
# ==============================================================================

def extract_port_num(port_name):
    """Extract numeric port ID."""
    match = re.search(r'(\d+)', str(port_name))
    return int(match.group(1)) if match else 0

def shorten(name):
    """Shorten hostnames for visualization."""
    if "smci355" in name.lower():
        match = re.search(r'g\d+-\d+', name)
        if match: return match.group(0)
    return name

def condense_ranges(items):
    """Condense a list of integers into ranges (e.g. 1-4, 8)."""
    if not items: return ""
    items = sorted(list(set(items)))
    ranges = []
    for k, g in groupby(enumerate(items), lambda x: x[0]-x[1]):
        group = list(map(itemgetter(1), g))
        if len(group) > 1:
            ranges.append(f"{group[0]}–{group[-1]}")
        else:
            ranges.append(str(group[0]))
    return ", ".join(ranges)

def condense_hostnames(hosts):
    """Condense simple hostname lists like node01..node04."""
    if not hosts: return ""
    parsed = []
    for h in hosts:
        m = re.match(r'^(.*?)(\d+)(.*)$', h)
        if m:
            parsed.append((m.group(1), int(m.group(2)), m.group(3)))
        else:
            parsed.append((h, 0, ""))

    parsed.sort(key=lambda x: (x[0], x[2], x[1]))
    results = []
    for (prefix, suffix), group in groupby(parsed, key=lambda x: (x[0], x[2])):
        nums = [x[1] for x in group]
        if prefix or suffix:
            rng = condense_ranges(nums)
            results.append(f"{prefix}{rng}{suffix}")
        else:
            results.append(prefix)
    return ", ".join(results)

def natural_sort_key(value):
    """Natural sort key for interface names (e.g., eth2 before eth10)."""
    if value is None:
        return []
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r'(\d+)', str(value))]

def format_fixed_table(headers, rows):
    """Fixed-width table for markdown code blocks."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    def fmt_row(row_vals):
        return "  ".join(val.ljust(widths[i]) for i, val in enumerate(row_vals))
    lines = [fmt_row(headers), fmt_row(["-" * w for w in widths])]
    lines.extend(fmt_row(r) for r in rows)
    return "\n".join(lines)

def extract_physical_interface(iface_obj):
    """Best-effort physical interface identifier."""
    return (
        iface_obj.get('physical_interface')
        or iface_obj.get('port')
        or iface_obj.get('port_id')
        or iface_obj.get('alias')
        or 'N/A'
    )

def get_rail_groups(model):
    """Group leaf switches by Rail based on hostname."""
    groups = defaultdict(list)
    leafs = model.tiers.get('leaf', [])
    for l in leafs:
        match = re.match(r'^(Rail\d+)', l, re.IGNORECASE)
        if match:
            groups[match.group(1)].append(l)
        else:
            groups['Other'].append(l)
    return groups

def format_port_for_csv(node, raw_port, role):
    """Format port for CSV export: (PortID, PortName)."""
    # Host logic: Port=Name, PortName=""
    if 'Host' in role:
        return raw_port, ""

    # Switch logic: Port=ID, PortName=Name
    # Infer ID from EthernetX -> (X // 8) + 1
    match = re.search(r'Ethernet(\d+)', raw_port, re.IGNORECASE)
    if match:
        val = int(match.group(1))
        pid = (val // 8) + 1
        return str(pid), raw_port

    return raw_port, raw_port

def extract_port_from_alias(alias):
    """Extract physical port number from Alias field for technician use."""
    if not alias or alias in ['Unknown', 'N/A']:
        return 'N/A'
    match = re.search(r'Eth(?:ernet)?1?/(\d+)', alias, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r'etp(\d+)', alias, re.IGNORECASE)
    if match:
        return match.group(1)
    return alias

def iter_role_links(model, role_a, role_b):
    """
    Yield normalized links for a role pair.
    Returns (a_node, b_node, link, a_is_source) where a_node has role_a.
    """
    for link in model.links:
        src = link.get('source')
        dst = link.get('target')
        src_role = model.devices.get(src, {}).get('role')
        dst_role = model.devices.get(dst, {}).get('role')
        if src_role == role_a and dst_role == role_b:
            yield src, dst, link, True
        elif src_role == role_b and dst_role == role_a:
            yield dst, src, link, False

def get_active_devices_from_links(model):
    """Return active devices per role from link endpoints."""
    active = defaultdict(set)
    for link in model.links:
        for endpoint in ('source', 'target'):
            node = link.get(endpoint)
            role = model.devices.get(node, {}).get('role')
            if role:
                active[role].add(node)
    return active


# ==============================================================================
# Models
# ==============================================================================

class FabricModel:
    """Lightweight model for holding topology data from JSON."""
    def __init__(self, data=None):
        self.devices = data.get('devices', {}) if data else {}
        self.links = data.get('links', []) if data else []
        self.summary = data.get('summary', {}) if data else {}
        self.rail_map = data.get('leaf_rail_map', {}) if data else {}
        self.port_errors = data.get('port_errors', []) if data else []

        # Derived Tiers
        self.tiers = defaultdict(list)
        for d, info in self.devices.items():
            self.tiers[info.get('role', 'unknown')].append(d)

class ValidationData:
    """Holds validation results loaded from JSON."""
    def __init__(self, data=None):
        data = data or {}

        # Handle nested 'checks' structure (User modified analyzer)
        checks_raw = data.get('checks', [])
        if isinstance(checks_raw, dict):
            # Nested structure (New)
            self.checks = checks_raw.get('connectivity', [])
            self.phy_checks = checks_raw.get('physical', [])
            self.topo_checks = checks_raw.get('topology', [])
            self.capacity_checks = checks_raw.get('capacity', [])
            self.balance_checks = data.get('balance_checks', []) # Might be missing in new export
        else:
            # Flat structure (Old)
            self.checks = checks_raw
            self.phy_checks = data.get('phy_checks', [])
            self.topo_checks = data.get('topo_checks', [])
            self.capacity_checks = data.get('capacity_checks', [])
            self.balance_checks = data.get('balance_checks', [])

        self.issues = data.get('issues', [])
        self.rail_stats = data.get('rail_stats', {})
        self.mgd_data = data.get('mgd_data', {'missing': [], 'unexpected': []})
        self.fixation_plan = data.get('fixation_plan', []) # Not always present
        self.swap_issues = data.get('swap_issues', [])
        self.config_issues = data.get('config_issues', [])
        self.spec = SimpleNamespace(**data.get('spec', {}))

        # V2 / Advanced fields
        self.bgp_checks = data.get('bgp_checks', [])
        self.bgp_link_mismatches = data.get('bgp_link_mismatches', [])
        self.ip_checks = data.get('ip_checks', [])
        self.congestion_checks = data.get('congestion_checks', [])
        self.rail_topo_checks = data.get('rail_topo_checks', [])
        self.qos_checks = data.get('qos_checks', [])
        self.dcqcn_checks = data.get('dcqcn_checks', [])
        self.pfc_checks = data.get('pfc_checks', [])
        self.pfc_storm_checks = data.get('pfc_storm_checks', [])
        self.cross_layer_checks = data.get('cross_layer_checks', [])
        self.apc_checks = data.get('apc_checks', [])

        # V2 New Checks
        self.lldp_checks = data.get('lldp_checks', [])
        self.mtu_checks = data.get('mtu_checks', [])
        self.ecmp_checks = data.get('ecmp_checks', [])
        self.buffer_checks = data.get('buffer_checks', [])
        self.redundancy_checks = data.get('redundancy_checks', [])
        self.mac_checks = data.get('mac_checks', [])
        self.identity_checks = data.get('identity_checks', [])
        self.history_checks = data.get('history_checks', [])

# ==============================================================================
# Reporting Metadata & Helpers
# ==============================================================================

CHECK_METADATA = {
    "Link State": {
        "check": "Verify that all physical links are administrative UP and operationally UP.",
        "symptom": "Links in DOWN, NotConnected, or Unknown state.",
        "recommendation": "Verify physical cabling, reseat optics, and ensure ports are administratively enabled.",
        "category": "Physical",
        "severity": "Critical"
    },
    "Link Speed": {
        "check": "Verify links have negotiated the correct auto-negotiation and speed settings (e.g. 400G).",
        "symptom": "Links negotiating at lower speeds (e.g. 200G/100G) or failing to train.",
        "recommendation": "Check for cable compatibility, hard-code speed/FEC settings, and replace sub-standard cables.",
        "category": "Physical",
        "severity": "Critical"
    },
    "Link Integrity": {
        "check": "Analyze Data Integrity via FEC uncorrectable error counters.",
        "symptom": "FEC Uncorrectable Error counters incrementing >100/hour.",
        "recommendation": "Clean fiber ends (both sides), inspect for damage, and replace transceiver if errors persist.",
        "category": "Physical",
        "severity": "Critical"
    },
    "Bit Error Rate": {
        "check": "Analyze Signal Quality via Symbol errors and CRC counters.",
        "symptom": "Symbol or CRC errors incrementing >1000/hour.",
        "recommendation": "Clean MPO connectors (3x rotation), verify cable seating, and replace patch cords.",
        "category": "Physical",
        "severity": "Warning"
    },
    "Rx Lane Health": {
        "check": "Verify individual SerDes lane alignment and signal lock.",
        "symptom": "Lane imbalance >3dB, Loss of Signal (LOS), or CDR Lock Loss.",
        "recommendation": "Inspect specific MPO fiber strands, check for polarity mismatch, and replace optic if single-lane failure.",
        "category": "Physical",
        "severity": "Critical"
    },
    "Tx Lane Health": {
        "check": "Validate transceiver transmission metrics (DOM) against manufacturer specs.",
        "symptom": "Tx Bias/Power out of spec (High/Low warnings).",
        "recommendation": "Replace aging optics with high Tx Bias (>90mA) or low Tx Power (<-4dBm).",
        "category": "Physical",
        "severity": "Warning"
    },
    "Transceiver Temperature": {
        "check": "Monitor optical module temperature to prevent thermal runaway.",
        "symptom": "Temperature exceeding high threshold (>65°C warning, >75°C critical).",
        "recommendation": "Increase fan speeds, check for airflow obstructions (MPO bundles), and replace overheating modules.",
        "category": "Physical",
        "severity": "Warning"
    },
    "APC/UPC Cable Type": {
        "check": "Infer APC vs UPC connector mismatches using RX power on 400G optics.",
        "symptom": "Low RX power with normal TX power on 400G links.",
        "recommendation": "Verify APC patch cords, clean connectors, and reseat optics; replace UPC on APC-required links.",
        "category": "Physical",
        "severity": "Warning"
    },
    "Missing Cables": {
        "check": "Verify actual operational link count matches expected topology logic.",
        "symptom": "Actual module count < Expected (e.g. 7/8 spine uplinks).",
        "recommendation": "Physically install missing cables, check for disconnected MPOs, and verify transceiver presence.",
        "category": "Connectivity",
        "severity": "Critical"
    },
    "Cable Swap": {
        "check": "Validate physical wiring matches the specific topology reference design.",
        "symptom": "Incorrect wiring detected (e.g. Leaf connected to wrong Spine port).",
        "recommendation": "Trace and re-cable according to the 'Topological Cable Swaps' table.",
        "category": "Connectivity",
        "severity": "Critical"
    },
    "LLDP Mismatch": {
        "check": "Verify Logical Link Discovery Protocol neighbors match expected topology.",
        "symptom": "LLDP Neighbor identity or port mismatch.",
        "recommendation": "Trace cable paths and verify that the correct ports are connected to the correct devices.",
        "category": "Connectivity",
        "severity": "Critical"
    },
    "MTU Mismatch": {
        "check": "Consistency check for Maximum Transmission Unit across all links.",
        "symptom": "MTU size variance across link ends (e.g. 1500 vs 9216).",
        "recommendation": "Standardize MTU to 9216 (Jumbo Frames) on all Host NICs, Bonds, and Switch ports.",
        "category": "Config",
        "severity": "Critical"
    },
    "Topology Architecture": {
        "check": "Validate fabric architecture compliance (Spine counts, Leaf ratios).",
        "symptom": "Topology architecture violation (e.g. Wrong spine count for Rail-Optimized design).",
        "recommendation": "Review fabric design and ensure all leaf-spine uplinks are populated and online.",
        "category": "Topology",
        "severity": "Critical"
    },
    "Topology Consistency": {
        "check": "Graph-based topology rule validation for rail and leaf consistency.",
        "symptom": "Topology graph rule violations (e.g. Leaf-to-Leaf links, Disconnected components).",
        "recommendation": "Correct the physical topology: remove rogue links and connect missing paths.",
        "category": "Topology",
        "severity": "Warning"
    },
    "Rail Balance": {
        "check": "Verify even distribution of hosts across available rails.",
        "symptom": "Uneven host distribution (e.g. 10 hosts on Leaf1, 6 on Leaf2).",
        "recommendation": "Re-balance hosts (physically move cables) to ensure symmetric bandwidth and failover capacity.",
        "category": "Topology",
        "severity": "Warning"
    },
    "ECMP Path Asymmetry": {
        "check": "Validate routing path symmetry to prevent hash polarization.",
        "symptom": "Unequal number of paths to spines from leaf switches (e.g. 4 vs 6).",
        "recommendation": "Restore missing links or fix BGP sessions to ensure 8-way (or design-spec) ECMP symmetry.",
        "category": "Routing",
        "severity": "Warning"
    },
    "Buffer Exhaustion": {
        "check": "Monitor hardware buffer usage and tail drops during load.",
        "symptom": "Queue drops or high shared buffer utilization (>90%).",
        "recommendation": "Tune Alpha settings (e.g. alpha=5), enable PFC watchdog, and investigate microburst sources.",
        "category": "System",
        "severity": "Critical"
    },
    "PFC Storm Analysis": {
        "check": "Detect Priority Flow Control storms that can halt fabric traffic.",
        "symptom": "PFC pause frames exceeding safety thresholds (>1000/5min).",
        "recommendation": "Isolate the stormy NIC/Port, enable PFC Watchdog, and check for loops.",
        "category": "Performance",
        "severity": "Critical"
    },
    "Host Redundancy": {
        "check": "Verify host uplink redundancy (LACP Bonding).",
        "symptom": "Host has fewer than 2 active uplinks or Bond not in 802.3ad mode.",
        "recommendation": "Restore redundant links and check LACP configuration on Switch and Host.",
        "category": "System",
        "severity": "Critical"
    },
    "MAC Flapping": {
        "check": "Validate L2 forwarding stability and LACP bond health.",
        "symptom": "MAC address moving rapidly between ports.",
        "recommendation": "Check LACP bond configuration/health, clean optics on flapping members, and look for loops.",
        "category": "Security",
        "severity": "Critical"
    },
    "IP Configuration": {
        "check": "Validate IP addressing plan and subnet alignment.",
        "symptom": "Duplicate IPs, Invalid BDF, or subnet mismatches.",
        "recommendation": "Correct Netplan/Interface configurations to match the IP schema (Rack-based subnets).",
        "category": "System",
        "severity": "Critical"
    },
    "Node Identity": {
        "check": "Validate host identity (BDF/MAC/IP alignment and RDMA driver binding).",
        "symptom": "Driver bound to vfio-pci, MAC mismatch, or inventory IP mismatch.",
        "recommendation": "Rebind RDMA NICs to mlx5_core, validate MAC inventory, and correct management IPs.",
        "category": "System",
        "severity": "Critical"
    },
    "Historical Integrity": {
        "check": "Detect host hardware identity drift against a baseline snapshot.",
        "symptom": "Unexpected MAC/BDF changes or new hosts not present in baseline.",
        "recommendation": "Validate planned maintenance, reimage if unintended, and update baseline after remediation.",
        "category": "System",
        "severity": "Warning"
    },
    "Leaf-Host IP Pattern": {
        "check": "Verify rack/subnet alignment for logical consistency.",
        "symptom": "Host IP does not match the expected Leaf subnet (e.g. Rack 5 host in Rack 3 subnet).",
        "recommendation": "Re-IP the host to match its rack or move it to the correct rack/leaf pair.",
        "category": "System",
        "severity": "Warning"
    },
    "BGP Sessions": {
        "check": "Verify BGP session state across all fabric links.",
        "symptom": "BGP sessions in Idle/Active state (not Established).",
        "recommendation": "Check L3 connectivity (Layout/IPs), BGP ASNs, and neighbor configurations.",
        "category": "Routing",
        "severity": "Critical"
    },
    "Oversubscription": {
         "check": "Verify bandwidth subscription ratios meet design specs.",
         "symptom": "Oversubscription ratio higher than designed (e.g. >1:1).",
         "recommendation": "Add spine links, bring up down links, or reduce host density per leaf.",
         "category": "Capacity",
         "severity": "Warning"
    },
    "PFC Deadlock Risk": {
         "check": "Analyze risk of Congestion Spreading and Deadlock via PFC stats.",
         "symptom": "High PFC traffic detected without watchdog protection.",
         "recommendation": "Enable PFC Watchdog on all lossless ports and tune congestion control (DCQCN).",
         "category": "Capacity",
         "severity": "Critical"
    },
    "QoS Consistency": {
         "check": "Verify consistent Quality of Service profiles (Trust DSCP/CoS).",
         "symptom": "Mismatched QoS settings across fabric nodes.",
         "recommendation": "Align all nodes to the standard QoS profile (e.g. Trust DSCP) via Ansible.",
         "category": "Config",
         "severity": "Warning"
    },
    "DCQCN Config": {
         "check": "Verify Data Center Quantized Congestion Notification settings.",
         "symptom": "Inconsistent DCQCN parameters (Alpha, Beta, RP, NP).",
         "recommendation": "Standardize DCQCN/ECN settings on all HCAs (e.g. RP=50us, NP=5us).",
         "category": "Config",
         "severity": "Warning"
    },
    "PFC Config": {
         "check": "Verify Priority Flow Control configuration compliance.",
         "symptom": "PFC disabled or misconfigured on lossless priorities (3,4).",
         "recommendation": "Enable PFC on priorities 3 and 4 (or as per design) on all ports.",
         "category": "Config",
         "severity": "Critical"
    },
    "Cross-Layer PFC": {
         "check": "Verify Host-Switch PFC negotiation alignment (DCBX).",
         "symptom": "Switch and Host PFC settings do not match.",
         "recommendation": "Ensure both ends of the link have matching PFC configurations and DCBX is enabled.",
         "category": "Config",
         "severity": "Critical"
    },
    "Congestion Signals": {
         "check": "Monitor ECN marking and congestion signatures.",
         "symptom": "Frequent ECN marking (>1%) or CNP packets.",
         "recommendation": "Investigate sources of congestion (Elephant flows) and tune traffic distribution or ECMP.",
         "category": "Performance",
         "severity": "Warning"
    }
}

def render_check_header(title, status_icon, status_text):
    meta = CHECK_METADATA.get(title, {})
    check = meta.get("check", "Check description missing.")
    symptom = meta.get("symptom", "No symptom description.")
    rec = meta.get("recommendation", "")

    # Add Anchor-compatible Heading
    out = f"### {title}\n\n"
    out += f"**Check**: {check}\n\n"
    out += f"**Symptom**: {symptom}\n\n"
    out += f"**Status**: {status_icon} - {status_text}\n\n"

    # Show Recommendation if FAIL or WARN
    if "FAIL" in status_icon or "WARN" in status_icon or "❌" in status_icon or "⚠️" in status_icon:
        if rec:
                out += f"**Recommendation**: {rec}\n\n"

    return out


def generate_csv_exports(model, validation, output_dir, host_exceptions=None):
    """Generate comprehensive CSV exports for analysis."""
    summary = model.summary
    if host_exceptions is None:
        host_exceptions = []

    # 1. Devices CSV
    devices_path = os.path.join(output_dir, "exports/devices.csv")
    os.makedirs(os.path.join(output_dir, "exports"), exist_ok=True)

    with open(devices_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Device', 'Role', 'Management_IP', 'Tier'])
        for dev_id, dev in sorted(model.devices.items()):
            writer.writerow([dev_id, dev['role'], dev['mgmt_ip'], dev['role']])

    # 2. Links CSV
    links_path = os.path.join(output_dir, "exports/links.csv")
    with open(links_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Link_ID', 'Source', 'Source_Port', 'Target', 'Target_Port', 'Speed', 'Status', 'State', 'Health', 'Rail', 'Type'])
        for l in model.links:
            # Extract operational status (UP/DOWN)
            status = l.get('status', 'N/A')
            if status and isinstance(status, str):
                status = status.upper()

            # Extract State (Physical RDMA state: POLLING, DISABLED, LINK_UP)
            det = l.get('details', {})
            state = l.get('custom_fields', {}).get('rdma_phys_state')
            if not state:
                state = det.get('Physical State')
            if not state:
                # Fallback to RDMA state if physical state not available
                state = l.get('custom_fields', {}).get('rdma_state')
            if not state:
                state = det.get('RDMA State', 'N/A')

            writer.writerow([
                l['id'], l['source'], l['source_port'], l['target'], l['target_port'],
                l.get('speed', 'N/A'), status, state, l.get('health', 'unknown'),
                l.get('rail', 'N/A'), l.get('type', 'unknown')
            ])

    # 3. Issues CSV - Filter out issues involving host_exceptions
    issues_path = os.path.join(output_dir, "exports/issues.csv")
    with open(issues_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Issue_Type', 'Description', 'Severity'])
        for issue in summary['issues']:
            # Skip issues that mention any of the excepted hosts
            skip_issue = False
            for host in host_exceptions:
                if host in issue:
                    skip_issue = True
                    break

            if skip_issue:
                continue

            severity = "Critical" if "❌" in issue else "Warning"
            issue_type = "Link Down" if "Link Down" in issue else "Speed Mismatch" if "Speed" in issue else "Temperature Violation" if "Temperature" in issue else "Host Exception" if "ignored" in issue else "Rail Balance"
            writer.writerow([issue_type, issue, severity])

    # 4. Port Errors CSV
    errors_path = os.path.join(output_dir, "exports/port_errors.csv")
    with open(errors_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Device', 'Port', 'RX_ERR', 'TX_ERR', 'RX_DRP', 'TX_DRP', 'FEC_Uncorr', 'TxBad', 'RxBad', 'Total_Errors'])
        for err in sorted(model.port_errors, key=lambda x: x['total'], reverse=True):
            writer.writerow([err.get('device', ''), err.get('port', ''),
                           err.get('rx_err', 0), err.get('tx_err', 0),
                           err.get('rx_drp', 0), err.get('tx_drp', 0),
                           err.get('fec_uncorr', 0), err.get('tx_bad', 0),
                           err.get('rx_bad', 0),
                           err.get('total', 0)])

def generate_health_score_csv(model, validation, output_dir, host_exceptions=None):
    """Generate detailed health score breakdown CSV"""
    import csv
    summary = model.summary

    # Load rules for speed/thresholds
    rules_path = os.path.join(output_dir, "fabric_rules.yaml")
    rules = {}
    if os.path.exists(rules_path):
        try:
            import yaml
            with open(rules_path, 'r') as f:
                rules = yaml.safe_load(f) or {}
        except Exception:
            rules = {}
    global_rules = rules.get('validation_rules', {}).get('global', {})
    speed_rules = {
        'default': str(global_rules.get('speed', 'Unknown')),
        'nic': str(global_rules.get('nic_speed', global_rules.get('speed', 'Unknown'))),
        'switch': str(global_rules.get('switch_speed', global_rules.get('speed', 'Unknown')))
    }
    temp_threshold = rules.get('validation_rules', {}).get('error_thresholds', {}).get('temperature', 65)

    # --------------------------------------------------------------------------
    # Strict Health Score Calculation
    # --------------------------------------------------------------------------

    # --------------------------------------------------------------------------
    # Strict Health Score Calculation
    # --------------------------------------------------------------------------

    # Helper: strict link assessment matching Dashboard logic
    def assess_link_health(link):
        """Return 'critical', 'warning', or 'healthy' based on deep stats."""
        # 1. Critical: Status Down
        status = str(link.get('status', 'Unknown')).lower()
        if status not in ['up', 'active', 'connected', 'good']:
            return 'critical'

        # 2. Critical: Port Errors (RX/TX Err, Drops)
        # Check explicit port_errors list matching this link?
        # Or check link details if available.
        # For report generator, we often rely on pre-processed 'health' or 'port_errors'
        # BUT 'link.health' might be stale.
        # Let's check 'details' if present (from topology json)
        details = link.get('details', {})
        if details:
            for side in ['Host Statistics', 'Switch Statistics', 'Switch Port']:
                stats = details.get(side, {})
                # Errors
                if int(float(stats.get('RX_ERR', 0))) > 0: return 'critical'
                if int(float(stats.get('TX_ERR', 0))) > 0: return 'critical'
                if int(float(stats.get('RX_DRP', 0))) > 0: return 'critical'
                if int(float(stats.get('TX_DRP', 0))) > 0: return 'critical'
                if int(float(stats.get('FEC Uncorr', 0))) > 0: return 'critical'
                if int(float(stats.get('TxBad', 0))) > 0: return 'critical'
                if int(float(stats.get('RxBad', 0))) > 0: return 'critical'

        # 3. Critical: Speed Checks (if possible)
        speed = str(link.get('speed', 'Unknown'))
        expected_speed = speed_rules['default']
        if link.get('type') == 'host-link':
            expected_speed = speed_rules['nic']
        elif link.get('type') == 'switch-link':
            expected_speed = speed_rules['switch']
        if expected_speed not in ['Unknown', '']:
            if expected_speed.replace('G', '') not in speed and 'Unknown' not in speed and 'Active' not in speed:
                return 'critical'

        # 4. Warning: Temperature
        # We can scan issues for temp, or check details
        if details:
            # Check temp
            def is_hot(d):
                t = d.get('Temperature', 'N/A')
                if t == 'N/A': return False
                try:
                    val = float(re.sub(r'[^\d\.]', '', str(t)))
                    return val > temp_threshold
                except: return False

            if is_hot(details.get('Host Interface', {})) or is_hot(details.get('Switch Port', {})):
                return 'warning'

        # 5. Warning via Summary Issues
        # If link ID is involved in a warning issue
        link_id = link.get('id', '')
        for issue in summary.get('issues', []):
            if link_id in str(issue) and '⚠️' in str(issue):
                return 'warning'

        return 'healthy'

    # Recalculate Counters
    ignored_links_count = 0
    ignored_link_ids = set()

    total_links = len(model.links)

    # Track which links we've accounted for
    critical_count = 0
    warning_links_count = 0
    healthy_count = 0

    for l in model.links:
        # Check Exclusion
        src = l.get('source', '')
        tgt = l.get('target', '')
        if host_exceptions and any(ex in src or ex in tgt for ex in host_exceptions):
            ignored_links_count += 1
            ignored_link_ids.add(l.get('id'))
            continue

        # Assess Health
        health = assess_link_health(l)

        if health == 'critical':
            critical_count += 1
        elif health == 'warning':
            warning_links_count += 1
        else:
            healthy_count += 1

    effective_total = total_links - ignored_links_count

    # Sanity check totals
    # healthy + warning + critical should == effective_total

    unknown_count = 0 # Deprecated concept in strict mode, mapped to critical or healthy

    # Calculate Percentages
    if effective_total > 0:
        health_score = (healthy_count / effective_total) * 100
        warn_pct = (warning_links_count / effective_total) * 100
        crit_pct = (critical_count / effective_total) * 100
    else:
        health_score = 0.0
        warn_pct = 0.0
        crit_pct = 0.0

    path = os.path.join(output_dir, "exports/health_score.csv")

    with open(path, 'w', newline='') as f:
        writer = csv.writer(f)

        # Unified Header
        writer.writerow(['Category', 'Metric', 'Value', 'Status', 'Description'])

        # Overall Health
        writer.writerow(['Overall Health', 'Total Links', total_links, '100%', 'Total discovered links in fabric'])

        writer.writerow(['Overall Health', 'Healthy Links', healthy_count,
                        f"{health_score:.1f}%",
                        'Links with UP status and no errors'])

        writer.writerow(['Overall Health', 'Warning Links', warning_links_count,
                        f"{warn_pct:.1f}%",
                        'Links with non-critical issues'])

        writer.writerow(['Overall Health', 'Critical Links', critical_count,
                        f"{crit_pct:.1f}%",
                        'Links down or with critical errors'])

        writer.writerow(['Overall Health', 'Ignored Links', ignored_links_count,
                        'Excluded', 'Links excluded due to host exceptions'])

        writer.writerow(['Overall Health', 'Unknown Links', unknown_count,
                        'Unknown', 'Links with indeterminate status'])

        # Issue Breakdown
        issue_critical = sum(1 for issue in summary.get('issues', []) if '❌' in str(issue))
        issue_warning = sum(1 for issue in summary.get('issues', []) if '⚠️' in str(issue) and '❌' not in str(issue))
        writer.writerow(['Issues', 'Critical Issues', issue_critical,
                        'Count', 'Issues marked as critical'])
        writer.writerow(['Issues', 'Warnings', issue_warning,
                        'Count', 'Issues marked as warnings'])
        writer.writerow(['Issues', 'Speed Mismatches', len(summary.get('speed_mismatches', [])),
                        'Check Details', 'Links with asymmetric or unexpected speeds'])
        writer.writerow(['Issues', 'Duplicate Rail Landings', len(summary.get('duplicate_rail_landings', [])),
                        'Check Details', 'Hosts with improper rail distribution'])
        writer.writerow(['Issues', 'IP Mismatches', len(summary.get('ip_mismatches', [])),
                        'Check Details', 'RDMA/IP subnet mapping inconsistencies'])
        cable_swaps = len(validation.swap_issues) if validation.swap_issues else summary.get('cable_swaps', 0)
        writer.writerow(['Issues', 'Cable Swaps', cable_swaps,
                        'Check Details', 'Detected incorrect cable connections'])
        writer.writerow(['Issues', 'BDF Mismatches', len(summary.get('bdf_mismatches', [])),
                        'Check Details', 'Interfaces with inconsistent BDF addresses across hosts'])

        # Count temperature violations from issues list
        temp_violations_count = sum(1 for issue in summary.get('issues', []) if 'Temperature Violation' in str(issue))
        writer.writerow(['Issues', 'Temperature Violations', temp_violations_count,
                        'Check Details', 'Links exceeding temperature threshold'])

        # Port Errors
        total_port_errors = sum(err['total'] for err in model.port_errors)
        writer.writerow(['Port Health', 'Total Port Errors', total_port_errors,
                        'Check Logs', 'Sum of all port-level errors across fabric'])
        writer.writerow(['Port Health', 'Devices with Errors', len(model.port_errors),
                        'Check Logs', 'Number of devices reporting port errors'])

        # Device Health
        device_roles = Counter([d['role'] for d in model.devices.values()])
        for role, count in sorted(device_roles.items()):
            writer.writerow(['Device Inventory', f'{role.title()} Devices', count,
                            'Active', f'Total {role} devices discovered'])

        # Topology
        writer.writerow(['Topology', 'Topology Type', summary.get('topology_type', 'Unknown'),
                        'Info', 'Detected network topology'])

    print(f"✅ Generated health score CSV: {path}")
    return path

def generate_connections_csv(model, output_dir):
    """Generate Point-to-Point connections CSV (connections.csv)."""
    path = os.path.join(output_dir, "exports/connections.csv")

    with open(path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['a_node', 'a_port', 'a_portname', 'a_type', 'z_node', 'z_port', 'z_portname', 'z_type'])

        # Deduplication and sorting logic
        links = sorted(model.links, key=lambda l: (l['source'], l['source_port']))
        written = set()

        for l in links:
            n1, p1 = l['source'], l['source_port']
            n2, p2 = l['target'], l['target_port']

            # Canonical ordering
            if n1 < n2:
                a_node, a_port_raw, z_node, z_port_raw = n1, p1, n2, p2
            else:
                a_node, a_port_raw, z_node, z_port_raw = n2, p2, n1, p1

            link_key = tuple(sorted([(a_node, a_port_raw), (z_node, z_port_raw)]))
            if link_key in written: continue
            written.add(link_key)

            a_role = model.devices.get(a_node, {}).get('role', 'Unknown').capitalize()
            z_role = model.devices.get(z_node, {}).get('role', 'Unknown').capitalize()

            a_pid, a_pname = format_port_for_csv(a_node, a_port_raw, a_role)
            z_pid, z_pname = format_port_for_csv(z_node, z_port_raw, z_role)

            writer.writerow([a_node, a_pid, a_pname, a_role, z_node, z_pid, z_pname, z_role])

    print(f"Generated connections CSV: {path}")

def generate_fabric_topology_report(model, output_dir, rules_path=None, rules=None):
    """Generate the comprehensive fabric_topology.md report."""
    path = os.path.join(output_dir, "fabric_topology.md")

    tiers = model.tiers
    if not rules:
        if not rules_path:
            rules_path = os.path.join(output_dir, "fabric_rules.yaml")
        rules = {}
        if not os.path.exists(rules_path):
            alt_rules_path = os.path.join(output_dir, "fabric_rules.yaml")
            if alt_rules_path != rules_path and os.path.exists(alt_rules_path):
                rules_path = alt_rules_path

        if os.path.exists(rules_path):
            try:
                with open(rules_path, 'r') as f:
                    rules = yaml.safe_load(f) or {}
            except Exception:
                rules = {}
    val_rules = rules.get('validation_rules', {})
    topo_rules = val_rules.get('topology', {})
    link_rules = val_rules.get('links', {})

    # Identify Rails
    rails = set()
    for d in model.devices:
        match = re.search(r'(Rail\d+)', d)
        if match: rails.add(match.group(1))
    rails_sorted = sorted(list(rails))

    active_devices = get_active_devices_from_links(model)

    content = "# Fabric Topology Details\n\n"
    content += "**Generated**: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "\n\n"
    content += "This report summarizes the discovered topology and explains how those findings are reflected in `fabric_rules.yaml`.\n\n"

    # --- 0. Topology Overview (Derived) ---
    content += "## Topology Overview\n\n"
    global_rules = val_rules.get('global', {})
    rail_rules = val_rules.get('rails', {})
    topology_type = rail_rules.get('type') or global_rules.get('topology_type')
    rail_groups = rail_rules.get('groups')
    alignment = rail_rules.get('alignment', {}) or {}

    host_leafs = set()
    spine_leafs = set()
    for leaf, _, _, _ in iter_role_links(model, 'leaf', 'host'):
        host_leafs.add(leaf)
    for leaf, spine, _, _ in iter_role_links(model, 'leaf', 'spine'):
        spine_leafs.add(spine)

    active_leafs = len(host_leafs) if host_leafs else len(active_devices.get('leaf', []))
    active_spines = len(spine_leafs) if spine_leafs else len(active_devices.get('spine', []))
    active_switches = active_leafs + active_spines

    def pluralize(count, singular, plural=None):
        if count == 1:
            return singular
        return plural or f"{singular}s"

    overview_lines = []
    if topology_type and rail_groups:
        overview_lines.append(f"Topology type: {topology_type} with {rail_groups} rail groups.")
    elif topology_type:
        overview_lines.append(f"Topology type: {topology_type}.")

    hosts_per_leaf = link_rules.get('hosts_per_leaf')
    if topology_type == 'fat-tree' and rail_groups and hosts_per_leaf:
        overview_lines.append(
            f"- {rail_groups} groups of {hosts_per_leaf} hosts each; each group connects to a different leaf switch."
        )
        overview_lines.append(
            f"- The {active_leafs} {pluralize(active_leafs, 'leaf switch', 'leaf switches')} "
            f"connect upstream to {active_spines} {pluralize(active_spines, 'spine switch', 'spine switches')} "
            f"({active_switches} active switches total: {active_leafs} leaf, {active_spines} spine)."
        )
    elif active_switches:
        overview_lines.append(
            f"- Active switches: {active_switches} total ({active_leafs} leaf, {active_spines} spine)."
        )

    if alignment:
        alignment_items = {rail: alignment[rail] for rail in sorted(alignment.keys())}
        alignment_sets = {tuple(items) for items in alignment_items.values()}
        if len(alignment_sets) == 1 and len(alignment_items) > 1:
            dev_list = ", ".join(next(iter(alignment_sets)))
            overview_lines.append("- Rail alignment uses the same RDMA devices for each rail:")
            for rail in alignment_items.keys():
                overview_lines.append(f"  - {rail}: {dev_list}")
        else:
            overview_lines.append("- Rail alignment uses the following RDMA devices:")
            for rail, devs in alignment_items.items():
                dev_list = ", ".join(devs)
                overview_lines.append(f"  - {rail}: {dev_list}")

    if overview_lines:
        content += "\n".join(overview_lines) + "\n\n"
    else:
        content += "- No rail naming detected; topology treated as flat.\n\n"

    # --- 0.5 Topology & Rail Insights ---
    content += "## Topology & Rail Insights\n\n"
    insights = []

    # Expected vs discovered device counts
    expected_nodes = val_rules.get('nodes', {})
    discovered_counts = defaultdict(int)
    for dev in model.devices.values():
        role = dev.get('role')
        if role:
            discovered_counts[role] += 1
    if expected_nodes:
        exp_hosts = expected_nodes.get('hosts')
        exp_leafs = expected_nodes.get('leaves')
        exp_spines = expected_nodes.get('spines')
        exp_ssp = expected_nodes.get('superspines')
        insights.append(
            "- Discovered nodes vs rules: "
            f"hosts {discovered_counts.get('host', 0)}/{exp_hosts}, "
            f"leafs {discovered_counts.get('leaf', 0)}/{exp_leafs}, "
            f"spines {discovered_counts.get('spine', 0)}/{exp_spines}, "
            f"superspines {discovered_counts.get('superspine', 0)}/{exp_ssp}."
        )

    # Hosts per leaf (actual)
    leaf_hosts = defaultdict(set)
    for leaf, host, _, _ in iter_role_links(model, 'leaf', 'host'):
        leaf_hosts[leaf].add(host)
    if leaf_hosts:
        counts = [len(h) for h in leaf_hosts.values()]
        exp_hosts_per_leaf = link_rules.get('hosts_per_leaf')
        insights.append(
            "- Hosts per leaf (discovered): "
            f"min {min(counts)}, max {max(counts)}, avg {sum(counts)/len(counts):.1f}"
            + (f" (expected {exp_hosts_per_leaf})." if exp_hosts_per_leaf else ".")
        )

    # Leaf-spine port usage vs expected ranges
    leaf_ports = []
    spine_ports = []
    for _, _, link, leaf_is_source in iter_role_links(model, 'leaf', 'spine'):
        leaf_port = link.get('source_port') if leaf_is_source else link.get('target_port')
        spine_port = link.get('target_port') if leaf_is_source else link.get('source_port')
        leaf_ports.append(extract_port_num(leaf_port))
        spine_ports.append(extract_port_num(spine_port))

    def format_range_list(nums):
        nums = sorted([n for n in nums if n])
        return condense_ranges(nums) if nums else "N/A"

    expected_ranges = []
    lsp = topo_rules.get('leaf_spine_ports', {})
    for key in ('l1_s1', 'l1_s2', 'l2_s1', 'l2_s2'):
        item = lsp.get(key, {})
        if item:
            expected_ranges.append(f"{item.get('start')}-{item.get('end')} (step {item.get('step')})")
    if leaf_ports or spine_ports or expected_ranges:
        insights.append(
            "- Leaf-spine port usage: "
            f"leaf ports {format_range_list(leaf_ports)}, spine ports {format_range_list(spine_ports)}"
            + (f" (expected ranges: {', '.join(expected_ranges)})." if expected_ranges else ".")
        )

    if alignment:
        rail_list = ", ".join(sorted(alignment.keys()))
        insights.append(f"- Rail alignment defined for: {rail_list}.")

    # Oversubscription computed from links (leaf tier)
    def parse_speed_gbps(raw):
        if raw is None:
            return 0
        s = str(raw).strip().upper()
        if not s:
            return 0
        s = s.replace("GBPS", "G").replace("GB", "G").replace("GIG", "G").replace("G", "")
        try:
            return int(float(s))
        except ValueError:
            return 0

    target_ratio = global_rules.get('target_oversubscription')
    default_nic_speed = parse_speed_gbps(global_rules.get('nic_speed', 0) or global_rules.get('speed', 0))
    default_switch_speed = parse_speed_gbps(global_rules.get('switch_speed', 0) or global_rules.get('speed', 0))
    leaf_ratios = []
    leaf_details = []
    for leaf in [d for d, v in model.devices.items() if v.get('role') == 'leaf']:
        uplink_bw = 0
        downlink_bw = 0
        uplink_links = 0
        downlink_links = 0
        uplink_speeds = []
        downlink_speeds = []
        for l in model.links:
            if leaf not in (l.get('source'), l.get('target')):
                continue
            peer = l.get('target') if l.get('source') == leaf else l.get('source')
            if peer in val_rules.get('host_exceptions', []):
                continue
            peer_role = model.devices.get(peer, {}).get('role', 'unknown')
            speed = parse_speed_gbps(l.get('speed', '0'))
            if peer_role == 'spine':
                uplink_bw += speed if speed else default_switch_speed
                uplink_links += 1
                uplink_speeds.append(speed if speed else default_switch_speed)
            elif peer_role == 'host':
                downlink_bw += speed if speed else default_nic_speed
                downlink_links += 1
                downlink_speeds.append(speed if speed else default_nic_speed)
        ratio = (downlink_bw / uplink_bw) if uplink_bw > 0 else 0.0
        leaf_ratios.append(ratio)
        leaf_details.append((leaf, ratio, downlink_bw, uplink_bw, downlink_links, uplink_links, downlink_speeds, uplink_speeds))

    if leaf_ratios:
        avg_ratio = sum(leaf_ratios) / len(leaf_ratios)
        worst_leaf = max(leaf_details, key=lambda x: x[1])
        ratio_line = f"- Oversubscription (leaf tier): avg {avg_ratio:.2f}:1, max {worst_leaf[1]:.2f}:1"
        if target_ratio is not None:
            ratio_line += f", target {target_ratio}:1"
        ratio_line += f" (worst leaf {worst_leaf[0]}: downlink {worst_leaf[2]}G / uplink {worst_leaf[3]}G)."
        insights.append(ratio_line)

        # Detailed per-leaf breakdown table
        insights.append("")
        insights.append("| Leaf | Up Links | Up Speed (G) | Uplink (G) | Down Links | Down Speed (G) | Downlink (G) | Ratio |")
        insights.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for leaf, ratio, down_g, up_g, down_l, up_l, down_speeds, up_speeds in sorted(leaf_details, key=lambda x: x[0]):
            ratio_str = f"{ratio:.2f}:1" if up_g > 0 else "N/A"
            down_speed = f"{int(sum(down_speeds)/len(down_speeds))}" if down_speeds else "N/A"
            up_speed = f"{int(sum(up_speeds)/len(up_speeds))}" if up_speeds else "N/A"
            insights.append(f"| {leaf} | {up_l} | {up_speed} | {up_g} | {down_l} | {down_speed} | {down_g} | {ratio_str} |")

    if insights:
        content += "\n".join(insights) + "\n\n"
    else:
        content += "_No additional topology insights available._\n\n"

    rail_map = defaultdict(lambda: {'leaf': set(), 'spine': set(), 'superspine': set()})
    for dev_name, dev in model.devices.items():
        role = dev.get('role')
        m = re.search(r'(Rail\d+)', dev_name)
        if not m:
            continue
        rail = m.group(1)
        if role in rail_map[rail]:
            rail_map[rail][role].add(dev_name)

    if rails_sorted:
        leaf_counts = [len(rail_map[r]['leaf']) for r in rails_sorted]
        spine_counts = [len(rail_map[r]['spine']) for r in rails_sorted]
        ssp_counts = [len(rail_map[r]['superspine']) for r in rails_sorted]

        # Precompute SSP allocation ranges by rail (from actual links)
        ssp_alloc = defaultdict(lambda: defaultdict(list))
        for l in model.links:
            s_role = model.devices.get(l['source'], {}).get('role')
            t_role = model.devices.get(l['target'], {}).get('role')
            if not ((s_role == 'spine' and t_role == 'superspine') or (s_role == 'superspine' and t_role == 'spine')):
                continue
            spine = l['source'] if s_role == 'spine' else l['target']
            ssp = l['target'] if s_role == 'spine' else l['source']
            m = re.search(r'(Rail\d+)', spine)
            rail = m.group(1) if m else "Other"
            ssp_alloc[ssp][rail].append(extract_port_num(l['target_port'] if s_role == 'spine' else l['source_port']))

        def format_range(vals):
            vals = [v for v in vals if v]
            if not vals:
                return "N/A"
            return condense_ranges(vals)

        content += "**Rail**\n"
        content += f"- {len(rails_sorted)} rails; each rail has {min(leaf_counts)}-{max(leaf_counts)} leafs and {min(spine_counts)}-{max(spine_counts)} spines.\n"

        content += "\n**Leaf**\n"
        content += "- Each leaf connects to both spines in its rail.\n"
        lsp = topo_rules.get('leaf_spine_ports', {})
        if lsp:
            l1_s1 = lsp.get('l1_s1', {})
            l1_s2 = lsp.get('l1_s2', {})
            l2_s1 = lsp.get('l2_s1', {})
            l2_s2 = lsp.get('l2_s2', {})
            if l1_s1 and l1_s2:
                content += f"- Leaf L1 uses spine ports {l1_s1.get('start')}-{l1_s1.get('end')} and {l1_s2.get('start')}-{l1_s2.get('end')} (step {l1_s1.get('step')}).\n"
            if l2_s1 and l2_s2:
                content += f"- Leaf L2 uses spine ports {l2_s1.get('start')}-{l2_s1.get('end')} and {l2_s2.get('start')}-{l2_s2.get('end')} (step {l2_s1.get('step')}).\n"

        content += "\n**Spine**\n"
        ssp = topo_rules.get('spine_superspine_ports', {})
        if ssp:
            content += f"- Each spine connects to its superspine using ports {ssp.get('start')}-{ssp.get('end')} (step {ssp.get('step')}).\n"

        content += "\n**SuperSpine**\n"
        if ssp_alloc:
            for ssp_name in sorted(ssp_alloc.keys()):
                rails = []
                for rail in sorted(ssp_alloc[ssp_name].keys()):
                    rails.append(f"{rail} on ports {format_range(ssp_alloc[ssp_name][rail])}")
                content += f"- {ssp_name} carries " + " and ".join(rails) + ".\n"

        content += "\n**Host**\n"
        hosts_per_leaf = link_rules.get('hosts_per_leaf', 'N/A')
        content += f"- Expected hosts per leaf: {hosts_per_leaf}.\n"
        # Derive links per rail per host from actual links
        host_rail_counts = []
        for host, leaf, _, _ in iter_role_links(model, 'host', 'leaf'):
            m = re.search(r'(Rail\d+)', leaf)
            rail = m.group(1) if m else None
            if rail:
                host_rail_counts.append((host, rail))
        if host_rail_counts:
            per_host = defaultdict(lambda: defaultdict(int))
            for host, rail in host_rail_counts:
                per_host[host][rail] += 1
            # Use the most common links per rail
            rail_link_counts = defaultdict(list)
            for host, rails in per_host.items():
                for rail, cnt in rails.items():
                    rail_link_counts[rail].append(cnt)
            for rail in sorted(rail_link_counts.keys()):
                common = Counter(rail_link_counts[rail]).most_common(1)[0][0]
                content += f"- Each host has {common} links on {rail}.\n"
    content += "\n"

    # --- 1. Devices and roles ---
    content += "## Devices and Roles\n\n"
    content += "| Type | Count | Name |\n"
    content += "| --- | --- | --- |\n"

    rail_count = rail_groups if rail_groups else len(rails_sorted)
    if not rails_sorted and rail_groups:
        rails_sorted = [f"Rail{i}" for i in range(rail_groups)]

    leaf_names = condense_hostnames(sorted(active_devices.get('leaf', [])) or tiers['leaf'])
    spine_names = condense_hostnames(sorted(active_devices.get('spine', [])) or tiers['spine'])
    ssp_names = condense_hostnames(sorted(active_devices.get('superspine', [])) or tiers['superspine'])
    host_names = condense_hostnames(sorted(active_devices.get('host', [])) or tiers['host'])

    host_nics = set()
    for host, _, link, host_is_source in iter_role_links(model, 'host', 'leaf'):
        host_port = link.get('source_port') if host_is_source else link.get('target_port')
        host_nics.add((host, host_port))

    content += f"| Rail | {rail_count} | {', '.join(rails_sorted)} |\n"
    content += f"| Leaf | {len(active_devices.get('leaf', [])) or len(tiers['leaf'])} | {leaf_names} |\n"
    content += f"| Spine | {len(active_devices.get('spine', [])) or len(tiers['spine'])} | {spine_names} |\n"
    content += f"| SuperSpine | {len(active_devices.get('superspine', [])) or len(tiers['superspine'])} | {ssp_names} |\n"
    content += f"| Host | {len(active_devices.get('host', [])) or len(tiers['host'])} | {host_names} |\n"
    content += f"| NIC | {len(host_nics)} | Host NICs (links) |\n"

    # --- Rules recap ---
    content += "\n## Rules Derived From Discovery\n\n"
    content += "This section summarizes the discovered topology settings as captured in `fabric_rules.yaml`.\n\n"
    content += "| Rule Area | Value |\n"
    content += "| --- | --- |\n"
    content += f"| topology_type | {val_rules.get('global', {}).get('topology_type', 'N/A')} |\n"
    content += f"| target_oversubscription | {val_rules.get('global', {}).get('target_oversubscription', 'N/A')} |\n"
    content += f"| hosts_per_leaf | {link_rules.get('hosts_per_leaf', 'N/A')} |\n"

    # Derive link counts from discovered links
    ls_pair_counts = defaultdict(int)
    ss_pair_counts = defaultdict(int)
    for leaf, spine, _, _ in iter_role_links(model, 'leaf', 'spine'):
        ls_pair_counts[(leaf, spine)] += 1
    for spine, ssp, _, _ in iter_role_links(model, 'spine', 'superspine'):
        ss_pair_counts[(spine, ssp)] += 1

    leaf_spine_common = Counter(ls_pair_counts.values()).most_common(1)
    spine_superspine_common = Counter(ss_pair_counts.values()).most_common(1)
    leaf_spine_val = leaf_spine_common[0][0] if leaf_spine_common else 'N/A'
    spine_superspine_val = spine_superspine_common[0][0] if spine_superspine_common else 'N/A'

    content += f"| leaf_spine_l1 | {leaf_spine_val} |\n"
    content += f"| leaf_spine_l2 | {leaf_spine_val} |\n"
    content += f"| spine_superspine | {spine_superspine_val} |\n"
    content += f"| rail_groups | {val_rules.get('rails', {}).get('groups', 'N/A')} |\n"

    # --- 2. Leaf-Spine Links ---
    content += "## Leaf-Spine Links Per Rail\n\n"
    content += "### Per-rail Summary\n\n"
    content += "| Rail | Leaf | Spine | Links | Leaf host-ports used | Spine ports used | Pattern description |\n"
    content += "| --- | --- | --- | --- | --- | --- | --- |\n"

    ls_links = defaultdict(lambda: {'count':0, 'l_ports':[], 's_ports':[]})
    for leaf, spine, link, leaf_is_source in iter_role_links(model, 'leaf', 'spine'):
        l_port = link.get('source_port') if leaf_is_source else link.get('target_port')
        s_port = link.get('target_port') if leaf_is_source else link.get('source_port')
        ls_links[(leaf, spine)]['count'] += 1
        ls_links[(leaf, spine)]['l_ports'].append(l_port)
        ls_links[(leaf, spine)]['s_ports'].append(s_port)

    rail_ls_totals = defaultdict(int)

    for (leaf, spine), data in sorted(ls_links.items()):
        rail = "Other"
        m = re.search(r'(Rail\d+)', leaf)
        if m: rail = m.group(1)
        rail_ls_totals[rail] += data['count']

        l_rng = condense_ranges([extract_port_num(p) for p in data['l_ports']])
        s_rng = condense_ranges([extract_port_num(p) for p in data['s_ports']])

        # Pattern heuristic
        unique_sp = len(set(data['s_ports']))
        links_per = data['count'] // unique_sp if unique_sp else 0
        sp_nums = sorted([extract_port_num(p) for p in data['s_ports']])
        mn, mx = (sp_nums[0], sp_nums[-1]) if sp_nums else (0,0)

        pat = f"{links_per} links per spine port {mn}-{mx}"
        content += f"| {rail} | {leaf} | {spine} | {data['count']} | {l_rng} (dup) | {s_rng} (dup) | {pat} |\n"

    content += "\n"
    content += "### Totals\n\n"
    content += "| Rail | Total leaf-spine links |\n"
    content += "| --- | --- |\n"
    gt = 0
    for r, c in sorted(rail_ls_totals.items()):
        content += f"| {r} | {c} |\n"
        gt += c
    content += f"| All | {gt} |\n"

    # --- 3. Spine-SuperSpine Links ---
    content += "## Spine-Superspine Links\n\n"
    content += "### Per-spine Summary\n\n"
    content += "| Spine | SuperSpine | Links | Spine ports used (dup) | SuperSpine ports used (dup) | Rail |\n"
    content += "| --- | --- | --- | --- | --- | --- |\n"

    ss_links = defaultdict(lambda: {'count':0, 's_ports':[], 'ss_ports':[]})
    for spine, ssp, link, spine_is_source in iter_role_links(model, 'spine', 'superspine'):
        s_port = link.get('source_port') if spine_is_source else link.get('target_port')
        ss_port = link.get('target_port') if spine_is_source else link.get('source_port')
        ss_links[(spine, ssp)]['count'] += 1
        ss_links[(spine, ssp)]['s_ports'].append(s_port)
        ss_links[(spine, ssp)]['ss_ports'].append(ss_port)

    rail_ss_totals = defaultdict(int)
    # Map for next table: ssp -> rail -> ports
    ssp_alloc = defaultdict(lambda: defaultdict(list)) # ssp: {rail: [ports]}
    ssp_sources = defaultdict(lambda: defaultdict(list)) # ssp: {rail: [spines]}

    for (spine, ssp), data in sorted(ss_links.items()):
        rail = "Other"
        m = re.search(r'(Rail\d+)', spine)
        if m: rail = m.group(1)
        rail_ss_totals[rail] += data['count']

        s_rng = condense_ranges([extract_port_num(p) for p in data['s_ports']])
        ss_num_list = [extract_port_num(p) for p in data['ss_ports']]
        ss_rng = condense_ranges(ss_num_list)

        ssp_alloc[ssp][rail].extend(ss_num_list)
        ssp_sources[ssp][rail].append(spine)

        content += f"| {spine} | {ssp} | {data['count']} | {s_rng} | {ss_rng} | {rail} |\n"

    # --- 4. Superspine Allocation ---
    content += "### Superspine Port Allocation\n\n"
    content += "| SuperSpine | Rail | Port range used | Source spines |\n"
    content += "| --- | --- | --- | --- |\n"

    for ssp in sorted(ssp_alloc.keys()):
        for rail in sorted(ssp_alloc[ssp].keys()):
            rng = condense_ranges(ssp_alloc[ssp][rail])
            srcs = ", ".join(sorted(ssp_sources[ssp][rail]))
            content += f"| {ssp} | {rail} | {rng} | {srcs} |\n"

    content += "\n"
    content += "### Totals\n\n"
    content += "| Rail | Total spine-superspine links |\n"
    content += "| --- | --- |\n"
    gt_ss = 0
    for r, c in sorted(rail_ss_totals.items()):
        content += f"| {r} | {c} |\n"
        gt_ss += c
    content += f"| All | {gt_ss} |\n"

    # --- 5. Leaf-Host Links ---
    content += "## Leaf-Host Links\n\n"
    content += "### Per-leaf Summary\n\n"
    content += "| Leaf | Hosts covered | Leaf ports used | Links | Rail |\n"
    content += "| --- | --- | --- | --- | --- |\n"

    lh_links = defaultdict(lambda: {'count':0, 'l_ports':[], 'hosts':[]})
    for leaf, host, link, leaf_is_source in iter_role_links(model, 'leaf', 'host'):
        l_port = link.get('source_port') if leaf_is_source else link.get('target_port')
        lh_links[leaf]['count'] += 1
        lh_links[leaf]['l_ports'].append(l_port)
        lh_links[leaf]['hosts'].append(host)

    rail_lh_totals = defaultdict(int)

    # Structure for Per-Host Pattern: Host -> Rail -> {leafs, ports}
    # host_pattern[host][rail] = list of tuples (leaf, port_list)
    host_pattern = defaultdict(lambda: defaultdict(list)) # Host -> Rail -> [(leaf, [ports])]

    for leaf, data in sorted(lh_links.items()):
        rail = "Other"
        m = re.search(r'(Rail\d+)', leaf)
        if m: rail = m.group(1)
        rail_lh_totals[rail] += data['count']

        l_rng = condense_ranges([extract_port_num(p) for p in data['l_ports']])
        hosts_condensed = condense_hostnames(data['hosts'])

        content += f"| {leaf} | {hosts_condensed} | {l_rng} | {data['count']} | {rail} |\n"

        # Build host pattern data
        for i, h in enumerate(data['hosts']):
            # Need strict rail extraction from Leaf name not just link
            # Assumes leaf name has Rail
             host_pattern[h][rail].append( (leaf, data['l_ports'][i]) )

    # --- 6. Per-Host Pattern ---
    content += "### Per-host Pattern (Logical)\n\n"
    content += "| Host | Rail1 leafs/ports | Rail2 leafs/ports | Links per host |\n"
    content += "| --- | --- | --- | --- |\n"

    for host in sorted(host_pattern.keys()):
        # Build Rail1 string
        r1_str = ""
        r2_str = ""
        total_links = 0

        def build_rail_str(r_key):
            entries = host_pattern[host].get(r_key, [])
            if not entries: return "None"
            # group by leaf
            by_leaf = defaultdict(list)
            for (lf, p) in entries:
                by_leaf[lf].append(extract_port_num(p))

            parts = []
            for lf, ports in by_leaf.items():
                parts.append(f"{lf}: {condense_ranges(ports)}")
            return "; ".join(parts)

        r1_str = build_rail_str("Rail1")
        r2_str = build_rail_str("Rail2")

        # count total links for this host
        count = sum(len(v) for v in host_pattern[host].values())

        content += f"| {host} | {r1_str} | {r2_str} | {count} |\n"

    content += "\n"
    content += "### Totals\n\n"
    content += "| Rail | Total leaf-host links |\n"
    content += "| --- | --- |\n"
    gt_lh = 0
    for r, c in sorted(rail_lh_totals.items()):
        content += f"| {r} | {c} |\n"
        gt_lh += c
    content += f"| All | {gt_lh} |\n"

    with open(path, 'w') as f:
        f.write(content)



def _load_validation_rules(output_dir):
    rules_path = os.path.join(output_dir, "fabric_rules.yaml")
    if not os.path.exists(rules_path):
        return {}
    try:
        import yaml
        with open(rules_path, 'r') as f:
            rules = yaml.safe_load(f) or {}
            return rules.get('validation_rules', {})
    except Exception:
        return {}

def _split_port_errors(model):
    switch_errors = []
    host_errors = []
    for err in model.port_errors:
        dev_name = err['device']
        role = model.devices.get(dev_name, {}).get('role', 'unknown')
        if role == 'unknown':
            role = model.devices.get(dev_name.split('.')[0], {}).get('role', 'unknown')
        if role == 'host':
            host_errors.append(err)
        else:
            switch_errors.append(err)
    all_switch_errors = sorted(switch_errors, key=lambda x: x['total'], reverse=True)
    all_host_errors = sorted(host_errors, key=lambda x: x['total'], reverse=True)
    return all_switch_errors, all_host_errors

def _build_adjacency(model):
    adj = defaultdict(lambda: defaultdict(int))
    total_conns = defaultdict(int)
    for l in model.links:
        src, dst = l['source'], l['target']
        adj[src][dst] += 1
        adj[dst][src] += 1
        total_conns[src] += 1
        total_conns[dst] += 1
    return adj, total_conns

def _get_sorted_devices(model, adj):
    role_priority = {'superspine': 0, 'spine': 1, 'leaf': 2, 'host': 3}
    def get_sort_key(dev_name):
        role = model.devices.get(dev_name, {}).get('role', 'unknown')
        if role == 'unknown':
            short = dev_name.split('.')[0]
            role = model.devices.get(short, {}).get('role', 'unknown')
        return (role_priority.get(role, 99), dev_name)
    return sorted(adj.keys(), key=get_sort_key)

def _split_switches_hosts(model, sorted_devices):
    switches = []
    hosts = []
    for d in sorted_devices:
        role = model.devices.get(d, {}).get('role', 'unknown')
        if role == 'unknown':
            short = d.split('.')[0]
            role = model.devices.get(short, {}).get('role', 'unknown')
        if role == 'host':
            hosts.append(d)
        elif role != 'unknown':
            switches.append(d)
    return switches, hosts

def _count_rails(model):
    rail_groups = set()
    for device_name in model.devices.keys():
        if '-' in device_name:
            prefix = device_name.split('-')[0]
            if prefix.startswith('Rail'):
                rail_groups.add(prefix)
    return len(rail_groups) if rail_groups else 0

def _render_summary(timestamp, summary, model, counts, total_rails, validation, val_rules):
    global_rules = val_rules.get('global', {})
    transport_mode = global_rules.get('transport_mode', 'N/A')
    workload = global_rules.get('workload', 'N/A')
    topology_type = global_rules.get('topology_type', summary.get('topology_type', 'Unknown'))
    if transport_mode == 'N/A':
        transport_mode = getattr(getattr(validation, 'spec', None), 'transport_mode', 'N/A')
    if workload == 'N/A':
        workload = getattr(getattr(validation, 'spec', None), 'workload', 'N/A')
    if topology_type in ['N/A', None]:
        topology_type = summary.get('topology_type', 'Unknown')

    total_links = summary.get('total_links', len(model.links))
    healthy_links = summary.get('healthy_links', 0)
    healthy_pct = summary.get('healthy_percentage')
    if healthy_pct is None:
        healthy_pct = (healthy_links / total_links * 100.0) if total_links else 0.0

    crit_issues = 0
    warn_issues = 0
    for issue in getattr(validation, 'issues', []):
        sev = str(issue.get('severity', '')).lower()
        if 'critical' in sev:
            crit_issues += 1
        else:
            warn_issues += 1
    if not getattr(validation, 'issues', []):
        crit_issues = summary.get('critical', 0)
        warn_issues = summary.get('warnings', 0)

    ls_total = 0
    ls_active = 0
    for l in model.links:
        s_role = model.devices.get(l.get('source'), {}).get('role')
        t_role = model.devices.get(l.get('target'), {}).get('role')
        if set([s_role, t_role]) == set(['leaf', 'spine']):
            ls_total += 1
            status = str(l.get('status', '')).lower()
            if any(k in status for k in ['up', 'active', 'connected']):
                ls_active += 1
    efficiency = (ls_active / ls_total * 100.0) if ls_total else 0.0

    content = f"""# Fabric Discovery Report

**Generated**: {timestamp}

---

## Summary

- **Total Devices**: {len(model.devices)} ({counts['leaf']} Leaf | {counts['spine']} Spine | {counts['superspine']} SSP | {counts['host']} Host)
- **Total Links**: {len(model.links)}
- **Total Rails**: {total_rails}
- **Architecture**: {topology_type}
- **Context**: {str(transport_mode).upper()} Transport | {str(workload).capitalize()} Workload
- **Fabric Efficiency**: {efficiency:.1f}% ({ls_active}/{ls_total} leaf-spine links active)
- **Fabric Health**: {healthy_pct:.1f}% Links Online ({healthy_links}/{total_links})
- **Issues Detected**: {crit_issues} Critical, {warn_issues} Warnings
- **Port Errors**: {len(model.port_errors)}
- **Speed Mismatches**: {len(summary.get('speed_mismatches', []))}
- ✅ **{summary.get('healthy_links', 0)}** healthy links ({summary.get('healthy_percentage', 0):.1f}%)
- ⚠️ **{summary.get('warnings', 0)}** warnings ({summary.get('warning_percentage', 0):.1f}%)
- ❌ **{summary.get('critical', 0)}** critical issues ({summary.get('critical_percentage', 0):.1f}%)

"""
    return content

def _render_topology_validation_summary(validation, model, val_rules):
    content = "## Topology Validation Summary\n\n"
    content += "| Check ID | Connection | Expected | Actual | Status | Details |\n"
    content += "| --- | --- | --- | --- | --- | --- |\n"
    # Build isolated nodes from model for better context
    link_counts = defaultdict(int)
    for l in model.links:
        link_counts[l.get('source')] += 1
        link_counts[l.get('target')] += 1
    isolated_nodes = sorted([n for n, c in link_counts.items() if c == 0])

    for check in getattr(validation, 'topo_checks', []):
        check_id = check.get('check', 'N/A')
        node = check.get('node', 'N/A')
        expected = check.get('expected', 'N/A')
        actual = check.get('actual', 'N/A')
        status = check.get('status', 'N/A')
        details = check.get('details', 'N/A')

        if check_id == 'Isolated Nodes' and node == 'N/A' and isolated_nodes:
            node = ", ".join(isolated_nodes)
            expected = ">= 1 link"
            actual = "0 links"
        content += (
            f"| {check_id} | {node} | {expected} | {actual} | "
            f"{status} | {details} |\n"
        )
    content += "\n### Fabric Group Status Summary\n\n"
    content += "| Group | Leaf-Spine | Spine-SSP | Host Balance | Links (Act/Exp) |\n"
    content += "| --- | --- | --- | --- | --- |\n"

    rail_stats = getattr(validation, 'rail_stats', {})
    if rail_stats:
        for group, stats in rail_stats.items():
            ls = "✅" if stats.get('ls_status', True) else "❌"
            ss = "✅" if stats.get('ss_status', True) else "❌"
            hb = "✅" if stats.get('lh_status', True) else "❌"
            links = f"{stats.get('act', 'N/A')}/{stats.get('exp', 'N/A')}"
            content += f"| {group} | {ls} | {ss} | {hb} | {links} |\n"
        return content

    def rail_from_name(name):
        m = re.search(r'(Rail\d+)', str(name))
        return m.group(1) if m else None

    def status_from_counts(active, total):
        if total == 0:
            return "✅"
        return "✅" if active == total else "❌"

    balance_checks = getattr(validation, 'balance_checks', []) or []
    rails_from_balance = sorted({c.get('rail') for c in balance_checks if c.get('rail')})

    # Build link stats (overall + per-rail where possible)
    ls_total = 0
    ls_active = 0
    ss_total = 0
    ss_active = 0
    per_rail_ls = defaultdict(lambda: {'total': 0, 'active': 0})
    per_rail_ss = defaultdict(lambda: {'total': 0, 'active': 0})

    for l in model.links:
        s_role = model.devices.get(l.get('source'), {}).get('role')
        t_role = model.devices.get(l.get('target'), {}).get('role')
        status = str(l.get('status', '')).lower()
        is_up = any(k in status for k in ['up', 'active', 'connected'])
        if set([s_role, t_role]) == set(['leaf', 'spine']):
            ls_total += 1
            if is_up:
                ls_active += 1
            leaf = l.get('source') if s_role == 'leaf' else l.get('target')
            rail = rail_from_name(leaf)
            if rail:
                per_rail_ls[rail]['total'] += 1
                if is_up:
                    per_rail_ls[rail]['active'] += 1
        elif set([s_role, t_role]) == set(['spine', 'superspine']):
            ss_total += 1
            if is_up:
                ss_active += 1
            spine = l.get('source') if s_role == 'spine' else l.get('target')
            rail = rail_from_name(spine)
            if rail:
                per_rail_ss[rail]['total'] += 1
                if is_up:
                    per_rail_ss[rail]['active'] += 1

    # Expected link counts from rules (fallback to observed if missing)
    link_rules = val_rules.get('links', {})
    leaf_count = len([d for d, v in model.devices.items() if v.get('role') == 'leaf'])
    exp_ls_per_leaf = None
    if isinstance(link_rules.get('leaf_spine_l1'), int) and isinstance(link_rules.get('leaf_spine_l2'), int):
        exp_ls_per_leaf = link_rules.get('leaf_spine_l1') + link_rules.get('leaf_spine_l2')
    exp_ls_total = (exp_ls_per_leaf * leaf_count) if exp_ls_per_leaf is not None else ls_total
    exp_ss_per_spine = link_rules.get('spine_superspine')
    spine_count = len([d for d, v in model.devices.items() if v.get('role') == 'spine'])
    exp_ss_total = (exp_ss_per_spine * spine_count) if isinstance(exp_ss_per_spine, int) else ss_total

    def balance_status(checks):
        has_fail = any('FAIL' in str(c.get('status', '')).upper() for c in checks)
        has_warn = any('WARN' in str(c.get('status', '')).upper() for c in checks)
        if has_fail:
            return "❌"
        if has_warn:
            return "⚠️"
        return "✅"

    if rails_from_balance:
        for rail in rails_from_balance:
            rail_checks = [c for c in balance_checks if c.get('rail') == rail]
            ls_counts = per_rail_ls.get(rail, {'active': 0, 'total': 0})
            ss_counts = per_rail_ss.get(rail, {'active': 0, 'total': 0})
            ls_status = status_from_counts(ls_counts['active'], ls_counts['total'])
            ss_status = status_from_counts(ss_counts['active'], ss_counts['total'])
            hb_status = balance_status(rail_checks)
            links = f"{ls_counts['active']}/{ls_counts['total']}"
            content += f"| {rail} | {ls_status} | {ss_status} | {hb_status} | {links} |\n"
    else:
        ls_status = status_from_counts(ls_active, ls_total)
        ss_status = status_from_counts(ss_active, ss_total)
        hb_status = balance_status(balance_checks) if balance_checks else "✅"
        links = f"{ls_active}/{exp_ls_total if exp_ls_total else ls_total}"
        content += f"| All | {ls_status} | {ss_status} | {hb_status} | {links} |\n"
    return content

def _render_topology_overview(model, switches, hosts, adj):
    content = "---\n\n"
    content += "## Fabric Topology Overview\n\n"
    content += f"- **Switches**: {len(switches)}\n"
    content += f"- **Hosts**: {len(hosts)}\n\n"

    content += "### Switch to Switch Connection Matrix\n\n"
    if not switches:
        content += "_No switch connectivity data available._\n\n"
    else:
        content += "| Device | " + " | ".join(switches) + " |\n"
        content += "|" + "---|" * (len(switches) + 1) + "\n"
        for row_dev in switches:
            row = f"| **{row_dev}** |"
            for col_dev in switches:
                if row_dev == col_dev:
                    row += " . |"
                else:
                    val = adj[row_dev].get(col_dev, 0)
                    row += f" {val if val > 0 else ''} |"
            content += row + "\n"

    leafs = []
    for s in switches:
        role = model.devices.get(s, {}).get('role', 'unknown')
        if role == 'unknown':
            role = model.devices.get(s.split('.')[0], {}).get('role', 'unknown')
        if role == 'leaf':
            leafs.append(s)

    if hosts and leafs:
        content += "### Host to Leaf Connection Matrix\n\n"
        content += "| Device | " + " | ".join(leafs) + " |\n"
        content += "|" + "---|" * (len(leafs) + 1) + "\n"
        for row_dev in hosts:
            row = f"| **{row_dev}** |"
            for col_dev in leafs:
                val = adj[row_dev].get(col_dev, 0)
                row += f" {val if val > 0 else ''} |"
            content += row + "\n"
    else:
        content += "### Host to Leaf Connection Matrix\n\n"
        content += "_No host-to-leaf connectivity data available._\n"
    return content

def _render_configuration_audits(leaf_rail_map, summary):
    content = "---\n\n"
    content += "## Configuration Audits\n\n"
    content += "### Rail Balance (Hosts per Leaf per Rail)\n\n"
    if leaf_rail_map:
        rails_seen = set()
        for raw_rails in leaf_rail_map.values():
            for k in raw_rails.keys():
                rails_seen.add(str(k))
        def rail_sort_key(val):
            try:
                return int(val)
            except Exception:
                return val
        rails_sorted = sorted(rails_seen, key=rail_sort_key)
        content += "| Leaf | " + " | ".join([f"Rail {r}" for r in rails_sorted]) + " | Status |\n"
        content += "|" + "---|" * (len(rails_sorted) + 2) + "\n"
        for leaf in sorted(leaf_rail_map.keys()):
            raw_rails = leaf_rail_map[leaf]
            rails = {str(k): v for k, v in raw_rails.items()}
            vals = [rails.get(r, 0) for r in rails_sorted]
            non_zero = [v for v in vals if v > 0]
            status = "✅ Balanced"
            if non_zero and (max(non_zero) - min(non_zero) > 1):
                status = "⚠️ Imbalanced"
            row = "| " + leaf + " | " + " | ".join(str(v) for v in vals) + " | " + status + " |\n"
            content += row
    else:
        content += "_No rail alignment data available._\n"
    content += "\n"

    content += "### RDMA Mapping Consistency\n\n"
    rdma_map = summary.get('rdma_mapping', {})
    if rdma_map:
        content += "| Interface | RDMA Device | Status |\n"
        content += "| --------- | ----------- | ------ |\n"
        for iface in sorted(rdma_map.keys()):
            rdmas = rdma_map[iface]
            rdma_str = ", ".join(sorted(rdmas))
            status = "✅ Consistent" if len(rdmas) == 1 else "⚠️ Inconsistent"
            content += f"| {iface} | {rdma_str} | {status} |\n"
    else:
        content += "_No RDMA mapping data available._\n"
    return content

def _render_port_errors(all_switch_errors, all_host_errors):
    content = "---\n\n"
    content += "## Port Error Details\n\n"
    content += "### Switch Port Error Details\n\n"
    if all_switch_errors:
        content += "| Device | Port | RX_ERR | TX_ERR | RX_DRP | TX_DRP | Total |\n"
        content += "| ------ | ---- | ------ | ------ | ------ | ------ | ----- |\n"
        for err in all_switch_errors:
            content += f"| {err['device']} | {err['port']} | {err['rx_err']} | {err['tx_err']} | {err['rx_drp']} | {err['tx_drp']} | **{err['total']}** |\n"
        content += "\n"
    else:
        content += "_No switch port errors detected._\n\n"

    content += "### Host Port Error Details\n\n"
    if all_host_errors:
        content += "| Device | Port | RSFEC Uncorr | Rx Bad | Tx Bad | Total |\n"
        content += "| ------ | ---- | ------------ | ------ | ------ | ----- |\n"
        for err in all_host_errors:
            content += f"| {err['device']} | {err['port']} | {err.get('fec_uncorr', 0)} | {err.get('rx_bad', 0)} | {err.get('tx_bad', 0)} | **{err['total']}** |\n"
        content += "\n"
    else:
        content += "_No host port errors detected._\n\n"
    return content

def _render_full_connection_breakdown(model, sorted_devices, adj, total_conns):
    content = "---\n\n"
    content += "## Full Connection Breakdown\n\n"
    content += "```text\n"
    for dev in sorted_devices:
        role = model.devices.get(dev, {}).get('role', 'unknown')
        if role == 'unknown':
            short = dev.split('.')[0]
            role = model.devices.get(short, {}).get('role', 'unknown')
        count = total_conns[dev]
        content += f"\n🔹 {dev} [{role.upper()}] (Total: {count})\n"
        for neighbor, num in sorted(adj[dev].items()):
            n_role = model.devices.get(neighbor, {}).get('role', 'unknown')
            if n_role == 'unknown':
                n_role = model.devices.get(neighbor.split('.')[0], {}).get('role', 'unknown')
            content += f"    └── {neighbor:<20} ({n_role}): {num} links\n"
    content += "```\n"
    return content

def _render_critical_issues(summary):
    issues = summary.get('issues', [])
    content = "\n---\n\n"
    content += f"## Critical Issues ({len(issues)})\n\n"
    if issues:
        content += "| # | Issue | Severity |\n"
        content += "| --- | ----- | -------- |\n"
        for i, issue in enumerate(issues, 1):
            severity = "🔴 Critical" if "❌" in issue else "🟡 Warning"
            content += f"| {i} | {issue} | {severity} |\n"
    else:
        content += "_No critical issues detected in discovery data._\n"
    return content

def generate_discovery_report(model, validation, output_dir):
    """Generate fabric_report.md (Discovery Report)."""
    path = os.path.join(output_dir, "fabric_report.md")
    summary = model.summary
    leaf_rail_map = model.rail_map
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    val_rules = _load_validation_rules(output_dir)
    counts = Counter([d['role'] for d in model.devices.values()])
    all_switch_errors, all_host_errors = _split_port_errors(model)
    adj, total_conns = _build_adjacency(model)
    sorted_devices = _get_sorted_devices(model, adj)
    switches, hosts = _split_switches_hosts(model, sorted_devices)
    total_rails = _count_rails(model)

    content = _render_summary(timestamp, summary, model, counts, total_rails, validation, val_rules)
    content += _render_topology_validation_summary(validation, model, val_rules)
    content += _render_topology_overview(model, switches, hosts, adj)
    content += _render_configuration_audits(leaf_rail_map, summary)
    content += _render_port_errors(all_switch_errors, all_host_errors)
    content += _render_full_connection_breakdown(model, sorted_devices, adj, total_conns)
    content += _render_critical_issues(summary)

    with open(path, 'w') as f:
        f.write(content)



# ==============================================================================
# Validation Check Functions
# ==============================================================================

def check_link_state(model):
    def infer_root_cause(link):
        details = link.get('details', {})
        custom = link.get('custom_fields', {})

        if link.get('source') == "Disconnected" or link.get('target') == "Disconnected":
            return "No LLDP neighbor / cable missing or port down"

        phys_state = custom.get('rdma_phys_state') or details.get('Physical State')
        rdma_state = custom.get('rdma_state') or details.get('RDMA State')

        host_iface = details.get('Host Interface', {})
        host_link = host_iface.get('Link') or host_iface.get('Status')

        switch_port = details.get('Switch Port', {})
        switch_status = switch_port.get('Status') or switch_port.get('Oper')

        if phys_state and str(phys_state).upper() == "DISABLED":
            return "RDMA physical state DISABLED"
        if rdma_state and str(rdma_state).upper() in ["DOWN", "POLLING", "INIT", "DISABLED"]:
            return f"RDMA state {rdma_state}"
        if host_link and str(host_link).lower() in ["down", "disabled", "unknown"]:
            return f"Host link {host_link}"
        if switch_status and str(switch_status).lower() in ["down", "admin down", "disabled", "inactive"]:
            return f"Switch port {switch_status}"

        status = str(link.get('status', 'Unknown')).lower()
        if status not in ['up', 'active', 'connected', 'good'] and str(link.get('speed', '0')) in ['0', 'unknown']:
            return "No carrier / link not detected"
        return "Link down (cause unknown)"

    c_state_pass = 0
    c_state_warn = 0
    c_state_fail = 0
    down_links = []

    for l in model.links:
        status = str(l.get('status', 'Unknown')).lower()
        if status in ['up', 'active', 'connected', 'good']:
            c_state_pass += 1
        elif status == 'unknown':
            c_state_warn += 1
            down_links.append(l)
        else:
             c_state_fail += 1
             down_links.append(l)

    status_icon = "✅ PASS"
    if c_state_fail > 0: status_icon = "❌ FAIL"
    elif c_state_warn > 0: status_icon = "⚠️ WARN"

    status_text = f"P: {c_state_pass}, W: {c_state_warn}, F: {c_state_fail} | {c_state_pass} links UP, {c_state_warn} UNKNOWN, {c_state_fail} DOWN"

    out = render_check_header("Link State", status_icon, status_text)
    if down_links:
        out += "| Link ID | Source | Target | Status | State | Speed | Root Cause | Details |\n"
        out += "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        for l in down_links[:32]:
             det = l.get('details', {})
             phys_state = l.get('custom_fields', {}).get('rdma_phys_state') or det.get('Physical State') or l.get('custom_fields', {}).get('rdma_state', '-')
             status = str(l.get('status', 'Unknown')).upper()
             root_cause = infer_root_cause(l)
             det_str = f"Netdev: {det.get('Netdev', '-')}"
             out += f"| {l.get('id')} | {l.get('source')} ({l.get('source_port')}) | {l.get('target')} ({l.get('target_port')}) | **{status}** | {phys_state} | {l.get('speed')} | {root_cause} | {det_str} |\n"
        if len(down_links) > 32:
             out += f"| ... | ... | ... | ... | ... | ... | ... ({len(down_links)-32} more) | ... |\n"

    out += "\n---\n\n"
    return out

def check_link_speed(model, speed_label):
    issues = []
    c_pass = 0

    # speed_label comes from fabric_rules (e.g. "400G")
    target_speed = str(speed_label).upper().replace('G', '')

    for l in model.links:
        speed = str(l.get('speed', 'Unknown')).upper()
        if 'UNKNOWN' in speed:
             continue # Skip unknown for now, handled in State

        # Simple heuristic: if target valid and speed mismatch
        # Be careful with 2x200G vs 400G logic potentially, but for now simple string check
        if target_speed in speed:
            c_pass += 1
        elif "ACTIVE" in speed or "GOOD" in speed or "UP" in speed:
            # Sometimes speed field has status
            c_pass += 1
        else:
            issues.append(l)

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = f"P: {c_pass}, W: 0, F: {len(issues)} | {c_pass} links matching {target_speed}G target"
    if issues:
        status_text = f"P: {c_pass}, W: 0, F: {len(issues)} | {len(issues)} links with speed mismatch"

    out = render_check_header("Link Speed", status_icon, status_text)

    if issues:
        out += "| Link ID | Status | Current Speed | Issues | Action |\n"
        out += "| --- | --- | --- | --- | --- |\n"
        for l in issues[:15]:
            out += f"| {l.get('id')} | {l.get('status')} | {l.get('speed')} | Speed Mismatch | Force {target_speed}G |\n"
        if len(issues) > 15:
            out += f"| ... | ... | ... | ... ({len(issues)-15} more) | ... |\n"

        out += f"\n#### {speed_label} Speed Negotiation Matrix\n"
        out += "| Symptom | Config Match | Media Type | Fix Priority |\n"
        out += "| :--- | :--- | :--- | :--- |\n"
        out += "| DOWN | Yes | DAC/Optic | Cable/port physical check |\n"
        out += "| 200G/100G | No | Correct | Explicit Speed/FEC config |\n"
        out += f"| DOWN | No | Correct | Auto-neg settings (Force {speed_label}) |\n"
        out += "| 100G | Breakout | Native port | Recable breakout or reconfig |\n\n"

    out += "\n---\n\n"
    return out

def check_link_integrity(model):
    # FEC Uncorrectable
    issues = []

    for err in model.port_errors:
        fec = int(err.get('fec_uncorr', 0))
        if fec > 100:
             issues.append(f"**{err.get('device')}**:{err.get('port')} - {fec} uncorrectable blocks")

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    n_all = len(model.port_errors) or len(model.links)
    status_text = f"P: {n_all - len(issues)}, W: 0, F: {len(issues)} | No significant FEC uncorrectable errors detected."
    if issues:
         status_text = f"P: {n_all - len(issues)}, W: 0, F: {len(issues)} | {len(issues)} ports exceeding FEC uncorrectable limits (>100)"

    out = render_check_header("Link Integrity", status_icon, status_text)
    if issues:
        out += "| Port | FEC Uncorrectable |\n| --- | --- |\n"
        for i in issues[:10]:
             # Parse out basic info for table
             parts = i.split(' - ')
             out += f"| {parts[0]} | {parts[1]} |\n"
        if len(issues) > 10:
             out += f"| ... | ({len(issues)-10} more) |\n"
    out += "\n---\n\n"
    return out

def check_bit_error_rate(model):
    # Symbol/CRC errors
    issues = []

    for err in model.port_errors:
        sym = int(err.get('rx_bad', 0)) + int(err.get('tx_bad', 0)) # Using bad chars/CRC as proxy
        # Note: model.port_errors fields: rx_err, tx_err, rx_drp, tx_drp, fec_uncorr, tx_bad, rx_bad
        # Some sources map SymbolErrors to rx_bad

        if sym > 1000:
            issues.append(f"**{err.get('device')}**:{err.get('port')} - {sym} Errors")

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    n_all = len(model.port_errors) or len(model.links)
    status_text = f"P: {n_all - len(issues)}, W: 0, F: {len(issues)} | No significant Symbol/CRC errors detected."
    if issues:
        status_text = f"P: {n_all - len(issues)}, W: 0, F: {len(issues)} | {len(issues)} ports exceeding BER limits (>1000)"

    out = render_check_header("Bit Error Rate", status_icon, status_text)
    if issues:
        out += "| Port | Symbol/CRC Errors |\n| --- | --- |\n"
        for i in issues[:10]:
             parts = i.split(' - ')
             out += f"| {parts[0]} | {parts[1]} |\n"
    out += "\n---\n\n"
    return out

def check_transceiver_temp(model):
    pass_cnt = 0
    issues = []

    # Track critical vs warning for detailed reporting
    critical_issues = []
    warning_issues = []

    # Iterate links details
    for l in model.links:
        det = l.get('details', {})
        # Check Host Interface
        host_int = det.get('Host Interface', {})
        sw_port = det.get('Switch Port', {})

        for name, data in [("Host", host_int), ("Switch", sw_port)]:
            temp = data.get('Temperature', 'N/A')
            if temp == 'N/A': continue

            try:
                # Extract number
                val = float(re.sub(r'[^\d\.]', '', str(temp)))
                if val > 75: # Critical
                     msg = f"❌ **{l.get(name.lower() if name=='Switch' else 'source')}** ({name}): {val}°C (Critical)"
                     issues.append(msg)
                     critical_issues.append({'link': l.get('source'), 'temp': val, 'thresh': 75})
                elif val > 65: # Warning
                     msg = f"⚠️ **{l.get(name.lower() if name=='Switch' else 'source')}** ({name}): {val}°C (High)"
                     issues.append(msg)
                     warning_issues.append({'link': l.get('source'), 'temp': val, 'thresh': 65})
                else:
                    pass_cnt += 1
            except:
                pass

    status_icon = "✅ PASS"
    if any("❌" in i for i in issues):
        status_icon = "❌ FAIL"
    elif issues:
        status_icon = "⚠️ WARN"

    status_text = f"P: {pass_cnt}, W: {len(warning_issues)}, F: {len(critical_issues)} | {pass_cnt} modules within operational range."
    if issues:
        status_text = f"P: {pass_cnt}, W: {len(warning_issues)}, F: {len(critical_issues)} | {len(issues)} modules exceeding temperature thresholds."

    out = render_check_header("Transceiver Temperature", status_icon, status_text)
    if issues:
        out += "| Module | Temperature | Status |\n| --- | --- | --- |\n"
        for i in issues[:15]:
             out += f"| {i} |\n"
        if len(issues) > 15:
             out += f"| ... ({len(issues)-15} more) |\n"

        out += "\n**Recommendations**:\n"
        out += "1. **Increase Fan Speed**: Set fans to full speed mode via Redfish or IPMI.\n"
        out += "2. **Verify Airflow**: Ensure blocked air vents or cable management are not restricting airflow.\n"
        out += "3. **Monitor Trends**: Use `show interface transceiver eeprom --dom` to track temperature over time.\n"

        # Get unique devices from violations
        devices_affected = set()
        for i in issues:
            # extracting device name roughly
            dev_match = re.search(r'\*\*(.+?)\*\*', i)
            if dev_match:
                devices_affected.add(dev_match.group(1).split(':')[0])

        if devices_affected:
            out += f"\n**Devices Affected**: {', '.join(sorted(list(devices_affected))[:10])}"
            if len(devices_affected) > 10:
                out += f" (and {len(devices_affected) - 10} more)"
            out += "\n"

    out += "\n---\n\n"
    return out

def check_apc_upc(validation):
    entries = getattr(validation, 'apc_checks', [])
    issues = [c for c in entries if "WARN" in str(c.get('status', '')) or "FAIL" in str(c.get('status', ''))]
    skipped = [c for c in entries if "SKIP" in str(c.get('status', ''))]

    status_icon = "✅ PASS"
    status_text = "No APC/UPC mismatches detected."
    if issues:
        status_icon = "⚠️ WARN"
        status_text = f"{len(issues)} potential APC/UPC mismatches detected."
    elif skipped:
        status_icon = "⚠️ WARN"
        status_text = "No RX power data available for APC/UPC inference."

    out = render_check_header("APC/UPC Cable Type", status_icon, status_text)
    if issues:
        out += "| Device | Port | Speed | RX Power Min (dBm) | RX Power Avg (dBm) | TX Power (dBm) | Details |\n"
        out += "| --- | --- | --- | --- | --- | --- | --- |\n"
        for item in issues:
            out += f"| {item.get('device', 'N/A')} | {item.get('port', 'N/A')} | {item.get('speed', 'N/A')} | {item.get('rx_power', 'N/A')} | {item.get('rx_power_avg', 'N/A')} | {item.get('tx_power', 'N/A')} | {item.get('details', '')} |\n"
    out += "\n---\n\n"
    return out

def check_missing_cables(model, validation):
    missing_issues = [i for i in validation.issues if isinstance(i, dict) and i.get('connection_type') in ['Missing Link', 'Leaf-Spine', 'Spine-SuperSpine'] and "Missing Cable" in str(i.get('diagnosis',''))]
    count = len(missing_issues)
    total_links = len(model.links)

    status_icon = "✅ PASS"
    if count > 0: status_icon = "❌ FAIL"

    status_text = f"P: {total_links - count}, W: 0, F: {count} | All expected cables found."
    if count > 0:
        status_text = f"P: {total_links - count}, W: 0, F: {count} | {count} missing cables detected."

    out = render_check_header("Missing Cables", status_icon, status_text)
    if missing_issues:
        out += "| Device A | Port A (Phys/If) | Device B | Port B (Phys/If) | Diagnosis |\n"
        out += "| --- | --- | --- | --- | --- |\n"
        for i in missing_issues:
            port_a = i.get('port_a_phys', 'N/A')
            if i.get('a_interface'):
                port_a = f"{port_a} ({i.get('a_interface')})"
            port_b = i.get('port_b_phys', 'N/A')
            if i.get('b_interface'):
                port_b = f"{port_b} ({i.get('b_interface')})"
            out += f"| {i.get('device_a')} | {port_a} | {i.get('device_b')} | {port_b} | {i.get('diagnosis')} |\n"
    # The original code had a `missing_list` variable which was removed by the provided edit.
    # To avoid a NameError, this block is removed as `missing_list` is no longer defined.
    # if missing_list:
    #     if not missing_issues: out += "| Detail |\n| --- |\n"
    #     for i in missing_list:
    #         out += f"| {i} |\n"

    out += "\n---\n\n"
    return out

def check_cable_swap(model, validation):
    issues = [i for i in validation.issues if isinstance(i, dict) and i.get('connection_type') == 'Cable Swap']
    count = len(issues)
    total_links = len(model.links)

    status_icon = "✅ PASS"
    if count > 0: status_icon = "❌ FAIL"

    status_text = f"P: {total_links - count}, W: 0, F: {count} | Cabling matches reference topology."
    if count > 0:
        status_text = f"P: {total_links - count}, W: 0, F: {count} | {count} cable swaps detected."

    out = render_check_header("Cable Swap", status_icon, status_text)
    if count > 0:
        out += "**Why This Matters**:\n"
        out += "Cable swaps destroy ECMP symmetry and create persistent **hash polarization**. This leads to PFC deadlocks and RCCL timeouts.\n\n"

        # MGD Plan if available
        if hasattr(validation, 'fixation_plan') and validation.fixation_plan:
             out += "#### Topological Cable Swaps (MGD Plan)\n\n"
             out += "| Node | Action | Port (Phys/If) | Current (Actual) | Target (Expected) | Impact |\n"
             out += "| --- | --- | --- | --- | --- | --- |\n"
             for step in validation.fixation_plan:
                 action_icon = "🔌 REWIRE" if step['action'] == 'REWIRE' else "➕ CONNECT" if step['action'] == 'CONNECT' else "🔍 VALIDATE"
                 port = step.get('port', 'N/A')
                 port_phys = step.get('port_phys', 'N/A')
                 if port != 'N/A':
                     port = f"{port_phys} ({port})" if port_phys not in ['N/A', 'Unknown'] else port
                 impact = step.get('impact', 'Medium')
                 impact_icon = "🔴 CRITICAL" if impact == 'CRITICAL' else "🟠 HIGH" if impact == 'HIGH' else "🟡 Medium"
                 out += f"| **{step['node']}** | {action_icon} | {port} | {step.get('current','')} | **{step.get('target','')}** | {impact_icon} |\n"
             out += "\n"

        out += "#### Host-to-Rail Alignment Issues\n"
        out += "| Detected Swap |\n| --- |\n"
        for s in issues[:15]: # Changed from 'swaps' to 'issues'
            out += f"| {s} |\n"
        if count > 15:
            out += f"| ... ({count-15} more) |\n"

        out += "\n**Recommendations**:\n"
        out += "1. **Physical Trace**: Use the MGD plan above to identify and label cables BEFORE disconnecting.\n"
        out += "2. **Standardization**: Ensure MPO patch panels are correctly labeled.\n"
        out += "3. **Post-Fix**: Run `fabric_analyzer.py` again to confirm all REWIRE actions are complete.\n"

    out += "\n---\n\n"
    return out



def check_mtu_mismatch(model, validation):
    issues = [c for c in getattr(validation, 'mtu_checks', []) if '❌' in c.get('status','') or '⚠️' in c.get('status','')]
    total_links = len(model.links)

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = f"P: {total_links - len(issues)}, W: 0, F: {len(issues)} | MTU 9216 consistent across fabric."
    if issues:
        status_text = f"P: {total_links - len(issues)}, W: 0, F: {len(issues)} | {len(issues)} MTU mismatches detected."

    out = render_check_header("MTU Mismatch", status_icon, status_text)
    if issues:
        out += "| Mismatch |\n| --- |\n"
        for i in issues:
            detail = i.get('details') if isinstance(i, dict) else i
            out += f"| {detail} |\n"
    out += "\n---\n\n"
    return out

def check_leaf_host_ip(validation):
    # Check for IP pattern issues in generic issues or ip_checks
    issues = []
    for i in validation.ip_checks:
        details = str(i.get('details', '')).lower()
        status = str(i.get('status', '')).upper()

        # Include if explicit failure and related to Leaf/Group/Rack
        if "fail" in status and ("leafgroup" in details or "rack" in details):
            issues.append(i)

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    n_all = len(validation.ip_checks)
    status_text = f"P: {n_all - len(issues)}, W: 0, F: {len(issues)} | Hosts located in correct Rack/Leaf subnets."
    if issues:
        status_text = f"P: {n_all - len(issues)}, W: 0, F: {len(issues)} | {len(issues)} rack location/IP mismatches."

    out = render_check_header("Leaf-Host IP Pattern", status_icon, status_text)
    if issues:
        out += "| Host | IP | Status | Details |\n| --- | --- | --- | --- |\n"
        for i in issues:
            out += f"| {i.get('host')} | {i.get('host_ip')} | {i.get('status')} | {i.get('details')} |\n"

        out += "\n#### Rack-Subnet Alignment Matrix\n"
        out += "| Rack ID | Target Subnet | Gateway | VLAN |\n"
        out += "| :--- | :--- | :--- | :--- |\n"
        out += "| Rack 1 | 192.168.1.0/24 | .1 | 101 |\n"
        out += "| Rack 2 | 192.168.2.0/24 | .1 | 102 |\n"
        out += "| Rack N | 192.168.N.0/24 | .1 | 100+N |\n"

    out += "\n---\n\n"
    return out

def check_host_redundancy(model, validation):
    issues = [c for c in getattr(validation, 'redundancy_checks', []) if '❌' in c.get('status','') or '⚠️' in c.get('status','')]
    total_hosts = sum(1 for d in model.devices.values() if d.get('role') == 'host')

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = f"P: {total_hosts - len(issues)}, W: 0, F: {len(issues)} | All hosts have redundant uplinks (Bond active)."
    if issues:
        status_text = f"P: {total_hosts - len(issues)}, W: 0, F: {len(issues)} | {len(issues)} hosts with degraded redundancy."

    out = render_check_header("Host Redundancy", status_icon, status_text)
    if issues:
        out += "| Host | Status | Details |\n| --- | --- | --- |\n"
        for i in issues:
            out += f"| {i.get('host')} | {i.get('status')} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_buffer_exhaustion(model, validation):
    issues = [c for c in getattr(validation, 'buffer_checks', []) if '❌' in c.get('status','') or '⚠️' in c.get('status','')]
    total_ports = len(model.links) * 2

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = f"P: {total_ports - len(issues)}, W: 0, F: {len(issues)} | Buffer utilization within safe limits."
    if issues:
        status_text = f"P: {total_ports - len(issues)}, W: 0, F: {len(issues)} | {len(issues)} buffer limit violations detected."

    out = render_check_header("Buffer Exhaustion", status_icon, status_text)
    if issues:
        out += "| Device | Port | Status | Details |\n| --- | --- | --- | --- |\n"
        for i in issues:
            out += f"| {i.get('device')} | {i.get('port')} | {i.get('status')} | {i.get('details')} |\n"

        out += "\n#### Buffer Health Matrix\n"
        out += "| Symptom | Shared Pool | Lossless Q Depth | Likely Cause |\n"
        out += "| --- | --- | --- | --- |\n"
        out += "| Tail Drops | <70% | <50% | RCCL Hash Polarization |\n"
        out += "| PFC Storms | >90% | >80% | Insufficient Alpha Headroom |\n"
        out += "| Random Disconnects | >95% | >90% | ASIC Shared Pool Drain (Bug) |\n"

    out += "\n---\n\n"
    return out

def check_mac_flapping(validation):
    # validation.mac_checks
    issues = [i for i in validation.mac_checks if '❌' in str(i.get('status','')) or '⚠️' in str(i.get('status',''))]
    total_checks = len(validation.mac_checks)

    status_icon = "✅ PASS"
    if any('❌' in str(i.get('status','')) for i in issues):
        status_icon = "❌ FAIL"
    elif issues:
        status_icon = "⚠️ WARN"

    status_text = f"P: {len(validation.mac_checks or [1]) - len(issues)}, W: 0, F: {len(issues)} | L2 forwarding stable. Total checks: {total_checks}."
    if issues:
        status_text = f"P: {len(validation.mac_checks or [1]) - len(issues)}, W: 0, F: {len(issues)} | {len(issues)} MAC flapping indicators. Total checks: {total_checks}."

    out = render_check_header("MAC Flapping", status_icon, status_text)
    if issues:
        out += "| MAC | Details |\n| --- | --- |\n"
        for i in issues:
            out += f"| {i.get('mac', 'N/A')} | {i.get('details')} |\n"

        out += "\n#### MAC Flap Root Cause Matrix\n"
        out += "| Flapping Ports | MAC Owner | Likely Root Cause | Recommended Fix |\n"
        out += "| --- | --- | --- | --- |\n"
        out += "| LACP Bond Members | Single Host | FEC/Symbol Errors | Clean/Replace Optics |\n"
        out += "| Same Rack Leaf Ports | Multiple Hosts | STP Loop | Audit rack cabling |\n"
        out += "| Cross-Rack Ports | Single MAC | Duplicate MAC | Fix vNIC/VF config |\n"

    out += "\n---\n\n"
    return out

def check_congestion_signals(validation):
    # validation.congestion_checks
    issues = [i for i in validation.congestion_checks if i.get('status') != '✅ PASS']

    status_icon = "✅ PASS"
    if any("❌" in str(i.get('status', '')) for i in issues):
        status_icon = "❌ FAIL"
    elif issues:
        status_icon = "⚠️ WARN"

    status_text = "Congestion signals (ECN/CNP) low."
    if issues:
        status_text = f"{len(issues)} congestion hotspots."

    out = render_check_header("Congestion Signals", status_icon, status_text)
    if issues:
        out += "| Node | Signal |\n| --- | --- |\n"
        for i in issues:
            node = i.get('node', i.get('device', 'Unknown'))
            out += f"| {node} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_pfc_deadlock(validation):
    # Use PFC storm risk as a proxy for deadlock risk
    issues = [i for i in validation.pfc_storm_checks if '❌' in str(i.get('status','')) or '⚠️' in str(i.get('status',''))]

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = "PFC Deadlock risk mitigation active."
    if issues:
         status_text = f"{len(issues)} potential deadlock risks detected."

    out = render_check_header("PFC Deadlock Risk", status_icon, status_text)
    if issues:
        out += "| Node | Risk |\n| --- | --- |\n"
        for i in issues:
            node = i.get('node', i.get('device', 'Unknown'))
            out += f"| {node} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_pfc_storm_analysis(validation):
    issues = [i for i in validation.pfc_storm_checks if '❌' in str(i.get('status','')) or '⚠️' in str(i.get('status',''))]

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL" if any('❌' in str(i.get('status','')) for i in issues) else "⚠️ WARN"

    status_text = "No significant PFC pause storms detected."
    if issues:
        status_text = f"{len(issues)} PFC storm risk indicators."

    out = render_check_header("PFC Storm Analysis", status_icon, status_text)
    if issues:
        out += "| Node | Details |\n| --- | --- |\n"
        for i in issues:
            node = i.get('node', i.get('device', 'Unknown'))
            out += f"| {node} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_qos_consistency(validation):
    # validation.qos_checks
    issues = [i for i in validation.qos_checks if i.get('status') == 'FAIL']

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = "QoS profiles consistent across fabric."
    if issues:
        status_text = f"{len(issues)} QoS profile mismatches."

    out = render_check_header("QoS Consistency", status_icon, status_text)
    if issues:
        out += "| Node | Profile Mismatch |\n| --- | --- |\n"
        for i in issues:
            out += f"| {i.get('node')} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_dcqcn_config(validation):
    # validation.dcqcn_checks
    issues = [i for i in validation.dcqcn_checks if i.get('status') == 'FAIL']

    status_icon = "✅ PASS"
    if issues: status_icon = "⚠️ WARN"

    status_text = "DCQCN parameters synchronized."
    if issues:
        status_text = f"{len(issues)} DCQCN config deviations."

    out = render_check_header("DCQCN Config", status_icon, status_text)
    if issues:
        out += "| Node | Deviation |\n| --- | --- |\n"
        for i in issues:
            out += f"| {i.get('node')} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_pfc_config(validation):
    # validation.pfc_checks (non-deadlock)
    issues = [i for i in validation.pfc_checks if "deadlock" not in str(i.get('details','')).lower() and i.get('status') == 'FAIL']

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = "PFC enabled and matching on priorities 3,4."
    if issues:
        status_text = f"{len(issues)} PFC configuration errors."

    out = render_check_header("PFC Config", status_icon, status_text)
    if issues:
        out += "| Node | Error |\n| --- | --- |\n"
        for i in issues:
            out += f"| {i.get('node')} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_cross_layer_pfc(validation):
    # validation.cross_layer_checks
    issues = [i for i in validation.cross_layer_checks if i.get('status') == 'FAIL']

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = "Host-Switch PFC negotiation successful."
    if issues:
        status_text = f"{len(issues)} cross-layer PFC mismatches."

    out = render_check_header("Cross-Layer PFC", status_icon, status_text)
    if issues:
        out += "| Link | Mismatch |\n| --- | --- |\n"
        for i in issues:
            out += f"| {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_rx_lane_health(model):
    issues = []

    def resolve_side(link, side):
        src = link.get('source')
        tgt = link.get('target')
        src_role = model.devices.get(src, {}).get('role', '')
        tgt_role = model.devices.get(tgt, {}).get('role', '')
        if side == 'Host Interface':
            if src_role == 'host':
                return src, link.get('source_port')
            if tgt_role == 'host':
                return tgt, link.get('target_port')
        if side == 'Switch Port':
            if src_role != 'host':
                return src, link.get('source_port')
            if tgt_role != 'host':
                return tgt, link.get('target_port')
        return src, link.get('source_port')

    for l in model.links:
        det = l.get('details', {})
        # Check both sides
        for side in ['Host Interface', 'Switch Port']:
            data = det.get(side, {})
            # Look for keys like "Lane 0 Rx Power", "Rx0", etc.
            # Or formatted lane output

            # Simple heuristic: Check for "Loss of Signal" or "Lock" in any key
            for k, v in data.items():
                device, port_if = resolve_side(l, side)
                port_if = data.get('Interface', port_if)
                port_phys = extract_port_from_alias(data.get('Alias', data.get('alias', 'N/A')))
                if "Loss of Signal" in k and "Yes" in str(v):
                     issues.append({
                         'device': device,
                         'port_if': port_if,
                         'port_phys': port_phys,
                         'detail': f"{k} = {v}"
                     })
                if "CDR Lock" in k and "No" in str(v):
                     issues.append({
                         'device': device,
                         'port_if': port_if,
                         'port_phys': port_phys,
                         'detail': f"{k} = {v}"
                     })

    # Also check if we have explicit lane health data in model (if added by analyzer)

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = "All lanes aligned and locked."
    if issues:
        status_text = f"{len(issues)} lane health issues detected."

    out = render_check_header("Rx Lane Health", status_icon, status_text)
    if issues:
        out += "| Device | Port (Phys/If) | Issue |\n| --- | --- | --- |\n"
        for i in issues[:10]:
            port = i.get('port_if', 'N/A')
            port_phys = i.get('port_phys', 'N/A')
            if port_phys not in ['N/A', 'Unknown'] and port != 'N/A':
                port = f"{port_phys} ({port})"
            out += f"| {i.get('device')} | {port} | {i.get('detail')} |\n"

        out += "\n#### Lane Health Matrix\n"
        out += "| Symptom | Lane 0 | Lanes 1-3 | Likely Root Cause | Fix Priority |\n"
        out += "| :--- | :--- | :--- | :--- | :--- |\n"
        out += "| FEC 50K | 100 | Normal | VCSEL array failure | REPLACE Optic |\n"
        out += "| RxPower -10dBm | -2dBm | Normal | MPO contamination | Clean ferrules (3x) |\n"
        out += "| High symbol | Normal | Normal | SerDes / Cage | Move Optic to Iso |\n\n"

        out += "**Success Criteria Checklist:**\n"
        out += "- [ ] RxPower: All 4 lanes ±1dB balanced\n"
        out += "- [ ] FEC uncorrectable: All lanes < 1K/hour\n"
        out += "- [ ] No single lane outliers (>10x avg)\n"

    out += "\n---\n\n"
    return out

def check_tx_lane_health(model):
    issues = []

    for l in model.links:
        det = l.get('details', {})
        for side in ['Host Interface', 'Switch Port']:
            data = det.get(side, {})
            # Check for generic Alarms/Warnings in DOM
            for k, v in data.items():
                if "Alarm" in k or "Warning" in k:
                    # Ignore minor warnings if needed, but report for now
                    if "High" in str(v) or "Low" in str(v) or "True" in str(v):
                         src = l.get('source')
                         tgt = l.get('target')
                         src_role = model.devices.get(src, {}).get('role', '')
                         tgt_role = model.devices.get(tgt, {}).get('role', '')
                         if side == 'Host Interface':
                             device = src if src_role == 'host' else tgt
                             port_if = l.get('source_port') if src_role == 'host' else l.get('target_port')
                         else:
                             device = src if src_role != 'host' else tgt
                             port_if = l.get('source_port') if src_role != 'host' else l.get('target_port')

                         port_if = data.get('Interface', port_if)
                         port_phys = extract_port_from_alias(data.get('Alias', data.get('alias', 'N/A')))
                         issues.append({
                             'device': device,
                             'port_if': port_if,
                             'port_phys': port_phys,
                             'detail': f"{k}: {v}"
                         })

    status_icon = "✅ PASS"
    if issues: status_icon = "⚠️ WARN" # Tx often warns before fail

    status_text = "Transceiver transmission metrics within specs."
    if issues:
        status_text = f"{len(issues)} transceiver DOM warnings."

    out = render_check_header("Tx Lane Health", status_icon, status_text)
    if issues:
        out += "| Device | Port (Phys/If) | DOM Warning |\n| --- | --- | --- |\n"
        for i in issues[:10]:
            port = i.get('port_if', 'N/A')
            port_phys = i.get('port_phys', 'N/A')
            if port_phys not in ['N/A', 'Unknown'] and port != 'N/A':
                port = f"{port_phys} ({port})"
            out += f"| {i.get('device')} | {port} | {i.get('detail')} |\n"
    out += "\n---\n\n"
    return out

def check_lldp_mismatch(model, validation):
    issues = [c for c in getattr(validation, 'lldp_checks', []) if '❌' in c.get('status','') or '⚠️' in c.get('status','')]
    total_links = len(model.links)

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = f"P: {total_links - len(issues)}, W: 0, F: {len(issues)} | LLDP neighbors match topology."
    if issues:
        status_text = f"P: {total_links - len(issues)}, W: 0, F: {len(issues)} | LLDP neighbor mismatches detected."

    out = render_check_header("LLDP Mismatch", status_icon, status_text)
    if issues:
        out += "| Mismatch |\n| --- |\n"
        for i in issues[:10]:
            out += f"| {i} |\n"
    out += "\n---\n\n"
    return out

def check_topology_architecture(model, validation):
    # Check structured rail_topo_checks first
    issues = []

    # 1. Check structured rail_topo_checks
    for c in validation.rail_topo_checks:
         if 'FAIL' in str(c.get('status', '')):
             issues.append(f"{c.get('node', 'Unknown')}: {c.get('details', 'Violation')}")

    # 2. Check generic issues if not covered
    if not issues:
        issues = [i for i in validation.issues if "Architecture" in str(i) or "Spine count" in str(i)]

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = f"P: {len(validation.rail_topo_checks) - len(issues)}, W: 0, F: {len(issues)} | Fabric architecture (Spine/Leaf counts) compliant."
    if issues:
        status_text = f"P: {len(validation.rail_topo_checks) - len(issues)}, W: 0, F: {len(issues)} | {len(issues)} architecture violations."

    out = render_check_header("Topology Architecture", status_icon, status_text)
    if issues:
        out += "| Violation |\n| --- |\n"
        for i in issues:
            out += f"| {str(i)} |\n"

        out += "\n**Reference Targets:**\n"
        out += "- **1:1 AI Training**: 8 Spines per Leaf (Non-blocking)\n"
        out += "- **3:1 Inference**: 4 Spines per Leaf (Blocking)\n"
        out += "- **Note**: Missing planes or odd spine counts cause fatal RCCL topology verification failures.\n"

    out += "\n---\n\n"
    return out

def check_topology_consistency(validation):
    # Check topo_checks
    fails = [c for c in validation.topo_checks if c.get('status') == 'FAIL']

    status_icon = "✅ PASS"
    if fails: status_icon = "❌ FAIL"

    status_text = "Graph topology rules passed."
    if fails:
        status_text = f"{len(fails)} topology rule violations."

    out = render_check_header("Topology Consistency", status_icon, status_text)
    if fails:
        out += "| Rule | Node | Details |\n| --- | --- | --- |\n"
        for f in fails:
            out += f"| {f.get('check')} | {f.get('node')} | {f.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_rail_balance(validation):
    # validation.balance_checks
    # [{'leaf': 'x', 'exp': 8, 'act': 8, 'status': '✅ PASS'}]
    imbalanced = [c for c in validation.balance_checks if 'IMBALANCED' in c.get('status','')]

    status_icon = "✅ PASS"
    if imbalanced: status_icon = "⚠️ WARN"

    status_text = f"P: {len(validation.balance_checks) - len(imbalanced)}, W: {len(imbalanced)}, F: 0 | Hosts evenly distributed across rails."
    if imbalanced:
        status_text = f"P: {len(validation.balance_checks) - len(imbalanced)}, W: {len(imbalanced)}, F: 0 | {len(imbalanced)} leaves with host count imbalance."

    out = render_check_header("Rail Balance", status_icon, status_text)
    if imbalanced:
        out += "| Leaf | Expected | Actual | Status |\n| --- | --- | --- | --- |\n"
        for i in imbalanced:
            out += f"| {i.get('leaf')} | {i.get('exp')} | {i.get('act')} | {i.get('status')} |\n"
    out += "\n---\n\n"
    return out

def check_ecmp_asymmetry(validation):
    # validation.ecmp_checks
    fails = [c for c in validation.ecmp_checks if c.get('status') == 'FAIL' or c.get('status') == 'WARN']

    status_icon = "✅ PASS"
    if fails: status_icon = "❌ FAIL"

    status_text = "Symmetric ECMP paths verified."
    if fails:
        status_text = f"{len(fails)} ECMP asymmetry instances."

    out = render_check_header("ECMP Path Asymmetry", status_icon, status_text)
    if fails:
        out += "| Switch | Asymmetry Detail |\n| --- | --- |\n"
        for f in fails:
            out += f"| {f.get('node')} | {f.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_oversubscription(validation):
    # validation.capacity_checks
    fails = [c for c in validation.capacity_checks if c.get('status') == 'FAIL']
    total_checks = len(validation.capacity_checks)

    status_icon = "✅ PASS"
    if fails: status_icon = "⚠️ WARN" # Usually a design choice/warn not fail

    status_text = f"Oversubscription ratios within limits. Total checks: {total_checks}."
    if fails:
        status_text = f"{len(fails)} oversubscription warnings. Total checks: {total_checks}."

    out = render_check_header("Oversubscription", status_icon, status_text)
    if fails:
        out += "| Switch | Ratio | Details |\n| --- | --- | --- |\n"
        for f in fails:
             out += f"| {f.get('device')} | {f.get('ratio', 'N/A')} | {f.get('status')} |\n"
    out += "\n---\n\n"
    return out

def check_ip_configuration(model, validation):
    issues = []
    for c in getattr(validation, 'ip_checks', []):
        details = str(c.get('details', '')).lower()
        status = str(c.get('status', '')).upper()
        if "fail" in status and ("gateway" in details or "railsubnet" in details or "subnet" in details or "ip" in details):
            issues.append(c)
    total_hosts = sum(1 for d in model.devices.values() if d.get('role') == 'host')

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = f"P: {max(0, total_hosts - len(issues))}, W: 0, F: {len(issues)} | All host IP configurations valid."
    if issues:
        status_text = f"P: {max(0, total_hosts - len(issues))}, W: 0, F: {len(issues)} | {len(issues)} host IP configuration issues."

    out = render_check_header("IP Configuration", status_icon, status_text)
    if issues:
        out += "| Host | Status | Details |\n| --- | --- | --- |\n"
        for i in issues:
            out += f"| {i.get('host')} | {i.get('status')} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_node_identity(model, validation):
    issues = [c for c in getattr(validation, 'identity_checks', []) if '❌' in c.get('status','') or '⚠️' in c.get('status','')]
    total_hosts = sum(1 for d in model.devices.values() if d.get('role') == 'host')

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = f"P: {max(0, total_hosts - len(issues))}, W: 0, F: {len(issues)} | Host identity checks aligned."
    if issues:
        status_text = f"P: {max(0, total_hosts - len(issues))}, W: 0, F: {len(issues)} | {len(issues)} identity alignment issues."

    out = render_check_header("Node Identity", status_icon, status_text)
    if issues:
        out += "| Host | Status | Details |\n| --- | --- | --- |\n"
        for i in issues:
            out += f"| {i.get('host')} | {i.get('status')} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_historical_integrity(validation):
    issues = [c for c in getattr(validation, 'history_checks', []) if '❌' in c.get('status','') or '⚠️' in c.get('status','')]
    total_checks = len(getattr(validation, 'history_checks', []))

    status_icon = "✅ PASS"
    if any('❌' in str(i.get('status','')) for i in issues):
        status_icon = "❌ FAIL"
    elif issues:
        status_icon = "⚠️ WARN"

    status_text = f"No unexpected hardware identity changes detected. Total checks: {total_checks}."
    if issues:
        status_text = f"{len(issues)} baseline drift events detected. Total checks: {total_checks}."

    out = render_check_header("Historical Integrity", status_icon, status_text)
    if issues:
        out += "| Host | Status | Details |\n| --- | --- | --- |\n"
        for i in issues:
            out += f"| {i.get('host', 'N/A')} | {i.get('status')} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def check_bgp_sessions(model, validation):
    issues = [c for c in getattr(validation, 'bgp_checks', []) if '❌' in c.get('status','') or '⚠️' in c.get('status','')]
    total_switches = sum(1 for d in model.devices.values() if d.get('role') in ['spine', 'superspine', 'leaf'])

    status_icon = "✅ PASS"
    if issues: status_icon = "❌ FAIL"

    status_text = f"P: {max(0, total_switches - len(issues))}, W: 0, F: {len(issues)} | All BGP sessions established."
    if issues:
        status_text = f"P: {max(0, total_switches - len(issues))}, W: 0, F: {len(issues)} | {len(issues)} nodes with BGP session issues."

    out = render_check_header("BGP Sessions", status_icon, status_text)
    if issues:
        out += "| Node | Status | Details |\n| --- | --- | --- |\n"
        for i in issues:
            out += f"| {i.get('device')} | {i.get('status')} | {i.get('details')} |\n"
    out += "\n---\n\n"
    return out

def generate_validation_report(model, validation, output_dir):
    path = os.path.join(output_dir, "fabric_validation.md")
    content = f"# Fabric Validation Results & Recommendations\n\n"
    content += f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"


    # --- Prepare Check Blocks ---

    # Load rules for speed label
    rules_path = os.path.join(output_dir, "fabric_rules.yaml")
    speed_label = "400G" # Default
    if os.path.exists(rules_path):
        import yaml
        try:
             with open(rules_path) as f:
                  r = yaml.safe_load(f)
                  speed_label = str(r.get('validation_rules',{}).get('global',{}).get('speed', '400G'))
        except: pass

    # Define all checks in grouped structure
    # Format: (Category Name, List of (Check Title, Check Output))
    # Note: Check Title here MUST match the title passed to render_check_header inside the function
    # to ensure the anchor link works correctly.

    phy_checks = [
        ("Link State", check_link_state(model)),
        ("Link Speed", check_link_speed(model, speed_label)),
        ("Link Integrity", check_link_integrity(model)),
        ("Bit Error Rate", check_bit_error_rate(model)),
        ("Rx Lane Health", check_rx_lane_health(model)),
        ("Tx Lane Health", check_tx_lane_health(model)),
        ("Transceiver Temperature", check_transceiver_temp(model)),
        ("APC/UPC Cable Type", check_apc_upc(validation))
    ]

    topo_checks = [
        ("Missing Cables", check_missing_cables(model, validation)),
        ("Cable Swap", check_cable_swap(model, validation)),
        ("LLDP Mismatch", check_lldp_mismatch(model, validation)),
        ("Topology Architecture", check_topology_architecture(model, validation)),
        ("Topology Consistency", check_topology_consistency(validation)),
        ("Rail Balance", check_rail_balance(validation)),
        ("ECMP Path Asymmetry", check_ecmp_asymmetry(validation)),
        ("Oversubscription", check_oversubscription(validation))
    ]

    config_checks = [
        ("MTU Mismatch", check_mtu_mismatch(model, validation)),
        ("IP Configuration", check_ip_configuration(model, validation)),
        ("Node Identity", check_node_identity(model, validation)),
        ("Historical Integrity", check_historical_integrity(validation)),
        ("Leaf-Host IP Pattern", check_leaf_host_ip(validation)),
        ("Host Redundancy", check_host_redundancy(model, validation)),
        ("Buffer Exhaustion", check_buffer_exhaustion(model, validation)),
        ("MAC Flapping", check_mac_flapping(validation)),
        ("QoS Consistency", check_qos_consistency(validation)),
        ("DCQCN Config", check_dcqcn_config(validation)),
        ("BGP Sessions", check_bgp_sessions(model, validation))
    ]

    perf_checks = [
        ("PFC Config", check_pfc_config(validation)),
        ("Cross-Layer PFC", check_cross_layer_pfc(validation)),
        ("PFC Deadlock Risk", check_pfc_deadlock(validation)),
        ("PFC Storm Analysis", check_pfc_storm_analysis(validation)),
        ("Congestion Signals", check_congestion_signals(validation))
    ]

    all_groups = [
        ("Physical Layer Checks", phy_checks),
        ("Connectivity & Topology", topo_checks),
        ("Configuration & System Health", config_checks),
        ("Performance & Flow Control", perf_checks)
    ]

    # --- Generate Summary Table ---
    content += "## Validation Checks Summary\n\n"
    content += "| Check | Category | Symptom | Severity | Status | Pass | Warn | Fail |\n"
    content += "| --- | --- | --- | --- | --- | --- | --- | --- |\n"

    def get_status_str(text):
        if "❌" in text: return "❌ FAIL"
        if "⚠️" in text: return "⚠️ WARN"
        if "✅" in text: return "✅ PASS"
        return "❓ Unknown"

    def slugify(text):
        return text.lower().replace(" ", "-").replace("&", "").replace("---", "-")

    for group_name, checks in all_groups:
        for title, result in checks:
            status = get_status_str(result)
            link = slugify(title)

            # Lookup metadata
            meta = CHECK_METADATA.get(title, {})
            category = meta.get("category", group_name.split()[0]) # Fallback to group name first word
            symptom = meta.get("symptom", "")
            severity = meta.get("severity", "Warning")

            # Parse counts from result string if available, or default based on status
            # Heuristic: Look for "X issues detected" or specific counts in result string if possible
            # But the current check functions return markdown text, not structured counts.
            # We will parse the text for numbers if present, otherwise binary.

            n_pass = 0
            n_warn = 0
            n_fail = 0

            # Rough heuristic extraction from result text (custom for each check style if needed)
            # Most checks return text: "Status: ICON - EXT. \n ... | details |"
            # If FAIL/WARN, we count lines in table?

            # Total Nodes/Links Context (Approximate)
            total_devs = len(model.devices)
            total_links = len(model.links)

            # 1. Try to parse keys: "P: X, W: Y, F: Z"
            count = 0
            p_match = re.search(r'P:\s*(\d+)', result)
            w_match = re.search(r'W:\s*(\d+)', result)
            f_match = re.search(r'F:\s*(\d+)', result)

            if p_match or w_match or f_match:
                n_pass = int(p_match.group(1)) if p_match else 0
                n_warn = int(w_match.group(1)) if w_match else 0
                n_fail = int(f_match.group(1)) if f_match else 0
                # Skip the rest of normalization logic
            else:
                # 2. Fallback to Status line parsing
                status_line_match = re.search(r'\*\*Status\*\*:\s*.*?\s*-\s*(\d+)', result)
                if status_line_match:
                    count = int(status_line_match.group(1))
                else:
                    # 3. Fallback to counting table rows
                    clean_result = result.split("\n####")[0]
                    table_lines = [l for l in clean_result.split('\n') if l.strip().startswith('|') and '---' not in l and 'Node' not in l and 'Link' not in l]
                    count = len(table_lines)

                # Assign based on status
                if "FAIL" in status:
                    n_fail = count if count > 0 else 1
                    n_pass = 0
                elif "WARN" in status:
                    n_warn = count if count > 0 else 1
                    n_pass = 0
                else:
                    n_pass = total_links if category == "Physical" else total_devs

            # Normalization logic for fallbacks (if needed)
            if not (p_match or w_match or f_match):
                if category == "Physical":
                    if n_fail + n_warn > 0:
                        n_pass = max(0, total_links - n_fail - n_warn)
                    else:
                        n_pass = total_links
                elif category == "Connectivity" or category == "Topology":
                     if title == "Missing Cables":
                         n_pass = total_links
                     else:
                         n_pass = total_devs

                     if n_fail + n_warn > 0:
                         n_pass = max(0, n_pass - n_fail - n_warn)

                if title in ["Topology Architecture", "Oversubscription"]:
                     if n_fail+n_warn == 0: n_pass = 1
                else:
                     if n_pass == 0 and n_fail == 0 and n_warn == 0: n_pass = 0 # Placeholder

            # Formatting table row
            symptom_short = (symptom[:40] + '..') if len(symptom) > 40 else symptom

            content += f"| [{title}](#{link}) | {category} | {symptom_short} | {severity} | {status} | {n_pass} | {n_warn} | {n_fail} |\n"

    content += "\n---\n\n"

    # --- Append Detailed Sections ---
    for group_name, checks in all_groups:
        content += f"## {group_name}\n\n"
        for title, result in checks:
             content += result

    with open(path, 'w') as f:
        f.write(content)

    print(f"✅ Generated validation report: {path}")
    return len(validation.issues)




# ==============================================================================
# Main
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(description="Fabric Report Generator")
    parser.add_argument("--topology", required=True, help="Path to fabric_topology.json")
    parser.add_argument("--validation", required=True, help="Path to fabric_validation.json")
    parser.add_argument("--output-dir", required=True, help="Output directory for reports")
    args = parser.parse_args()

    print(f"Loading topology from {args.topology}...")
    with open(args.topology, 'r') as f:
        topo_data = json.load(f)

    print(f"Loading validation from {args.validation}...")
    try:
        with open(args.validation, 'r') as f:
            val_data = json.load(f)
    except FileNotFoundError:
        print("Validation report not found, using empty.")
        val_data = {}

    model = FabricModel(topo_data)
    validation = ValidationData(val_data)

    # Load host_exceptions from fabric_rules.yaml
    # Priority: config/fabric_rules.yaml (source) > output_dir/fabric_rules.yaml (generated)
    host_exceptions = []

    # Try config directory first (preserves manual edits)
    abs_output = os.path.abspath(args.output_dir)
    config_rules_path = os.path.join(abs_output, '../../config/fabric_rules.yaml')
    config_rules_path = os.path.abspath(config_rules_path)

    rules_path = config_rules_path if os.path.exists(config_rules_path) else os.path.join(args.output_dir, 'fabric_rules.yaml')

    graph_rules = {}
    rules = {}
    if os.path.exists(rules_path):
        try:
            import yaml
            with open(rules_path, 'r') as f:
                rules = yaml.safe_load(f) or {}
                exceptions = rules.get('validation_rules', {}).get('host_exceptions', [])
                graph_rules = rules.get('validation_rules', {}).get('graph', {})
                # Support both list and dict formats
                if isinstance(exceptions, list):
                    host_exceptions = exceptions
                elif isinstance(exceptions, dict):
                    host_exceptions = list(exceptions.keys())
                print(f"Loaded {len(host_exceptions)} host exceptions from {rules_path}: {host_exceptions}")
                print(f"Loaded Topology graph rules: {graph_rules}")
        except Exception as e:
            print(f"Warning: Could not load host_exceptions from fabric_rules.yaml: {e}")

    print("Generating CSV Exports...")
    generate_csv_exports(model, validation, args.output_dir, host_exceptions=host_exceptions)
    generate_health_score_csv(model, validation, args.output_dir, host_exceptions=host_exceptions)
    generate_connections_csv(model, args.output_dir)

    print("Generating Topology Reports...")
    rules_path = os.path.join(os.path.dirname(args.topology), "fabric_rules.yaml")
    generate_fabric_topology_report(model, args.output_dir, rules_path=rules_path, rules=rules)


    print("Generating Discovery Report...")
    generate_discovery_report(model, validation, args.output_dir)

    print("Generating Validation Report...")
    generate_validation_report(model, validation, args.output_dir)

    print(f"Reports generated in {args.output_dir}")

if __name__ == "__main__":
    main()
