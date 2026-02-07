#!/usr/bin/env python3
"""
Fabric Report Generator
Generates comprehensive Markdown, CSV, and DOT reports from discovered fabric topology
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
        self.pfc_checks = data.get('pfc_checks', [])
        self.cross_layer_checks = data.get('cross_layer_checks', [])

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
# Report Generators
# ==============================================================================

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

def generate_fabric_topology_report(model, output_dir):
    """Generate the comprehensive fabric_topology.md report."""
    path = os.path.join(output_dir, "fabric_topology.md")

    tiers = model.tiers

    # Identify Rails
    rails = set()
    for d in model.devices:
        match = re.search(r'(Rail\d+)', d)
        if match: rails.add(match.group(1))
    rails_sorted = sorted(list(rails))

    content = "# Fabric Topology Details\n\n"
    content += "**Generated**: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "\n\n"

    # --- 0. Topology Overview (Moved to Top) ---
    content += "## Topology Overview\n\n"
    content += "- **Rail**\n"
    content += "  - 2 rails; each rail has 2 leafs and 2 spines.\n"
    content += "- **Leaf**\n"
    content += "  - Each leaf connects to both spines in its rail.\n"
    content += "  - Leaf L1 uses spine ports 1–4 (2 links per port).\n"
    content += "  - Leaf L2 uses spine ports 8–12 (2 links per port).\n"
    content += "- **Spine**\n"
    content += "  - Each spine connects to its superspine on 9 superspine ports (per rail).\n"
    content += "  - Uses spine ports 33–41 for uplinks.\n"
    content += "- **SuperSpine**\n"
    content += "  - SSP1 carries Rail1 on ports 1–9 and Rail2 on 15–23.\n"
    content += "  - SSP2 mirrors this for the second spine of each rail.\n"
    content += "- **Host**\n"
    content += "  - Each host has 4 links per rail.\n"
    content += "  - Consistent mapping of server index → leaf ports on both rails (ports 1–8 for servers 1–4, ports 9–10 additionally for server5 on L2).\n\n"

    # --- 1. Devices and roles ---
    content += "## Devices and roles\n\n"
    content += "| Type | Name |\n"
    content += "| --- | --- |\n"
    content += f"| Rail | {', '.join(rails_sorted)} |\n"
    content += f"| Leaf | {condense_hostnames(tiers['leaf'])} |\n"
    content += f"| Spine | {condense_hostnames(tiers['spine'])} |\n"
    content += f"| SuperSpine | {condense_hostnames(tiers['superspine'])} |\n"
    content += f"| Host | {condense_hostnames(tiers['host'])} |\n"

    # --- 2. Leaf-Spine Links ---
    content += "## Leaf–spine links per rail\n\n"
    content += "### Per-rail summary\n\n"
    content += "| Rail | Leaf | Spine | Links | Leaf host-ports used | Spine ports used | Pattern description |\n"
    content += "| --- | --- | --- | --- | --- | --- | --- |\n"

    ls_links = defaultdict(lambda: {'count':0, 'l_ports':[], 's_ports':[]})
    for l in model.links:
        src, dst = l['source'], l['target']
        # Resolve Roles
        s_data = model.devices.get(src, {})
        d_data = model.devices.get(dst, {})
        s_role, d_role = s_data.get('role'), d_data.get('role')

        if s_role == 'leaf' and d_role == 'spine':
            ls_links[(src, dst)]['count'] += 1
            ls_links[(src, dst)]['l_ports'].append(l['source_port'])
            ls_links[(src, dst)]['s_ports'].append(l['target_port'])
        elif s_role == 'spine' and d_role == 'leaf':
            ls_links[(dst, src)]['count'] += 1
            ls_links[(dst, src)]['l_ports'].append(l['target_port'])
            ls_links[(dst, src)]['s_ports'].append(l['source_port'])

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

        pat = f"{links_per} links per spine port {mn}–{mx}"
        content += f"| {rail} | {leaf} | {spine} | {data['count']} | {l_rng} (dup) | {s_rng} (dup) | {pat} |\n"

    content += "\n"
    content += "### Totals\n\n"
    content += "| Rail | Total leaf–spine links |\n"
    content += "| --- | --- |\n"
    gt = 0
    for r, c in sorted(rail_ls_totals.items()):
        content += f"| {r} | {c} |\n"
        gt += c
    content += f"| All | {gt} |\n"

    # --- 3. Spine-SuperSpine Links ---
    content += "## Spine–superspine links\n\n"
    content += "### Per-spine summary\n\n"
    content += "| Spine | SuperSpine | Links | Spine ports used (dup) | SuperSpine ports used (dup) | Rail |\n"
    content += "| --- | --- | --- | --- | --- | --- |\n"

    ss_links = defaultdict(lambda: {'count':0, 's_ports':[], 'ss_ports':[]})
    for l in model.links:
        src, dst = l['source'], l['target']
        s_data = model.devices.get(src, {})
        d_data = model.devices.get(dst, {})
        s_role, d_role = s_data.get('role'), d_data.get('role')

        if s_role == 'spine' and d_role == 'superspine':
            ss_links[(src, dst)]['count'] += 1
            ss_links[(src, dst)]['s_ports'].append(l['source_port'])
            ss_links[(src, dst)]['ss_ports'].append(l['target_port'])
        elif s_role == 'superspine' and d_role == 'spine':
            ss_links[(dst, src)]['count'] += 1
            ss_links[(dst, src)]['s_ports'].append(l['target_port'])
            ss_links[(dst, src)]['ss_ports'].append(l['source_port'])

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
    content += "### Superspine port allocation\n\n"
    content += "| SuperSpine | Rail | Port range used | Source spines |\n"
    content += "| --- | --- | --- | --- |\n"

    for ssp in sorted(ssp_alloc.keys()):
        for rail in sorted(ssp_alloc[ssp].keys()):
            rng = condense_ranges(ssp_alloc[ssp][rail])
            srcs = ", ".join(sorted(ssp_sources[ssp][rail]))
            content += f"| {ssp} | {rail} | {rng} | {srcs} |\n"

    content += "\n"
    content += "### Totals\n\n"
    content += "| Rail | Total spine–superspine links |\n"
    content += "| --- | --- |\n"
    gt_ss = 0
    for r, c in sorted(rail_ss_totals.items()):
        content += f"| {r} | {c} |\n"
        gt_ss += c
    content += f"| All | {gt_ss} |\n"

    # --- 5. Leaf-Host Links ---
    content += "## Leaf–host links\n\n"
    content += "### Per-leaf summary\n\n"
    content += "| Leaf | Hosts covered | Leaf ports used | Links | Rail |\n"
    content += "| --- | --- | --- | --- | --- |\n"

    lh_links = defaultdict(lambda: {'count':0, 'l_ports':[], 'hosts':[]})
    for l in model.links:
        src, dst = l['source'], l['target']
        s_data = model.devices.get(src, {})
        d_data = model.devices.get(dst, {})
        s_role, d_role = s_data.get('role'), d_data.get('role')

        if s_role == 'leaf' and d_role == 'host':
            lh_links[src]['count'] += 1
            lh_links[src]['l_ports'].append(l['source_port'])
            lh_links[src]['hosts'].append(dst)
        elif s_role == 'host' and d_role == 'leaf':
            lh_links[dst]['count'] += 1
            lh_links[dst]['l_ports'].append(l['target_port'])
            lh_links[dst]['hosts'].append(src)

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
    content += "### Per-host pattern (logical)\n\n"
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
    content += "| Rail | Total leaf–host links |\n"
    content += "| --- | --- |\n"
    gt_lh = 0
    for r, c in sorted(rail_lh_totals.items()):
        content += f"| {r} | {c} |\n"
        gt_lh += c
    content += f"| All | {gt_lh} |\n"

    with open(path, 'w') as f:
        f.write(content)

def generate_dot_topology(model, output_dir, ignored_hosts=None, graph_rules=None):
    """
    Generate Graphviz DOT file for topology visualization.

    Args:
        model: FabricModel instance containing devices and links
        output_dir: Directory where the DOT file will be saved
        ignored_hosts: List of hostnames to exclude from the topology
        graph_rules: Dictionary of graph settings from fabric_rules.yaml
    """
    dot_path = os.path.join(output_dir, "fabric_topology.dot")

    if ignored_hosts is None: ignored_hosts = []
    if graph_rules is None: graph_rules = {}

    # Graph settings
    show_stats = graph_rules.get('show_port_stats', True)
    show_ips = graph_rules.get('show_ip_addresses', True)
    show_ignored = graph_rules.get('show_ignored', False)
    show_labels = graph_rules.get('show_link_labels', True)

    # If show_ignored is True, we do NOT exclude the ignored hosts
    if show_ignored:
        ignored_hosts = []

    with open(dot_path, 'w') as f:
        f.write("digraph fabric {\n")
        f.write("  rankdir=TB;\n")
        f.write("  dpi=300;\n")
        f.write("  ranksep=3.0;\n")
        f.write("  nodesep=1.0;\n")
        f.write("  label=\"Topology Diagram\";\n")
        f.write("  labelloc=\"t\";\n")
        f.write("  labeljust=\"c\";\n")
        f.write("  fontsize=28;\n")
        f.write("  fontname=\"Arial\";\n")
        f.write("  bgcolor=\"white\";\n")
        f.write("  node [shape=box, style=\"filled,rounded\", fontname=\"Arial\", fontsize=9, fixedsize=true, width=1.2, height=0.5, margin=\"0.1,0.05\"];\n")
        f.write("  edge [fontname=\"Arial\", fontsize=8, color=\"#444444\", penwidth=0.8];\n")
        f.write("  compound=true;\n")
        f.write("  splines=line;\n")

        # Role hierarchy for direction normalization
        role_rank = {'superspine': 0, 'spine': 1, 'leaf': 2, 'switch': 2, 'host': 3}

        def shorten(name):
            if "smci355" in name.lower():
                match = re.search(r'g\d+-\d+', name)
                if match: return match.group(0)
            return name

        # Group devices into clusters
        rails = defaultdict(list)
        host_groups = defaultdict(list)
        others = defaultdict(list)
        standalone_nodes = []  # For management/control nodes

        # First pass: identify rails and non-host devices
        for node, data in model.devices.items():
            role = data.get('role', 'unknown')
            if node in ignored_hosts: continue # Skip ignored nodes

            # Identify Rail grouping
            rail_match = re.search(r'Rail(\d+)', node, re.I)

            if rail_match:
                rails[f"RAIL-{rail_match.group(1)}"].append(node)
            elif role == 'host':
                continue  # Handle hosts in second pass
            elif role == 'unknown':
                # Management nodes typically connect to all switches
                link_count = sum(1 for l in model.links if l['source'] == node or l['target'] == node)
                switch_count = len([n for n, d in model.devices.items() if d['role'] in ['spine', 'leaf', 'superspine']])
                if link_count >= switch_count * 0.8:  # Connected to most switches
                    standalone_nodes.append(node)
                    continue

            others[role].append(node)

        # Second pass: group hosts based on topology (leaf connections)
        # This is generic and works for any fabric layout
        for node, data in model.devices.items():
            if data['role'] != 'host':
                continue

            # Find which leaf switches this host connects to
            connected_leafs = set()
            for link in model.links:
                if link['source'] == node or link['target'] == node:
                    other = link['target'] if link['source'] == node else link['source']
                    other_role = model.devices.get(other, {}).get('role', '')
                    if other_role == 'leaf':
                        connected_leafs.add(other)

            # Extract leaf identifier patterns (L1, L2, L3, etc.)
            group_assignment = None
            leaf_nums = set()
            for leaf in connected_leafs:
                # Look for patterns like -L1, -L2, _L1, _L2, etc.
                leaf_match = re.search(r'[-_]L(\d+)', leaf, re.I)
                if leaf_match:
                    leaf_nums.add(leaf_match.group(1))

            # Assign to group based on primary leaf connection
            if leaf_nums:
                # Use the first (numerically lowest) leaf number
                primary_leaf = sorted(leaf_nums)[0]
                group_assignment = f"SU-{primary_leaf}"
            else:
                # Fallback: try to extract group from hostname
                su_match = re.search(r'su[-_]?(\d+)', node, re.I)
                group_match = re.search(r'g(\d+)', node, re.I)

                if su_match:
                    group_assignment = f"SU-{su_match.group(1)}"
                elif group_match:
                    group_assignment = "Hosts"
                else:
                    group_assignment = "Hosts"

            host_groups[group_assignment].append(node)

        # Draw SSPs at the top, centered
        if 'superspine' in others:
            ssp_nodes = sorted(others['superspine'])

            # Add invisible spacer nodes to center the SSPs
            f.write('  invisible_left [style=invis, width=0, height=0, label=""];\n')
            f.write('  invisible_right [style=invis, width=0, height=0, label=""];\n')

            # Create rank with spacers for centering
            f.write("  { rank=same; ")
            f.write('invisible_left; ')
            for node in ssp_nodes:
                f.write(f'"{node}"; ')
            f.write('invisible_right; ')
            f.write("}\n")

            # Define SSP node styling - Medium Orchid for Superspines
            for node in ssp_nodes:
                ip = model.devices[node].get('mgmt_ip', '')
                if show_ips and ip:
                     label_text = f"{node}\\n{ip}"
                else:
                     label_text = node
                # Medium Orchid Border
                f.write(f'  "{node}" [fillcolor="#d8bfd8", color="#ba55d3", penwidth=2.0, label="{label_text}"];\n')

            # Add invisible edges for ordering: spacer -> SSPs -> spacer
            f.write(f'  invisible_left -> "{ssp_nodes[0]}" [style=invis];\n')
            if len(ssp_nodes) > 1:
                for i in range(len(ssp_nodes) - 1):
                    f.write(f'  "{ssp_nodes[i]}" -> "{ssp_nodes[i+1]}" [style=invis];\n')
            f.write(f'  "{ssp_nodes[-1]}" -> invisible_right [style=invis];\n')

        # Draw Rails with improved internal structure
        for rail_name in sorted(rails.keys()):
            nodes = sorted(rails[rail_name])
            # Grey tones for all Rails
            bg_color = "#f5f5f5"
            border_color = "#9e9e9e"
            f.write(f'  subgraph "cluster_{rail_name}" {{\n')
            f.write(f'    label="{rail_name}";\n')
            f.write(f'    labelloc="t";\n')  # Position label at top
            f.write(f'    labeljust="l";\n')
            f.write(f'    fontsize=18;\n')
            f.write(f'    fontname="Arial Bold";\n')
            f.write(f'    style="filled,rounded";\n')
            f.write(f'    color="{border_color}";\n')
            f.write(f'    fillcolor="{bg_color}";\n')
            f.write(f'    penwidth=2.0;\n')
            f.write(f'    margin=25;\n')

            # Separate spines and leafs for proper vertical ordering
            spines = sorted([n for n in nodes if model.devices[n]['role'] == 'spine'])
            leafs = sorted([n for n in nodes if model.devices[n]['role'] == 'leaf'])

            # Define nodes with role-based colors
            for node in nodes:
                role = model.devices[node].get('role', 'unknown')
                if role == 'spine':
                    # Violet for Spines
                    fill_color = "#d1c4e9"
                    border_color = "#7c4dff"
                elif role == 'leaf':
                    # Indigo A200 for Leafs
                    fill_color = "#c5cae9"
                    border_color = "#536dfe"
                else:
                    fill_color = "#ffffff"
                    border_color = "#999999"

                ip = model.devices[node].get('mgmt_ip', '')
                if show_ips and ip:
                     label_text = f"{node}\\n{ip}"
                else:
                     label_text = node
                f.write(f'    "{node}" [fillcolor="{fill_color}", color="{border_color}", penwidth=1.5, label="{label_text}"];\n')

            # Force spine rank
            if spines:
                f.write("    { rank=same; ")
                for n in spines: f.write(f'"{n}"; ')
                f.write("}\n")
                # Invisible edges for left-to-right ordering
                if len(spines) > 1:
                    for i in range(len(spines) - 1):
                        f.write(f'    "{spines[i]}" -> "{spines[i+1]}" [style=invis];\n')

            # Force leaf rank
            if leafs:
                f.write("    { rank=same; ")
                for n in leafs: f.write(f'"{n}"; ')
                f.write("}\n")
                # Invisible edges for left-to-right ordering
                if len(leafs) > 1:
                    for i in range(len(leafs) - 1):
                        f.write(f'    "{leafs[i]}" -> "{leafs[i+1]}" [style=invis];\n')

            f.write('  }\n')

        # Draw host groups (SUs) with improved internal structure
        for group_name in sorted(host_groups.keys()):
            nodes = sorted(host_groups[group_name])
            # Grey tones for all SUs
            bg_color = "#fafafa"
            border_color = "#bdbdbd"
            f.write(f'  subgraph "cluster_{group_name}" {{\n')
            f.write(f'    label="{group_name}";\n')
            f.write(f'    labelloc="t";\n')  # Position label at top
            f.write(f'    labeljust="l";\n')
            f.write(f'    fontsize=18;\n')
            f.write(f'    fontname="Arial Bold";\n')
            f.write(f'    style="filled,rounded";\n')
            f.write(f'    color="{border_color}";\n')
            f.write(f'    fillcolor="{bg_color}";\n')
            f.write(f'    penwidth=2.0;\n')
            f.write(f'    margin=25;\n')

            # Define host nodes - Teal (#00C2DE) for Hosts
            for node in nodes:
                ip = model.devices[node].get('mgmt_ip', '')
                if show_ips and ip:
                     label_text = f"{shorten(node)}\\n{ip}"
                else:
                     label_text = shorten(node)
                f.write(f'    "{node}" [fillcolor="#b2ebf2", color="#00c2de", penwidth=1.2, fontsize=8, label="{label_text}"];\n')

            # Force all hosts on same rank
            f.write("    { rank=same; ")
            for n in nodes: f.write(f'"{n}"; ')
            f.write("}\n")
            f.write('  }\n')


        # Draw standalone nodes (e.g., management/control nodes)
        if standalone_nodes:
            # Add invisible spacers for centering
            f.write('  invisible_center_left [style=invis, width=0, height=0, label=""];\n')
            f.write('  invisible_center_right [style=invis, width=0, height=0, label=""];\n')

            f.write("  { rank=same; ")
            f.write('invisible_center_left; ')
            for node in sorted(standalone_nodes):
                f.write(f'"{node}"; ')
            f.write('invisible_center_right; ')
            f.write("}\n")

            # Define node styling - yellow/gold for management nodes
            for node in sorted(standalone_nodes):
                ip = model.devices[node].get('mgmt_ip', '')
                if show_ips and ip:
                     label_text = f"{shorten(node)}\\n{ip}"
                else:
                     label_text = shorten(node)
                f.write(f'  "{node}" [fillcolor="#fff3cd", color="#ffc107", penwidth=1.5, fontsize=9, label="{label_text}"];\n')

            # Add invisible edges for centering
            first_node = sorted(standalone_nodes)[0]
            last_node = sorted(standalone_nodes)[-1]
            f.write(f'  invisible_center_left -> "{first_node}" [style=invis];\n')
            if len(standalone_nodes) > 1:
                cnodes = sorted(standalone_nodes)
                for i in range(len(cnodes) - 1):
                    f.write(f'  "{cnodes[i]}" -> "{cnodes[i+1]}" [style=invis];\n')
            f.write(f'  "{last_node}" -> invisible_center_right [style=invis];\n')

        # Group links by (src, dst) pair to merge edges
        edge_groups = defaultdict(list)
        for l in model.links:
            src, dst = l['source'], l['target']

            # Skip edges involving ignored nodes
            if src in ignored_hosts or dst in ignored_hosts: continue

            role1 = model.devices.get(src, {}).get('role', 'unknown')
            role2 = model.devices.get(dst, {}).get('role', 'unknown')

            # Canonicalize direction based on rank
            r1, r2 = role_rank.get(role1, 99), role_rank.get(role2, 99)
            if r1 > r2: src, dst = dst, src

            edge_groups[(src, dst)].append(l)

        for (src, dst), links in edge_groups.items():
            combined_labels = []
            has_critical = False
            src_role = model.devices.get(src, {}).get('role', 'unknown')
            dst_role = model.devices.get(dst, {}).get('role', 'unknown')

            for l in links:
                # Extract Stats
                details = l.get('details', {})
                stats = details.get('Switch Statistics', {})
                port_info = details.get('Switch Port', {})

                # Determine Interface, Device, Alias
                iface = port_info.get('Interface', 'Unknown')
                dev = port_info.get('Device', 'Unknown')

                if iface == 'Unknown':
                     iface = l['source_port']
                     dev = l['source']

                rx_drp = stats.get('RX_DRP', '0')
                rx_ok = stats.get('RX_OK', '0')
                tx_drp = stats.get('TX_DRP', '0')
                tx_ok = stats.get('TX_OK', '0')

                # Single line format as requested: "1 line per link"
                # Compact format: Dev:Intf D:R0/T0 OK:R100/T100 ?
                # Or keep full keys: RxD:..
                # Let's try: Dev:Intf RxD:.. RxO:.. TxD:.. TxO:..

                if show_stats:
                    line = f"{dev}:{iface} RxD:{rx_drp} RxO:{rx_ok} TxD:{tx_drp} TxO:{tx_ok}"
                else:
                     line = f"{dev}:{iface}"
                combined_labels.append(line)

                # Check Health
                if l.get('status', '').lower() != 'up': has_critical = True
                if int(rx_drp) > 0 or int(tx_drp) > 0: has_critical = True

            # Construct Aggregate Label
            # Use \l for left alignment
            if show_labels:
                joined = "\\l".join(combined_labels)
                label_attr = f'label="{joined}\\l", '
            else:
                label_attr = ""

            color = "#dd0000" if has_critical else "#666666"
            style = "dashed" if src_role in ['unknown', 'external'] or dst_role in ['unknown', 'external'] else "solid"

            # Draw SINGLE edge per group
            f.write(f'  "{src}" -> "{dst}" [{label_attr}color="{color}", style="{style}", dir="both", arrowhead="normal", arrowtail="normal", arrowsize=0.5, penwidth=0.8, fontcolor="#444444", labelfloat=false, labeldistance=0, fontsize=6];\n')

        f.write("}\n")

    return dot_path

def generate_discovery_report(model, validation, output_dir):
    """Generate fabric_summary.md (Executive Summary)."""
    path = os.path.join(output_dir, "fabric_summary.md")
    summary = model.summary
    leaf_rail_map = model.rail_map
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    counts = Counter([d['role'] for d in model.devices.values()])

    # Top port errors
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

    # Sort all errors (no top-10 limit)
    all_switch_errors = sorted(switch_errors, key=lambda x: x['total'], reverse=True)
    all_host_errors = sorted(host_errors, key=lambda x: x['total'], reverse=True)

    # Calculate adjacency (logic from connection_breakdown.py)
    adj = defaultdict(lambda: defaultdict(int))
    total_conns = defaultdict(int)
    for l in model.links:
        src, dst = l['source'], l['target']
        adj[src][dst] += 1
        adj[dst][src] += 1
        total_conns[src] += 1
        total_conns[dst] += 1

    # Sorting for Matrices
    role_priority = {'superspine': 0, 'spine': 1, 'leaf': 2, 'host': 3}
    def get_sort_key(dev_name):
        role = model.devices.get(dev_name, {}).get('role', 'unknown')
        if role == 'unknown':
            short = dev_name.split('.')[0]
            role = model.devices.get(short, {}).get('role', 'unknown')
        return (role_priority.get(role, 99), dev_name)

    sorted_devices = sorted(adj.keys(), key=get_sort_key)

    # Segregate devices for Matrices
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

    # Calculate total unique rail groups from device names (Rail1, Rail2, etc.)
    rail_groups = set()
    for device_name in model.devices.keys():
        # Extract rail prefix from device names like "Rail1-L1", "Rail2-S1", etc.
        if '-' in device_name:
            prefix = device_name.split('-')[0]
            if prefix.startswith('Rail'):
                rail_groups.add(prefix)
    total_rails = len(rail_groups) if rail_groups else 0


    # ------------------------------------------
    # Executive Summary
    # ------------------------------------------
    content = f"""# Fabric Discovery Report

**Generated**: {timestamp}

---

## Executive Summary

### Overall Health

- ✅ **{summary.get('healthy_links', 0)}** healthy links ({summary.get('healthy_percentage', 0):.1f}%)
- ⚠️ **{summary.get('warnings', 0)}** warnings ({summary.get('warning_percentage', 0):.1f}%)
- ❌ **{summary.get('critical', 0)}** critical issues ({summary.get('critical_percentage', 0):.1f}%)
- **Architecture**: {summary.get('topology_type', 'Unknown')}

### Key Statistics

- **Total Devices**: {len(model.devices)} ({counts['leaf']} Leaf | {counts['spine']} Spine | {counts['superspine']} SSP | {counts['host']} Host)
- **Total Links**: {len(model.links)}
- **Total Rails**: {total_rails}
- **Port Errors**: {len(model.port_errors)}
- **Speed Mismatches**: {len(summary.get('speed_mismatches', []))}

"""

    # ------------------------------------------
    # Critical Issues
    # ------------------------------------------
    issues = summary.get('issues', [])
    content += "---\n\n"
    content += f"## Critical Issues ({len(issues)})\n\n"
    content += "| # | Issue | Severity |\n"
    content += "| --- | ----- | -------- |\n"
    for i, issue in enumerate(issues, 1):
        severity = "🔴 Critical" if "❌" in issue else "🟡 Warning"
        content += f"| {i} | {issue} | {severity} |\n"

    # ------------------------------------------
    # Fabric Topology Matrices
    # ------------------------------------------
    content += "---\n\n"
    content += "## Fabric Topology Overview\n\n"

    # Switch to Switch
    content += "### Switch to Switch Connection Matrix\n\n"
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

    # Host to Leaf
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

    # ------------------------------------------
    # Configuration Audits
    # ------------------------------------------
    content += "---\n\n"
    content += "## Configuration Audits\n\n"

    # Rail Balance
    content += "### Rail Balance (Hosts per Leaf per Rail)\n\n"
    content += "| Leaf | Rail 0 | Rail 1 | Rail 2 | Rail 3 | Status |\n"
    content += "| -----| ------ | ------ | ------ | ------ | ------ |\n"

    if leaf_rail_map:
        for leaf in sorted(leaf_rail_map.keys()):
            # Handle potential string vs int keys in JSON
            # We normalize to string for lookup
            raw_rails = leaf_rail_map[leaf]
            rails = {str(k): v for k, v in raw_rails.items()}

            r0, r1, r2, r3 = rails.get('0', 0), rails.get('1', 0), rails.get('2', 0), rails.get('3', 0)
            # Try int lookup fallback if dict actually had ints?
            if r0==0 and r1==0 and 0 in raw_rails:
                 r0 = raw_rails[0]

            vals = [v for v in [r0, r1, r2, r3] if v > 0]
            status = "✅ Balanced"
            if vals and (max(vals) - min(vals) > 1):
                 status = "⚠️ Imbalanced"
            content += f"| {leaf} | {r0} | {r1} | {r2} | {r3} | {status} |\n"
    else:
        content += "\n*No rail alignment data available.*\n"
    content += "\n"

    # RDMA Consistency
    content += "### RDMA Mapping Consistency\n\n"
    content += "| Interface | RDMA Device | Status |\n"
    content += "| --------- | ----------- | ------ |\n"
    rdma_map = summary.get('rdma_mapping', {})
    for iface in sorted(rdma_map.keys()):
        rdmas = rdma_map[iface]
        rdma_str = ", ".join(sorted(rdmas))
        status = "✅ Consistent" if len(rdmas) == 1 else "⚠️ Inconsistent"
        content += f"| {iface} | {rdma_str} | {status} |\n"

    # ------------------------------------------
    # Port Error Details
    # ------------------------------------------
    content += "---\n\n"
    content += "## Port Error Details\n\n"

    # Switch Errors
    content += "### Switch Port Error Details\n\n"
    content += "| Device | Port | RX_ERR | TX_ERR | RX_DRP | TX_DRP | Total |\n"
    content += "| ------ | ---- | ------ | ------ | ------ | ------ | ----- |\n"
    for err in all_switch_errors:
        content += f"| {err['device']} | {err['port']} | {err['rx_err']} | {err['tx_err']} | {err['rx_drp']} | {err['tx_drp']} | **{err['total']}** |\n"
    content += "\n"

    # Host Errors
    content += "### Host Port Error Details\n\n"
    content += "| Device | Port | RSFEC Uncorr | Rx Bad | Tx Bad | Total |\n"
    content += "| ------ | ---- | ------------ | ------ | ------ | ----- |\n"
    for err in all_host_errors:
        content += f"| {err['device']} | {err['port']} | {err.get('fec_uncorr', 0)} | {err.get('rx_bad', 0)} | {err.get('tx_bad', 0)} | **{err['total']}** |\n"
    content += "\n"

    # ------------------------------------------
    # Connection Details (Full List)
    # ------------------------------------------
    content += "---\n\n"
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

    with open(path, 'w') as f:
        f.write(content)


def generate_validation_report(model, validation, output_dir):
    path = os.path.join(output_dir, "fabric_validation.md")
    content = f"# Fabric Validation & Recommendations\n\n"
    content += f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"

    # ------------------------------------------
    # Executive Summary
    # ------------------------------------------
    content += "---\n\n"
    content += "## Executive Summary\n\n"

    # Workload Context
    transport = getattr(validation.spec, 'transport_mode', 'roce').upper()
    workload = getattr(validation.spec, 'workload', 'training').capitalize()
    content += f"**Fabric Context**: {transport} Transport | {workload} Workload\n\n"

    # Load rules for dynamic text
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
    speed_label = str(global_rules.get('switch_speed', global_rules.get('speed', 'Unknown')))

    # Validation Checks Summary
    content += "### Validation Checks Summary\n\n"

    # --- Detailed Validation Grid Logic ---

    # Helpers for Counting
    def count_status(checks, key="status"):
        p = sum(1 for c in checks if "✅" in str(c.get(key, '')))
        w = sum(1 for c in checks if "⚠️" in str(c.get(key, '')))
        f = sum(1 for c in checks if "❌" in str(c.get(key, '')))
        return p, w, f

    def get_row_status(p, w, f):
        if f > 0: return "❌ FAIL"
        if w > 0: return "⚠️ WARN"
        if p > 0: return "✅ PASS"
        return "⚠️ SKIP" # No data

    def fmt_lnk(dev, phys, log):
        if not phys or phys == 'N/A' or phys == 'Unknown':
            return f"**{dev}**:{log}"
        return f"**{dev}**:{log} ({phys})"
    total_links = len(model.links)

    # Recalculate Link State Statistics by iterating over ALL links
    c_state_pass = 0
    c_state_warn = 0
    c_state_fail = 0

    for l in model.links:
        status = str(l.get('status', 'Unknown')).lower()
        if status in ['up', 'active', 'connected', 'good']:
            c_state_pass += 1
        elif status == 'unknown':
             c_state_warn += 1
        else:
             c_state_fail += 1

    c_state = [c_state_pass, c_state_warn, c_state_fail]
    total_up = c_state_pass

    total_not_up = c_state_warn + c_state_fail

    # Initialize counters with appropriate populations
    # Gated checks (Operational only) now use total_up for PASS and total_not_up for WARN (Data Unavailable)
    # UNLESS data is available (Temperature, Lane, DOM)
    c_fec = [total_up, total_not_up, 0]
    c_ber = [total_up, total_not_up, 0]
    c_temp = [total_links, 0, 0] # Non-gated: Data available on down links

    # Non-gated checks (Physical/Module health or Signal Path) use total_links base
    c_lane = [total_links, 0, 0]
    c_dom = [total_links, 0, 0]

    phy_checks = getattr(validation, 'phy_checks', [])
    for c in phy_checks:
        issue_text = str(c.get('issues', [])).lower()
        if "fec" in issue_text:
            c_fec[0] -= 1; c_fec[2] += 1
        if "symbol" in issue_text or "crc" in issue_text:
            c_ber[0] -= 1; c_ber[2] += 1
        if "lane" in issue_text:
             c_lane[0] -= 1; c_lane[2] += 1
        if "bias" in issue_text or "voltage" in issue_text or ("power" in issue_text and "lane" not in issue_text):
             c_dom[0] -= 1; c_dom[2] += 1
        if "temp" in issue_text:
             c_temp[0] -= 1; c_temp[1] += 1

    # Speed Mismatches (Gated logic: Pass on UP, Warn on DOWN)
    all_raw_issues = validation.issues
    speed_phy = [c for c in phy_checks if "speed" in str(c.get('issues', [])).lower()]
    speed_fail = len(speed_phy)
    c_speed = [total_up - speed_fail, total_not_up, speed_fail]

    # Define swap_issues and config_issues (Restored)
    swap_issues = [i for i in all_raw_issues if isinstance(i, dict) and i.get('connection_type') == 'Cable Swap']
    # config_issues logic (if needed elsewhere)
    config_issues = [i for i in all_raw_issues if isinstance(i, dict) and (("Mismatch" in str(i.get('diagnosis',''))) or ("Inconsistent" in str(i.get('diagnosis','')))) and i.get('connection_type') != 'Cable Swap']

    # 2. Connectivity
    # Missing Cables (Gated: Only fail if physically absent)
    gap_issues = [i for i in all_raw_issues if isinstance(i, dict) and i.get('connection_type') in ['Missing Link', 'Leaf-Spine', 'Spine-SuperSpine']]
    xcvr_fail_issues = [i for i in gap_issues if "Missing Cable" in str(i.get('diagnosis',''))]
    conn_warn_issues = [i for i in gap_issues if "Bad Cable/Connection" in str(i.get('diagnosis',''))]

    xcvr_fail = len(xcvr_fail_issues)
    xcvr_warn = len(conn_warn_issues)
    exp_links = total_links + len(gap_issues)
    c_xcvr = [exp_links - xcvr_fail - xcvr_warn, xcvr_warn, xcvr_fail]

    # LLDP (Gated by link status for Fail vs Warn)
    lldp = getattr(validation, 'lldp_checks', [])
    # count_status returns (p, w, f). Since analyzer only appends issues, p=0.
    _, lldp_warn, lldp_fail = count_status(lldp)
    # Pass = Total UP links - Those that failed
    c_lldp = [total_up - lldp_fail, lldp_warn, lldp_fail]

    # 3. Routing
    # BGP
    bgp_checks = getattr(validation, 'bgp_checks', [])
    p_bgp, w_bgp, f_bgp = count_status(bgp_checks)
    # ECMP
    ecmp_checks = getattr(validation, 'ecmp_checks', [])
    p_ecmp, w_ecmp, f_ecmp = count_status(ecmp_checks)

    # 4. Capacity
    # Oversubscription
    cap_checks = getattr(validation, 'capacity_checks', [])
    p_cap, w_cap, f_cap = count_status(cap_checks)
    # PFC Deadlock
    # Mapping 'audit_congestion_management' which isn't fully implicated.
    # Using 'congestion_checks'.
    cong_checks = getattr(validation, 'congestion_checks', [])
    p_cong, w_cong, f_cong = count_status(cong_checks)

    # 5. Config
    # QoS/PFC
    qos_pass = 1 if len([1 for c in getattr(validation, 'qos_checks', []) if '❌' in str(c)]) == 0 else 0
    qos_fail = 1 - qos_pass # Simplified node-level summary
    # Or counting nodes?
    # Let's use the summary logic from earlier
    p_qos, w_qos, f_qos = count_status(getattr(validation, 'qos_checks', []))

    # MTU
    mtu_checks = getattr(validation, 'mtu_checks', [])
    mtu_fail = len(mtu_checks)
    c_mtu = [total_links - mtu_fail, 0, mtu_fail]

    # 6. System
    # Redundancy
    red_checks = getattr(validation, 'redundancy_checks', [])
    # Count total hosts for pass/fail ratio
    total_hosts = sum(1 for d in model.devices.values() if 'host' in d.get('role', '').lower())
    red_fail = len(red_checks)
    c_red = [total_hosts - red_fail, 0, red_fail]

    # Buffer
    buf_checks = getattr(validation, 'buffer_checks', [])
    buf_fail = len(buf_checks)
    # Buffers are per-port. Total ports ~ Links * 2.
    c_buf = [total_links * 2 - buf_fail, 0, buf_fail]


    # 7. Security / Perf
    # MAC Flapping
    mac_checks = getattr(validation, 'mac_checks', [])
    p_mac, w_mac, f_mac = count_status(mac_checks)

    # Congestion Signals
    # Uses congestion_checks from audit_congestion_management
    # Note: congestion_checks already populated by analyzer
    p_cong_sig, w_cong_sig, f_cong_sig = count_status(validation.congestion_checks)

    # --- Missing Logic Implementations ---

    # Cable Swap (Gated by link status for Fail vs Warn)
    # swap_issues is already filtered as a list of dicts above
    s_p, s_w, s_f = count_status(swap_issues, key="diagnosis")
    # Pass = Total UP links - those that failed
    c_swap = [total_up - s_f, s_w, s_f]

    # Architecture & Rail Topo
    rail_topo_checks = getattr(validation, 'rail_topo_checks', [])
    p_arch, w_arch, f_arch = count_status(rail_topo_checks)

    # Topology Consistency
    topo_checks = getattr(validation, 'topo_checks', [])
    # Filter out passing checks from the failure count
    topo_fails = [c for c in topo_checks if isinstance(c, dict) and 'FAIL' in c.get('status', 'FAIL')]
    # Also handle legacy string checks which are implicit fails
    topo_fails_str = [c for c in topo_checks if not isinstance(c, dict)]
    f_topo = len(topo_fails) + len(topo_fails_str)
    c_topo = [1 if f_topo == 0 else 0, 0, f_topo]

    # Rail Balance
    bal_checks = getattr(validation, 'balance_checks', [])
    p_bal, w_bal, f_bal = count_status(bal_checks)

    # IP Config (RDMA/BDF) & Leaf-Host IP
    ip_checks = getattr(validation, 'ip_checks', [])
    # ip_checks covers both usually or we split?
    # Current analyzer puts Leaf-Host IP into ip_checks?
    # Actually validation.py `validate_leaf_host_ip` appends to `ip_checks`.
    # `validate_node_identity` appends to `identity_checks`?
    # Let's verify `identity_checks`.
    ident_checks = getattr(validation, 'identity_checks', [])

    p_ip, w_ip, f_ip = count_status(ip_checks)
    p_ident, w_ident, f_ident = count_status(ident_checks)

    # DCQCN
    dcqcn_checks = getattr(validation, 'dcqcn_checks', [])
    p_dcqcn, w_dcqcn, f_dcqcn = count_status(dcqcn_checks)

    # PFC Config
    pfc_checks = getattr(validation, 'pfc_checks', [])
    p_pfc, w_pfc, f_pfc = count_status(pfc_checks)

    # Cross-Layer
    cross_checks = getattr(validation, 'cross_layer_checks', [])
    p_cross, w_cross, f_cross = count_status(cross_checks)

    # Helper to format row
    def r(cat, check, sym, sev, stats):
        st_text = get_row_status(*stats)
        return f"| {check} | {cat} | {sym} | {sev} | {st_text} | {stats[0]} | {stats[1]} | {stats[2]} |\n"

    # BUILD TABLE
    content += "| Check | Category | Symptom | Severity | Status | Pass | Warn | Fail |\n"
    content += "| --- | --- | --- | --- | --- | --- | --- | --- |\n"

    content += r("Physical", "[Link State](#link-state)", "Link Down or Unknown", "Critical", c_state)
    content += r("Physical", "[Link Speed](#link-speed)", "Negotiated speed < Capable", "Critical", c_speed)
    content += r("Physical", "[Link Integrity](#link-integrity)", "Uncorrectable Data Loss", "Critical", c_fec)
    content += r("Physical", "[Bit Error Rate](#bit-error-rate)", "Signal Health Quality Indications", "Warning", c_ber)
    content += r("Physical", "[Rx Lane Health](#rx-lane-health)", "Rx Power, Loss of Signal, CDR Lock", "Critical", c_lane)
    content += r("Physical", "[Tx Lane Health](#tx-lane-health)", "DOM Tx bias or voltage out of spec", "Warning", c_dom)
    content += r("Physical", "[Transceiver Temperature](#transceiver-temperature)", "Transceiver Temp > Threshold", "Warning", c_temp)

    content += r("Connectivity", "[Missing Cables](#missing-cables)", "Actual module count < Expected", "Critical", c_xcvr)
    content += r("Connectivity", "[Cable Swap](#cable-swap)", "Incorrect wiring detected", "Critical", c_swap)
    content += r("Connectivity", "[LLDP Mismatch](#lldp-mismatch)", "Neighbor identity/port mismatch", "Critical", c_lldp)

    content += r("Topology", "[Topology Architecture](#topology-architecture)", "Topology workload architecture mismatch", "Critical", [p_arch, w_arch, f_arch])
    content += r("Topology", "[Topology Consistency](#topology-consistency)", "Topology graph rules violation", "Warning", c_topo)
    content += r("Topology", "[Rail Balance](#rail-balance)", "Uneven host distribution", "Warning", [p_bal, w_bal, f_bal])

    content += r("Routing", "[BGP Sessions](#bgp-sessions)", "Idle or Missing BGP sessions", "Critical", [p_bgp, w_bgp, f_bgp])
    content += r("Routing", "[ECMP Path Asymmetry](#ecmp-path-asymmetry)", "Unequal path counts across leaves", "Warning", [p_ecmp, w_ecmp, f_ecmp])

    content += r("Capacity", "[Oversubscription](#oversubscription)", "Bandwidth ratio > 1:1 or Design Spec", "Warning", [p_cap, w_cap, f_cap])
    content += r("Capacity", "[PFC Deadlock Risk](#pfc-deadlock-risk)", "PFC pause frames > threshold", "Critical", [p_cong, w_cong, f_cong])

    content += r("Config", "[QoS Consistency](#qos-consistency)", "Mismatched QoS profiles across hosts", "Warning", [p_qos, w_qos, f_qos])
    content += r("Config", "[DCQCN Config](#dcqcn-config)", "Inconsistent Congestion Control", "Warning", [p_dcqcn, w_dcqcn, f_dcqcn])
    content += r("Config", "[PFC Config](#pfc-config)", "Inconsistent Flow Control", "Critical", [p_pfc, w_pfc, f_pfc])
    content += r("Config", "[Cross-Layer PFC](#cross-layer-pfc)", "Host-Switch PFC negotiation fail", "Critical", [p_cross, w_cross, f_cross])
    content += r("Config", "[MTU Mismatch](#mtu-mismatch)", "Frame drops due to MTU variance", "Critical", c_mtu)

    content += r("System", "[IP Configuration](#ip-configuration)", "Invalid RDMA/BDF/Netplan", "Critical", [p_ident, w_ident, f_ident])
    content += r("System", "[Leaf-Host IP Pattern](#leaf-host-ip-pattern)", "Subnet/Rack alignment mismatch", "Warning", [p_ip, w_ip, f_ip])
    content += r("System", "[Host Redundancy](#host-redundancy)", "Bond interface degraded / Non-LACP", "Critical", c_red)
    content += r("System", "[Buffer Exhaustion](#buffer-exhaustion)", "Queue drops or memory pressure", "Critical", c_buf)

    content += r("Security", "[MAC Flapping](#mac-flapping)", "Port security violations", "Critical", [p_mac, w_mac, f_mac])
    content += r("Performance", "[Congestion Signals](#congestion-signals)", "ECN marks or queue buildup", "Warning", [p_cong_sig, w_cong_sig, f_cong_sig])
    content += "\n"

    content += "### Fabric Efficiency\n\n"
    total_exp = sum(st['exp'] for st in validation.rail_stats.values())
    total_act = sum(st['act'] for st in validation.rail_stats.values())
    efficiency = (total_act / total_exp * 100) if total_exp > 0 else 0
    content += f"{efficiency:.1f}% ({total_act}/{total_exp} leaf-spine links active)\n\n"

    content += "## Topology Validation Summary\n\n"
    content += "| Check ID | Connection | Expected | Actual | Status | Details |\n"
    content += "| --- | --- | --- | --- | --- | --- |\n"
    for c in validation.checks:
        content += f"| {c['id']} | {c['conn']} | {c['exp']} | {c['act']} | {c['status']} | {c['details']} |\n"
    content += "\n"

    content += "### Rail Status Summary\n\n"
    content += "| Rail | Leaf-Spine Status | Spine-SS Status | Host Balance | Links (Act/Exp) |\n"
    content += "| --- | --- | --- | --- | --- |\n"
    for r in sorted(validation.rail_stats.keys()):
        st = validation.rail_stats[r]
        ls_icon = "✅" if st['ls_status'] else "❌"
        ss_icon = "✅" if st['ss_status'] else "⚠️"
        lh_icon = "✅" if st['lh_status'] else "⚠️"
        content += f"| {r} | {ls_icon} | {ss_icon} | {lh_icon} | {st['act']} / {st['exp']} |\n"
    content += "\n"

    # ------------------------------------------
    # Section: Validation Checks
    # ------------------------------------------
    content += "---\n\n"
    content += "## Validation Checks\n\n"

    # ------------------------------------------
    # Sub-Section: Physical Layer Validation
    # ------------------------------------------
    content += "### Link State\n\n"
    state_issues_found = False

    # Iterate all links for state details
    down_links = []
    for l in model.links:
        status = str(l.get('status', 'Unknown')).lower()
        if status not in ['up', 'active', 'connected', 'good']:
            state_issues_found = True
            down_links.append(l)

    if down_links:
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

        content += "| Link ID | Source | Target | Status | State | Speed | Root Cause | Details |\n"
        content += "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        for l in down_links:
             det = l.get('details', {})

             # Extract State (Physical RDMA state: POLLING, DISABLED, LINK_UP)
             phys_state = l.get('custom_fields', {}).get('rdma_phys_state')
             if not phys_state:
                 phys_state = det.get('Physical State')
             if not phys_state:
                 # Fallback to RDMA state
                 phys_state = l.get('custom_fields', {}).get('rdma_state', '-')

             # Extract operational status (UP/DOWN)
             status = l.get('status', 'Unknown')
             if status and isinstance(status, str):
                 status = status.upper()

             root_cause = infer_root_cause(l)
             det_str = f"Netdev: {det.get('Netdev', '-')}"
             content += f"| {l.get('id')} | {l.get('source')} ({l.get('source_port')}) | {l.get('target')} ({l.get('target_port')}) | **{status}** | {phys_state} | {l.get('speed')} | {root_cause} | {det_str} |\n"
        content += "\n**Recommendations**:\n"
        content += "1. **Check Cables**: Verify physical connectivity for DOWN links.\n"
        content += "2. **Verify Configuration**: Ensure ports are administratively UP.\n\n"
    else:
        content += "✅ **No Issues Detected**: All links are UP/Active.\n\n"

    # ------------------------------------------
    # Sub-Section: Link Speed
    # ------------------------------------------
    content += "### Link Speed\n\n"

    # Filter for Speed issues specifically
    speed_issues_list = [c for c in getattr(validation, 'phy_checks', []) if "speed" in str(c.get('issues', [])).lower()]

    if speed_issues_list:
        content += "| Link ID | Status | Current Speed | Issues | Action |\n"
        content += "| --- | --- | --- | --- | --- |\n"
        for i in speed_issues_list:
             content += f"| {i.get('link')} | {i.get('status')} | **{i.get('speed', 'N/A')}** | {i.get('issues')} | Check Auto-Neg/Cable |\n"
        content += "\n"
    else:
        content += f"✅ **Pass**: All links negotiated to their full capability ({speed_label}).\n\n"

    content += f"#### {speed_label} Speed Negotiation Matrix\n"
    content += "| Symptom | Config Match | Media Type | Fix Priority |\n"
    content += "| :--- | :--- | :--- | :--- |\n"
    content += "| DOWN | Yes | DAC/Optic | Cable/port physical check |\n"
    content += "| 200G/100G | No | Correct | Explicit Speed/FEC config |\n"
    content += f"| DOWN | No | Correct | Auto-neg settings (Force {speed_label}) |\n"
    content += "| 100G | Breakout | Native port | Recable breakout or reconfig |\n\n"

    content += "---\n\n"
    content += "### Physical Layer Validation\n\n"

    # Filter Physical Issues from the analyzer results
    all_phy = getattr(validation, 'phy_checks', [])

    fec_issues = [i for i in all_phy if 'FEC' in str(i.get('issues', ''))]
    ber_issues = [i for i in all_phy if 'Symbol' in str(i.get('issues', '')) or 'CRC' in str(i.get('issues', ''))]
    lane_issues = [i for i in all_phy if 'Lane' in str(i.get('issues', ''))]

    # ---------------------------------------------------------
    # 1. Link Integrity
    # ---------------------------------------------------------
    content += "### Link Integrity\n\n"
    content += "**Definition**: Analysis of Data Integrity (Packet Loss) via FEC counters.\n"
    content += "**Checks**: FEC Uncorrectable errors and CRC.\n\n"

    if fec_issues:
        content += "| Link | Type | Issues | Suggested Action |\n"
        content += "| --- | --- | --- | --- |\n"
        for i in fec_issues:
             content += f"| {i['link']} | **FEC Uncorrectable** | {i['issues']} | **REPLACE OPTIC** |\n"
        content += "\n"
    else:
        content += "✅ **Pass**: No uncorrectable FEC errors detected.\n\n"

    # ---------------------------------------------------------
    # 2. Bit Error Rate
    # ---------------------------------------------------------
    content += "### Bit Error Rate\n\n"
    content += "**Definition**: Analysis of Signal Quality via soft error counters.\n"
    content += "**Checks**: Correctable Symbol Errors.\n\n"

    if ber_issues:
        content += "| Link | Type | Issues | Suggested Action |\n"
        content += "| --- | --- | --- | --- |\n"
        for i in ber_issues:
             t = "Symbol Errors"
             if "crc" in str(i['issues']).lower(): t = "CRC Errors"
             content += f"| {i['link']} | {t} | {i['issues']} | Clean & Reseat |\n"
        content += "\n"
    else:
        content += "✅ **Pass**: No Symbol or CRC errors detected.\n\n"

    content += "#### Signal Health Action Matrix\n"
    content += "| Type | Threshold | RxPower | Fix Priority | Root Cause |\n"
    content += "| :--- | :--- | :--- | :--- | :--- |\n"
    content += "| FEC Uncorr | >10K/hr | Any | **NOW** | **REPLACE Optic** |\n"
    content += "| FEC Uncorr | 100-1K/hr | -9~-10dBm | 15min | CLEAN (3x sequence) |\n"
    content += "| CRC | Any | Any | **EMERGENCY** | **Bad Cable** or Hardware Failure |\n"
    content += "| RX_SYM | >1K/hr | -10dBm+ | CRITICAL | Replace patch cord or optic |\n"
    content += "| RX_SYM | <100/hr | Normal | Monitor | Normal FEC masking |\n\n"

    # ---------------------------------------------------------
    # 3. Rx Lane Health
    # ---------------------------------------------------------
    content += "### Rx Lane Health\n\n"
    content += f"**Definition**: Individual health of the 4 parallel SerDes lanes ({speed_label} = 4x100G) or 2 lanes (200G).\n"
    content += "**Impact**: **Link Flapping**. A single dead lane causes the link to bounce or train down to a lower speed.\n\n"

    # Analyze detailed lane stats from xcvr_details
    lane_details = []
    thresholds_info = {}
    bias_high = rules.get('validation_rules', {}).get('error_thresholds', {}).get('tx_bias')
    bias_low = rules.get('validation_rules', {}).get('error_thresholds', {}).get('tx_bias_low')

    for host, dev in model.devices.items():
        xcvr_text = dev.get('metadata', {}).get('xcvr_details', '')
        if not xcvr_text: continue

        # Parse blocks
        blocks = xcvr_text.split('Port :')
        for b in blocks[1:]:
             # Extract Port Name
             header_line = b.split('\n')[0]
             port_match = re.search(r'\((.*?)\)', header_line)
             port_name = port_match.group(1) if port_match else "Unknown"

             # Split lanes
             lanes = b.split('transceiver lane')

             # Capture thresholds from the tail of the block
             if len(lanes) > 1:
                 tail = lanes[-1]
                 for line in tail.split('\n'):
                     if 'alarm' in line or 'warning' in line:
                         parts = line.split(':')
                         if len(parts) == 2:
                             thresholds_info[parts[0].strip()] = parts[1].strip()

             # Analyze Lanes
             for l in lanes[1:]:
                  lines = l.split('\n')
                  l_id_line = lines[0]
                  if ':' in l_id_line:
                      l_id = l_id_line.split(':')[1].strip()
                  else:
                      continue

                  # Parse metrics
                  metrics = {}
                  for line in lines:
                      if ':' in line:
                          k,v = line.split(':', 1)
                          metrics[k.strip()] = v.strip()

                  issues = []
                  if metrics.get('Rx los', '0').strip() == '1': issues.append("Rx LOS")
                  if metrics.get('Tx los', '0').strip() == '1': issues.append("Tx LOS")
                  if metrics.get('Rx cdr lol', '0').strip() == '1': issues.append("Rx CDR Lock Lost")

                  try:
                      bias = float(metrics.get('Tx bias in mA', '0'))
                      if bias_high is not None and bias > float(bias_high):
                          issues.append(f"High Bias ({bias} mA)")
                      elif bias_low is not None and bias < float(bias_low):
                          issues.append(f"Low Bias ({bias} mA)")
                  except: pass

                  try:
                      rx_pwr = float(metrics.get('Rx power in dBm', '-100'))
                      if rx_pwr < -15 and metrics.get('Rx los', '0').strip() == '0':
                           # Only flag low power if LOS is NOT asserted (weak signal),
                           # or if we want to show all dead links.
                           # Let's show it if it's very low.
                           issues.append(f"Low Rx Power ({rx_pwr} dBm)")
                  except: pass

                  if issues:
                       lane_details.append({
                           'local': f"{host}:{port_name}",
                           'lane': l_id,
                           'issues': ", ".join(issues),
                           'metrics': metrics
                       })

    if lane_issues or lane_details:
        content += "| Link | Lane | Issues | Actual | Suggested Action |\n"
        content += "| --- | --- | --- | --- | --- |\n"
        for i in lane_issues:
              # Create compact issue description
              issue_text = i.get('issues', '')
              lane_display = i.get('lane_id', '?')

              # Extract lane numbers if present (e.g., "Lane(s) 0" -> "Lane 0 LOS")
              if 'Lane(s)' in issue_text:
                  lane_match = re.search(r'Lane\(s\)\s+([\d,\s]+)', issue_text)
                  if lane_match:
                      lanes = lane_match.group(1).strip()
                      lane_display = lanes
                      if 'Loss of Signal' in issue_text:
                          compact_issue = f"Lane {lanes} Rx LOS"
                      else:
                          compact_issue = f"Lane {lanes} failure"
                  else:
                      compact_issue = "Signal path failure"
              elif 'Link status is DOWN' in issue_text:
                  compact_issue = "Link DOWN - all lanes LOS"
              elif 'Loss of Signal' in issue_text:
                  compact_issue = "Rx LOS"
              else:
                  # Fallback: try to extract first meaningful part
                  compact_issue = issue_text.split(':')[0] if ':' in issue_text else issue_text
                  # Limit length
                  compact_issue = compact_issue[:50] + "..." if len(compact_issue) > 50 else compact_issue

              # Try to extract a numeric value from the issue text
              actual_value = "-"
              num_match = re.search(r'([-+]?\d+(\.\d+)?)', issue_text)
              if num_match:
                  actual_value = num_match.group(1)
              content += f"| {i['link']} | {lane_display} | {compact_issue} | {actual_value} | Check Lane |\n"
        for d in lane_details:
              # Prefer explicit metrics for actual values
              actual_value = "-"
              if "Bias" in d['issues']:
                  actual_value = d['metrics'].get('Tx bias in mA', '-')
              elif "Rx Power" in d['issues']:
                  actual_value = d['metrics'].get('Rx power in dBm', '-')
              elif "Rx LOS" in d['issues']:
                  actual_value = d['metrics'].get('Rx los', '-')
              elif "Tx LOS" in d['issues']:
                  actual_value = d['metrics'].get('Tx los', '-')
              elif "CDR" in d['issues']:
                  actual_value = d['metrics'].get('Rx cdr lol', '-')

              content += f"| {d['local']} | {d['lane']} | {d['issues']} | {actual_value} | Check Optic/Cable |\n"
        content += "\n"
    else:
         content += "✅ **Pass**: All lanes are balanced and healthy.\n\n"

    # Thresholds Table
    if thresholds_info:
        content += "#### Transceiver DOM Thresholds (Discovered)\n"
        content += "| Metric | Value |\n| ----- | ----- |\n"
        for k in sorted(thresholds_info.keys()):
             content += f"| {k} | {thresholds_info[k]} |\n"
        content += "\n"

    content += "##### Lane Health Matrix\n"
    content += "| Symptom | Lane 0 | Lanes 1-3 | Likely Root Cause | Fix Priority |\n"
    content += "| :--- | :--- | :--- | :--- | :--- |\n"
    content += "| FEC 50K | 100 | Normal | VCSEL array failure | REPLACE Optic |\n"
    content += "| RxPower -10dBm | -2dBm | Normal | MPO contamination | Clean ferrules (3x) |\n"
    content += "| High symbol | Normal | Normal | SerDes / Cage | Move Optic to Iso |\n"
    content += "| **Lane 0 Failure** | **Fail** | **Pass** | **Clock Sync/Pilot Tone** | **REPLACE Optic** |\n\n"
    # Success Criteria (Global)
    content += "**✅ Success Criteria Checklist:**\n"
    content += f"- [ ] Full {speed_label} negotiation ({speed_label} Full) on all links\n"
    content += f"- [ ] FEC KP4/RS enabled across all {speed_label} segments\n"
    content += "- [ ] RX_SYM < 10/hour idle, < 100/minute load\n"
    content += "- [ ] RX_CRC = 0 sustained\n"
    content += "- [ ] Max module temp < 65°C sustained\n"
    content += "- [ ] DOM RxPower -8 to -3dBm stable\n"
    content += "- [ ] iperf3 100Gbps+ sustained → 0% loss\n\n"

    # ------------------------------------------
    # Sub-Section: Tx Lane Health (DOM)
    # ------------------------------------------
    content += "### Tx Lane Health\n\n"
    content += "Tx-side DOM anomalies predict intermittent failures under load—aging lasers clip during RCCL bursts, voltage ripple causes PAM4 eye closure.\n\n"

    content += f"#### QSFP-DD {speed_label} Tx DOM Thresholds\n"
    content += "| Parameter | Normal Range | Warning | Alarm | Action |\n"
    content += "| :--- | :--- | :--- | :--- | :--- |\n"
    content += "| Tx Bias | 50-85mA/lane | 90mA | >100mA | REPLACE |\n"
    content += "| Tx Power | -2.5 to -1dBm | -3.5dBm | -5dBm | Replace |\n"
    content += "| Voltage | 3.1-3.5V | 2.9V | <2.8V | Cage/PSU |\n"
    content += "| Temp | 25-70°C | 75°C | >80°C | Airflow |\n\n"

    content += "**Monitoring Recommendations:**\n\n"
    content += "1. **Laser Aging**: If Tx Bias > 90mA, laser is reaching end-of-life. Plan replacement within 7 days.\n"
    content += "2. **Laser Clipping**: High bias with normal Tx power indicates a clipped eye; replace immediately if FEC uncorrectables appear.\n"
    content += "3. **Voltage Stability**: If voltage ripples outside 3.1-3.5V range, check switch cage power supplies.\n\n"

    # ------------------------------------------
    # Sub-Section: Lane Health (Per-Lane Diagnostics)
    # ------------------------------------------
    content += "### Lane Health (Per-Lane Diagnostics)\n\n"
    content += f"{speed_label} QSFP-DD uses 4x100G lanes. A single bad lane causes visible bus_bw degradation while the link stays UP.\n\n"

    content += "#### Lane Health Matrix\n"
    content += "| Symptom | Lane 0 | Lanes 1-3 | Likely Root Cause | Fix Priority |\n"
    content += "| :--- | :--- | :--- | :--- | :--- |\n"
    content += "| FEC 50K | 100 | Normal | VCSEL array failure | REPLACE Optic |\n"
    content += "| RxPower -10dBm | -2dBm | Normal | MPO contamination | Clean ferrules (3x) |\n"
    content += "| High symbol | Normal | Normal | SerDes / Cage | Move Optic to Iso |\n\n"

    content += "**Success Criteria Checklist:**\n"
    content += "- [ ] RxPower: All 4 lanes ±1dB balanced\n"
    content += "- [ ] FEC uncorrectable: All lanes < 1K/hour\n"
    content += "- [ ] No single lane outliers (>10x avg)\n\n"

    # ------------------------------------------
    # Sub-Section: Advanced Optical Validation
    # ------------------------------------------
    content += "### Advanced Optical Validation (Chronic Issues)\n\n"
    content += "Beyond basic DOM cleaning, advanced testing identifies chronic root causes of 400GE PAM4 bit errors that persist after optic swaps.\n\n"

    content += "#### Actionable Thresholds (Tier 2 Certification)\n"
    content += "| Test | PASS | WARNING | FAIL | Fix |\n"
    content += "| :--- | :--- | :--- | :--- | :--- |\n"
    content += "| OTDR IL | <1.0dB | 1.0-1.5dB | >1.5dB | Rework plant |\n"
    content += "| Return Loss | >60dB | 55-60dB | <55dB | Reclean connectors |\n"
    content += "| Event Loss | <0.2dB | 0.2-0.3dB | >0.3dB | Find/replace |\n"
    content += "| Pre-FEC BER | <1e-5 | 1e-4 | >2.4e-4 | Replace optic |\n\n"

    content += "**Field Workflow (30min Chronic Case):**\n\n"
    content += "1. **Identify**: If high FEC uncorrectables persist after 2 cleanings and an optic swap.\n"
    content += "2. **OTDR Trace**: Map the fiber path to identify events (microbends/dirty patch panels) > 0.3dB.\n"
    content += f"3. **Stress Testing**: Use PRBS31 @ {speed_label} line rate to validate the path stability under load.\n\n"

    # ------------------------------------------
    # Sub-Section: LLDP Mismatch
    # ------------------------------------------
    content += "### LLDP Mismatch\n\n"
    if hasattr(validation, 'lldp_checks') and validation.lldp_checks:
        content += "| Link | Source | Port | Expected | Discovered | Status |\n"
        content += "| --- | --- | --- | --- | --- | --- |\n"
        for check in validation.lldp_checks:
             content += f"| {check.get('link_id')} | {check.get('source')} | {check.get('port')} | {check.get('expected_neighbor')} | {check.get('discovered_neighbor')} | {check.get('status')} |\n"

        content += "\n**Recommendations**:\n\n"
        content += "1. **Logical vs Physical**: Link is UP but logically miswired. Do not trust \"up/up\" status without LLDP matching design.\n"
        content += "2. **Cable Trace**: Physically follow the cable from source port to patch panel and destination.\n"
        content += "3. **Role Validation**: Ensure host ports see hosts and spine ports see spines. Role violations indicate serious topology errors.\n\n"
    else:
        content += "✅ **No Issues Detected**: All LLDP neighbors match the topology intent.\n\n"

    # ------------------------------------------
    # Sub-Section: MTU Mismatch
    # ------------------------------------------
    content += "### MTU Mismatch\n\n"
    if hasattr(validation, 'mtu_checks') and validation.mtu_checks:
        content += "| Link | Status | Details |\n"
        content += "| --- | --- | --- |\n"
        for check in validation.mtu_checks:
            content += f"| {check.get('link')} | {check.get('status')} | {check.get('details')} |\n"

        content += "\n**Recommendations**:\n\n"
        content += "1. **Standardize on 9216**: All Host NICs, Bonds, Switching Ports (Leaf/Spine).\n"
        content += "2. **Avoid 9000/9198**: These values cause fragmentation with VXLAN overlays (50B overhead) which kills RCCL performance.\n"
        content += "3. **Pollara/ConnectX Defaults**: Ensure NIC drivers are not defaulting to 4096.\n\n"
    else:
        content += "✅ **No Issues Detected**: All links are consistent and using recommended Jumbo Frame sizes (9216).\n\n"

    # ------------------------------------------
    # Sub-Section: Rail & Design Consistency
    # ------------------------------------------
    content += "### Rail & Design Consistency\n\n"

    # 0. Topology graph rules
    if hasattr(validation, 'topo_checks') and validation.topo_checks:
         content += "#### Graph Consistency\n\n"
         content += "| Check | Status | Details |\n"
         content += "| --- | --- | --- |\n"
         for c in validation.topo_checks:
             content += f"| {c['check']} | {c['status']} | {c['details']} |\n"
         content += "\n"

    # 1. Architecture Check
    if hasattr(validation, 'rail_topo_checks') and validation.rail_topo_checks:
         content += "#### Architecture Validation\n\n"
         content += "| Check | Status | Details |\n"
         content += "| --- | --- | --- |\n"
         for c in validation.rail_topo_checks:
             content += f"| {c['check']} | {c['status']} | {c['details']} |\n"
         content += "\n"

    # 2. Leaf-Host Balance
    if hasattr(validation, 'balance_checks') and validation.balance_checks:
         content += "#### Host Distribution (Rail Balance)\n\n"
         content += "| Rail | Leaf | Expected Hosts | Actual Hosts | Status |\n"
         content += "| --- | --- | --- | --- | --- |\n"
         for c in validation.balance_checks:
             content += f"| {c['rail']} | {c['leaf']} | {c['exp']} | {c['act']} | {c['status']} |\n"
         content += "\n"
    else:
         content += "✅ **Balanced**: All leaves serve the expected number of hosts.\n\n"

    # ------------------------------------------
    # Sub-Section: ECMP Path Asymmetry
    # ------------------------------------------
    content += "### ECMP Path Asymmetry\n\n"
    if hasattr(validation, 'ecmp_checks') and validation.ecmp_checks:
        content += "| Leaf Switch | Spine Count | Status | Details |\n"
        content += "| --- | --- | --- | --- |\n"
        for check in validation.ecmp_checks:
            content += f"| {check.get('leaf')} | {check.get('spine_count')} | {check.get('status')} | {check.get('details')} |\n"
        content += "\n"
    else:
        content += "✅ **No Warnings**: ECMP routing paths appear symmetrical.\n\n"

    # ------------------------------------------
    # Sub-Section: Buffer Exhaustion
    # ------------------------------------------
    content += "### Buffer Exhaustion\n\n"
    if hasattr(validation, 'buffer_checks') and validation.buffer_checks:
        content += "Hardware queue drops and shared buffer pool utilization analysis. Buffer exhaustion silently kills RCCL throughput during 200Gbps+ microbursts.\n\n"

        content += "| Device | Port | Check | Status | Details |\n"
        content += "| --- | --- | --- | --- | --- |\n"
        for check in validation.buffer_checks:
             content += f"| {check.get('device', 'N/A')} | {check.get('port', '-')} | {check.get('check')} | {check.get('status')} | {check.get('details')} |\n"

        content += "\n#### Buffer Health Matrix\n"
        content += "| Symptom | Shared Pool | Lossless Q Depth | Likely Cause |\n"
        content += "| --- | --- | --- | --- |\n"
        content += "| Tail Drops | <70% | <50% | RCCL Hash Polarization |\n"
        content += "| PFC Storms | >90% | >80% | Insufficient Alpha Headroom |\n"
        content += "| Random Disconnects | >95% | >90% | ASIC Shared Pool Drain (Bug) |\n\n"

        content += "**Recommendations**:\n\n"
        content += "1. **Mitigate Microbursts**: Increase lossless queue headroom using Alpha Scaling (`alpha 5`).\n"
        content += "2. **PFC Watchdog**: Enable `priority-flow-control watchdog` to prevent fabric-wide congestion deadlocks.\n"
        content += "3. **Entropy Validation**: If drops occur with low pool usage, verify ECMP hashing and RCCL flow entropy.\n\n"
    else:
        content += "✅ **No Issues Detected**: No hardware drops or buffer pressure recorded on any interfaces.\n\n"

    # ------------------------------------------
    # Sub-Section: PFC Storm Analysis
    # ------------------------------------------
    content += "#### PFC Storm Analysis\n\n"
    if hasattr(validation, 'pfc_storm_checks') and validation.pfc_storm_checks:
         content += "| Device | Port | Status | Details |\n"
         content += "| --- | --- | --- | --- |\n"
         for check in validation.pfc_storm_checks:
              content += f"| {check.get('device')} | {check.get('port','-')} | {check.get('status')} | {check.get('details')} |\n"
         content += "\n"
    else:
         content += "✅ **No Storms Detected**: PFC activity levels are normal.\n\n"

    # ------------------------------------------
    # Sub-Section: Host Redundancy
    # ------------------------------------------
    content += "### Host Redundancy\n\n"
    if hasattr(validation, 'redundancy_checks') and validation.redundancy_checks:
        content += "| Host | Link Count | Status | Details |\n"
        content += "| --- | --- | --- | --- |\n"
        for check in validation.redundancy_checks:
             content += f"| {check.get('host')} | {check.get('link_count')} | {check.get('status')} | {check.get('details')} |\n"
        content += "\n"
    else:
        content += "✅ **No Issues Detected**: All hosts have at least 2 active uplinks.\n\n"

    # ------------------------------------------
    # Sub-Section: MAC Flapping
    # ------------------------------------------
    content += "### MAC Flapping\n\n"
    if hasattr(validation, 'mac_checks') and validation.mac_checks:
        content += "MAC address instability and LACP bond health analysis. Stability is critical for NCCL/RCCL to prevent forwarding thrashing.\n\n"

        content += "| Device | Port | Check | Status | Details |\n"
        content += "| --- | --- | --- | --- | --- |\n"
        for check in validation.mac_checks:
             content += f"| {check.get('device', 'N/A')} | {check.get('port', '-')} | {check.get('check')} | {check.get('status')} | {check.get('details')} |\n"

        content += "\n#### MAC Flap Root Cause Matrix\n"
        content += "| Flapping Ports | MAC Owner | Likely Root Cause | Recommended Fix |\n"
        content += "| --- | --- | --- | --- |\n"
        content += "| LACP Bond Members | Single Host | FEC/Symbol Errors | Clean/Replace Optics |\n"
        content += "| Same Rack Leaf Ports | Multiple Hosts | STP Loop | Audit rack cabling |\n"
        content += "| Cross-Rack Ports | Single MAC | Duplicate MAC | Fix vNIC/VF config |\n\n"

        content += "**Recommendations**:\n\n"
        content += "1. **Check LACP Health**: If bond members are flapping, verify `show port-channel summary` on the switch and `/proc/net/bonding/bond0` on the host.\n"
        content += "2. **Physical Cleanup**: Clean MPO/LC connectors and optics for any port showing `FEC_UNCORRECTABLE` errors.\n"
        content += "3. **STP Validation**: Check for `show spanning-tree inconsistentports` to ensure no active loops are causing relearning storms.\n\n"
    else:
        content += "✅ **No Action Required**: MAC table is stable and no L2 anomalies detected.\n\n"

    # ------------------------------------------
    # Section: Transceiver Temperature
    # ------------------------------------------
    content += "---\n\n"
    content += "### Transceiver Temperature\n\n"

    # Extract temperature violations from summary issues
    temp_violations = []
    if 'issues' in model.summary:
        for issue in model.summary['issues']:
            if 'Temperature Violation' in str(issue):
                # Parse: "⚠️ Temperature Violation: Rail1-L1:Ethernet8<->smci355-ccs-aus-g12-06:eth2 is 75°C (Threshold 70°C)"
                match = re.search(r'Temperature Violation: (.+?) is ([\d.]+)°C \(Threshold ([\d.]+)°C\)', str(issue))
                if match:
                    temp_violations.append({
                        'link': match.group(1),
                        'temperature': float(match.group(2)),
                        'threshold': float(match.group(3))
                    })

    if temp_violations:
        content += f"**Total Links with Temperature Violations**: {len(temp_violations)}\n\n"
        content += "> [!WARNING]\n"
        content += "> High transceiver temperatures can lead to increased bit error rates, link flapping, "
        content += "and potential hardware failure. Prolonged operation above temperature thresholds significantly "
        content += "reduces transceiver lifespan and can cause intermittent connectivity issues.\n\n"

        content += "| Link | Temperature | Threshold | Exceedance | Status |\n"
        content += "| --- | --- | --- | --- | --- |\n"
        for viol in sorted(temp_violations, key=lambda x: x['temperature'], reverse=True):
            exceedance = viol['temperature'] - viol['threshold']
            status = "🔴 Critical" if exceedance > 10 else ("🟠 High" if exceedance > 5 else "🟡 Elevated")
            content += f"| {viol['link']} | {viol['temperature']:.1f}°C | {viol['threshold']:.0f}°C | +{exceedance:.1f}°C | {status} |\n"
        content += "\n"

        content += "**Recommendations**:\n\n"
        content += "1. **Increase Fan Speed (Immediate Action)**:\n\n"
        content += "   ```bash\n"
        content += "   # Set fans to full speed mode via Redfish\n"
        content += "   ansible-playbook playbooks/monitor/redfish_fanmode.yaml --tags fan_full\n"
        content += "   \n"
        content += "   # Or use IPMI directly on specific BMC\n"
        content += "   ipmitool -I lanplus -H <bmc_ip> -U <user> -P <pass> raw 0x30 0x45 0x01 0x01\n"
        content += "   ```\n\n"

        content += "2. **Verify Airflow & Cooling**:\n"
        content += "   - Ensure all server fans are operational (check with `ansible-playbook playbooks/monitor/redfish_fanmode.yaml`)\n"
        content += "   - Verify datacenter HVAC is maintaining proper ambient temperature (recommended: <25°C)\n"
        content += "   - Check for blocked air vents or cable management issues restricting airflow\n"
        content += "   - Confirm hot/cold aisle containment is properly sealed\n\n"

        content += "3. **Monitor Temperature Trends:**\n\n"
        content += "   ```bash\n"
        content += "   # Collect transceiver temperature data\n"
        content += "   show interface transceiver eeprom --dom | grep Temperature\n"
        content += "   \n"
        content += "   # Run continuous monitoring\n"
        content += "   watch -n 60 'show interface transceiver eeprom --dom | grep Temperature'\n"
        content += "   ```\n\n"

        content += "4. **Reduce Link Utilization (If Persistent)**:\n"
        content += "   - Review traffic patterns to identify heavily utilized links\n"
        content += "   - Consider rebalancing workloads across rail topology\n"
        content += "   - Evaluate if additional cooling capacity is needed for sustained high-bandwidth operations\n\n"

        content += "5. **Hardware Assessment**:\n"
        content += "   - For transceivers consistently >10°C above threshold, consider replacement\n"
        content += "   - Check for firmware updates to transceivers or NIC cards\n"
        content += "   - Verify transceiver specs are appropriate for ambient conditions\n\n"

        # Get unique devices from violations
        devices_affected = set()
        for viol in temp_violations:
            parts = viol['link'].split('<->')
            if len(parts) == 2:
                for part in parts:
                    device = part.split(':')[0]
                    devices_affected.add(device)

        content += f"**Devices Affected**: {len(devices_affected)} devices have links with temperature violations\n"
        content += f"  - {', '.join(sorted(devices_affected)[:10])}"
        if len(devices_affected) > 10:
            content += f" (and {len(devices_affected) - 10} more)"
        content += "\n\n"
    else:
        content += "✅ **No Action Required**: All link temperatures are within acceptable thresholds.\n\n"

    # ------------------------------------------
    # Section: Missing Cables
    # ------------------------------------------
    content += "---\n\n"
    content += "### Missing Cables\n\n"

    if xcvr_fail_issues:
        content += f"**❌ Critical Failures**: {len(xcvr_fail_issues)} cables are physically missing or disconnected from expected ports.\n\n"
    else:
        content += f"✅ **Pass**: All expected cables are physically linked (Total: {exp_links}).\n\n"

    # Connectivity Warnings (Links physically present but DOWN)
    if conn_warn_issues:
        content += "#### Connectivity & Synchronization Warnings\n"
        content += "The following links have cables present, but are not synchronized or have signal path issues.\n\n"
        content += "| Node | Port | Remote | Rail | Diagnosis |\n"
        content += "| :--- | :--- | :--- | :--- | :--- |\n"
        for link in conn_warn_issues:
            content += f"| {link.get('device_a','-')} | {link.get('a_interface','-')} | {link.get('device_b','-')} | {link.get('rail','-')} | {link.get('diagnosis','')} |\n"
        content += "\n"

    if gap_issues:
        # 1. PINPOINT GAPS (Grep-friendly format)
        content += "#### Pinpointed Gaps (Grep-friendly)\n"
        content += "```text\n"
        for link in gap_issues:
            label = link.get('connection_type', 'GAP')
            content += f"{label}: {link.get('device_a','N/A')} {link.get('port_a_logical','-')} ({link.get('a_interface','-')}) ↔ {link.get('device_b','N/A')} ({link.get('b_interface','-')}) | Rail: {link.get('rail','-')} | {link.get('diagnosis','')}\n"
        content += "```\n\n"

        # 2. Intelligent Fixation (MGD)
        if hasattr(validation, 'fixation_plan') and validation.fixation_plan:
             content += "#### Intelligent Fixation Plan (Minimum Graph Difference)\n"
             content += "AI-Calculated discrete steps to restore symmetric ECMP via cabling changes.\n\n"
             content += "| Node | Action | Port | Current | Target | Description |\n"
             content += "| --- | --- | --- | --- | --- | --- |\n"
             for step in validation.fixation_plan:
                 if step['action'] == 'VALIDATE_ECMP': continue
                 icon = "🔌 REWIRE" if step['action'] == 'REWIRE' else "➕ CONNECT"
                 content += f"| **{step['node']}** | {icon} | {step['port']} | {step['current']} | **{step['target']}** | {step['desc']} |\n"
             content += "\n"

        # 3. Detailed Gap Audit
        content += "#### Detailed Cable & Gap Audit\n\n"
        content += "| # | Connection | Type | Diagnosis | Impact | Side A (Port, Speed, MTU, Oper/Admin) | Side B (Port, Speed, MTU, Oper/Admin) |\n"
        content += "| --- | --- | --- | --- | --- | --- | --- |\n"
        for idx, link in enumerate(gap_issues, 1):
            dev_a = link.get('device_a', 'Unknown')
            dev_b = link.get('device_b', 'Unknown')
            conn_type = link.get('connection_type', 'Gap')
            connection = f"{dev_a} ↔ {dev_b}"
            diagnosis = link.get('diagnosis', 'No details available')
            impact = link.get('capacity_impact', 0.0)
            impact_str = f"{impact:.1f}% capacity on Rail {link.get('rail', 'Unknown')}"

            # Side A details
            side_a = f"{link.get('a_interface', 'N/A')}, {link.get('a_speed', '-')}, {link.get('a_mtu', '-')}, **{link.get('a_oper', '-')}**/{link.get('a_admin', '-')}"

            # Side B details
            side_b = f"{link.get('b_interface', 'N/A')}, {link.get('b_speed', '-')}, {link.get('b_mtu', '-')}, **{link.get('b_oper', '-')}**/{link.get('b_admin', '-')}"

            content += f"| {idx} | {connection} | {conn_type} | {diagnosis} | {impact_str} | {side_a} | {side_b} |\n"
        content += "\n"

        content += "**Success Criteria**\n\n"
        content += "- ✅ **Presence**: 100% of expected transceiver modules are physically seated in ports.\n"
        content += "- ✅ **Physical**: High-speed signals detected (`LinkSM: SIGNAL_DETECT` or `ACTIVE`) on all cables.\n"
        content += "- ✅ **Alignment**: All modules match the expected vendor PID (e.g., QSFP-400G-DR4).\n\n"

        content += "**Recommendations**:\n\n"
        content += "1. **Physical Audit**: For any `Missing Transceiver`, visually inspect QSFP-DD lights. No Light = Dead Optic/Cabling.\n"
        content += "2. **Bad Cable Connection**: If module is present but link is down, reseat optics at both ends.\n"
        content += "3. **Validation**: Run `fabric_analyzer.py` after physical fixes to confirm 100% hardware presence.\n\n"

    # ------------------------------------------
    # Section: Cable Swap
    # ------------------------------------------
    content += "---\n\n"
    content += "### Cable Swap\n\n"

    # 1. Topological Swaps (Minimum Graph Difference) + Host-Side Swaps
    if (hasattr(validation, 'fixation_plan') and validation.fixation_plan) or swap_issues:
        if hasattr(validation, 'fixation_plan') and validation.fixation_plan:
            content += "#### Topological Cable Swaps (MGD Plan)\n\n"
            content += "The following discrete steps are required to restore ECMP symmetry and eliminate hash polarization. **Cable swaps must be verified via LLDP post-fix.**\n\n"
            content += "| Node | Action | Port | Current (Actual) | Target (Expected) | Impact |\n"
            content += "| --- | --- | --- | --- | --- | --- |\n"
            for step in validation.fixation_plan:
                action_icon = "🔌 REWIRE" if step['action'] == 'REWIRE' else "➕ CONNECT" if step['action'] == 'CONNECT' else "🔍 VALIDATE"
                impact = step.get('impact', 'Medium')
                impact_icon = "🔴 CRITICAL" if impact == 'CRITICAL' else "🟠 HIGH" if impact == 'HIGH' else "🟡 Medium"
                content += f"| **{step['node']}** | {action_icon} | {step['port']} | {step['current']} | **{step['target']}** | {impact_icon} |\n"
            content += "\n"

        if swap_issues:
            content += "#### Host-to-Rail Alignment Issues\n\n"
            content += "| Host Link | Current Port | Recommended Destination | Status |\n"
            content += "| --- | --- | --- | --- |\n"
            for issue in swap_issues:
                 content += f"| {issue} | ❌ SWAP REQUIRED |\n"
            content += "\n"

        content += "**Why This Matters**\n\n"
        content += "Cable swaps destroy ECMP symmetry and create persistent **hash polarization** where traffic concentrates on specific spines (2-4x oversubscription). This leads to PFC deadlocks and RCCL timeouts during all-reduce operations.\n\n"

        content += "**Success Criteria**\n\n"
        content += "- ✅ **Symmetry**: `show ip route` shows 8 equal-cost paths for all subnets.\n"
        content += "- ✅ **LLDP**: 100% of physical links match the `fabric_topology.png` design.\n"
        content += "- ✅ **Performance**: Balanced spine utilization during 1GB+ RCCL collective tests.\n\n"

        content += "**Recommendations**:\n\n"
        content += "1. **Physical Trace**: Use the MGD plan above to identify and label cables BEFORE disconnecting.\n"
        content += "2. **Standardization**: Ensure MPO patch panels are correctly labeled to prevent future technician errors.\n"
        content += "3. **Post-Fix**: Run `fabric_analyzer.py` again to confirm all REWIRE actions are complete.\n\n"
    else:
        content += "✅ **No Action Required**: All cables are correctly connected according to the expected topology.\n\n"

    # ------------------------------------------
    # Section: Topology Architecture
    # ------------------------------------------
    content += "---\n\n"
    content += "### Topology Architecture\n\n"
    content += "Analysis of architecture Type (Rail-Optimized) and 1:1 (Training) vs 3:1 (Inference) Oversubscription validaton.\n\n"

    if getattr(validation, 'rail_topo_checks', []):
         content += "| Check | Status | Details |\n"
         content += "| --- | --- | --- |\n"
         for c in validation.rail_topo_checks:
             content += f"| {c['check']} | {c['status']} | {c['details']} |\n"

         content += "\n**Reference Targets:**\n"
         content += "- **1:1 AI Training**: 8 Spines per Leaf (Non-blocking)\n"
         content += "- **3:1 Inference**: 4 Spines per Leaf (Blocking)\n"
         content += "- **Note**: Missing planes or odd spine counts cause fatal RCCL topology verification failures.\n"
    else:
         content += "✅ **No Issues Detected**\n"
    content += "\n"

    # ------------------------------------------
    # Section: Topology Consistency
    # ------------------------------------------
    content += "---\n\n"
    content += "### Topology Consistency\n\n"
    if hasattr(validation, 'topo_checks') and validation.topo_checks:
         content += "| Check | Status | Details |\n"
         content += "| --- | --- | --- |\n"
         has_failures = False
         for check in validation.topo_checks:
             if isinstance(check, dict):
                  status = check.get('status', 'Unknown')
                  if 'FAIL' in status: has_failures = True
                  content += f"| {check.get('check', 'Unknown')} | {status} | {check.get('details', '')} |\n"
             else:
                  has_failures = True
                  content += f"| {check} | ❌ FAIL | - |\n"

         if has_failures:
             content += "\n**Recommendations**: Check topology design against Topology graph rules.\n\n"
    else:
         content += "✅ **No Action Required**: Topology graph is consistent with rules.\n\n"

    # ------------------------------------------
    # Section: Rail Balance
    # ------------------------------------------
    content += "---\n\n"
    content += "### Rail Balance\n\n"
    imbalanced_leaves = [b for b in getattr(validation, 'balance_checks', []) if "IMBALANCED" in b['status']]
    if imbalanced_leaves:
        content += "**Issue**: Host distribution is uneven across leaf switches.\n\n"
        content += "| Leaf | Expected Hosts | Actual Hosts | Status |\n"
        content += "| --- | --- | --- | --- |\n"
        for b in sorted(imbalanced_leaves, key=itemgetter('leaf')):
            content += f"| {b['leaf']} | {b['exp']} | **{b['act']}** | {b['status']} |\n"

        content += "\n**Recommendations**:\n\n"
        exp_hosts = getattr(validation.spec, 'exp_hosts_per_leaf', '?')
        content += f"1. **Redistribute Hosts**: Move host connections to achieve target of {exp_hosts} hosts per leaf\n"
        content += "2. **Verify Topology**: Ensure physical cabling matches the intended design\n"
        content += "3. **Check LLDP**: Confirm LLDP neighbors report correct switch connections\n"
        content += "4. **Impact Assessment**: Imbalanced distribution may affect failover capacity and bandwidth\n\n"
    else:
        exp_hosts = getattr(validation.spec, 'exp_hosts_per_leaf', '?')
        content += f"✅ **No Action Required**: All leaf switches have the expected distribution of {exp_hosts} hosts each.\n\n"

    # Detailed Rail Distribution (per rail ID)
    leaf_rail_map = model.rail_map or {}
    if leaf_rail_map:
        rail_ids = set()
        for rails in leaf_rail_map.values():
            for r_key in rails.keys():
                try:
                    rail_ids.add(int(r_key))
                except (TypeError, ValueError):
                    continue
        if rail_ids:
            max_rail = max(rail_ids)
            rail_list = list(range(0, max_rail + 1))
        else:
            rail_list = [0, 1, 2, 3]

        content += "#### Rail Distribution by Leaf\n\n"
        content += "| Leaf | " + " | ".join([f"Rail {r}" for r in rail_list]) + " | Status |\n"
        content += "|" + " --- |" * (len(rail_list) + 2) + "\n"

        for leaf in sorted(leaf_rail_map.keys()):
            raw_rails = leaf_rail_map[leaf]
            rails = {str(k): v for k, v in raw_rails.items()}
            counts = []
            for r in rail_list:
                counts.append(rails.get(str(r), raw_rails.get(r, 0)))

            nonzero = [c for c in counts if c > 0]
            if not nonzero:
                status = "⚠️ No Rail Links"
            elif any(c == 0 for c in counts):
                status = "⚠️ Missing Rail"
            elif max(nonzero) - min(nonzero) > 1:
                status = "⚠️ Imbalanced"
            else:
                status = "✅ Balanced"

            row_counts = " | ".join(str(c) for c in counts)
            content += f"| {leaf} | {row_counts} | {status} |\n"
        content += "\n"

    # ------------------------------------------
    # Section: Oversubscription
    # ------------------------------------------
    content += "---\n\n"
    content += "### Oversubscription\n\n"
    if hasattr(validation, 'capacity_checks') and validation.capacity_checks:
        content += "#### Fabric Bandwidth Analysis\n\n"
        content += "Oversubscription spikes usually indicate spine failures. In a healthy fabric, measured ratios should match design targets (1:1 for Training, 3:1 for Inference).\n\n"
        content += "| Tier | Device | Uplink BW | Downlink BW | Ratio | Target | Status |\n"
        content += "| --- | --- | --- | --- | --- | --- | --- |\n"
        for check in validation.capacity_checks:
             content += f"| {check['tier']} | {check['device']} | {check['uplink']} | {check['downlink']} | **{check['ratio']}** | {check.get('target', '1:1')} | {check['status']} |\n"

        content += "\n**Why This Matters**\n\n"
        content += "Excessive oversubscription causes congestion hotspots during RCCL all-reduce microbursts, leading to PFC storms and job timeouts. **1:1 design is mandatory for peak AI training performance.**\n\n"

        content += "#### Oversubscription Action Matrix\n\n"
        content += "| Measured | Target | Status | Recommended Action |\n"
        content += "| --- | --- | --- | --- |\n"
        content += "| 1.2:1 | 1:1 | ⚠️ WARN | Monitor spine error rates |\n"
        content += "| 3:1 | 3:1 | ✅ INFO | Design compliant; tune buffers |\n"
        content += "| 4:1+ | 1:1 | ❌ CRIT | Fix spine links immediately |\n"
        content += "| 8:1 | 3:1 | ❌ CRIT | Half the spine tier is DOWN |\n\n"

        content += "**Recommendations**:\n\n"
        content += "1. **Validate Spine Health**: Check for down links or high FEC/CRC error rates on uplinks (`show interfaces counters errors`).\n"
        content += "2. **Inference Tuning**: For 3:1 designs, ensure aggressive buffer alpha settings (e.g., Alpha=5) to handle microbursts.\n"
        content += "3. **Scale Hardware**: If measured ratio > design target, additional spine capacity is required to restore performance.\n\n"
    else:
        content += "✅ **No Capacity Issues Detected**: All devices are operating at expected bandwidth ratios.\n\n"

    # ------------------------------------------
    # Section: IP Configuration
    # ------------------------------------------
    content += "---\n\n"
    content += "### IP Configuration\n\n"
    ident_checks = getattr(validation, 'identity_checks', [])
    ident_issues = [c for c in ident_checks if 'PASS' not in str(c.get('status', ''))]

    if ident_issues:
        content += "| Issue | Device | Severity | Description |\n"
        content += "| --- | --- | --- | --- |\n"
    # ------------------------------------------
    # Section: Host IP & RDMA Configuration
    # ------------------------------------------
    content += "---\n\n"
    content += "### Leaf-Host IP Pattern\n\n"

    # 1. Identity & RDMA Drivers
    if getattr(validation, 'identity_checks', []):
        content += "#### Host Identity & Driver Verification\n\n"
        content += "> [!IMPORTANT]\n"
        content += "> SR-IOV VFs must bind to **mlx5_core** for RDMA. VFs stuck on **vfio-pci** will break NCCL/RCCL fabric connectivity.\n\n"

        content += "| Host | Interface | Check | Status | Details |\n"
        content += "| --- | --- | --- | --- | --- |\n"
        for check in validation.identity_checks:
             content += f"| {check.get('host')} | {check.get('interface', '-')} | {check.get('check')} | {check.get('status')} | {check.get('details')} |\n"
        content += "\n"

    # 2. IP Subnet & Gateway Alignment
    ip_checks = getattr(validation, 'ip_checks', [])
    if ip_checks:
        content += "#### Rack-Subnet Alignment & Gateway Proximity\n\n"
        content += "> [!CAUTION]\n"
        content += "> **1-Hop Rule**: Rack-local gateways MUST be only 1 hop away. Hops >1 indicate traffic is crossing spines unnecessarily, causing 70% throughput loss.\n\n"

        content += "| Host | Host IP | Status | Details |\n"
        content += "| --- | --- | --- | --- |\n"
        for check in ip_checks:
            content += f"| {check.get('host')} | {check.get('host_ip')} | {check.get('status')} | {check.get('details')} |\n"

        content += "\n**Recommendations**:\n\n"
        content += "1. **Fix Driver Binding**: If `vfio-pci` detected, unbind and rebind to `mlx5_core`:\n"
        content += "   - `echo \"<BDF>\" > /sys/bus/pci/drivers/vfio-pci/unbind`\n"
        content += "   - `modprobe mlx5_core`\n"
        content += "2. **Correct Netplan static IPs**: Ensure IP octets match Rack ID (e.g. Rack 42 -> 10.42.x.x).\n"
        content += "3. **Verify Gateway**: Run `traceroute -n -m1 <gateway>` to confirm 1-hop reachability.\n\n"
    else:
        content += "✅ **No Action Required**: All host IP and RDMA configurations are perfectly aligned.\n\n"

    # ------------------------------------------
    # Section: Congestion Signals
    # ------------------------------------------
    content += "---\n\n"
    content += "### Congestion Signals\n\n"

    # ------------------------------------------
    # Section: PFC Deadlock Risk
    # ------------------------------------------
    content += "### PFC Deadlock Risk\n\n"
    if getattr(validation, 'congestion_checks', []):
        content += "Real-time analysis of ECN marks and queue depth. ECN > 1% is a critical canary for PFC deadlocks during RCCL collective runs.\n\n"

        content += "| Device | Port | Status | ECN Ratio | Q-Depth | CNP Rate | Details |\n"
        content += "| --- | --- | --- | --- | --- | --- | --- |\n"
        for c in validation.congestion_checks:
            ecn = f"{c.get('ecn_ratio', 0):.2f}%"
            q_dp = f"{c.get('q_depth', 0):.1f}%"
            cnp = f"{c.get('cnp_rate', 0)}/s"
            content += f"| {c.get('device', 'N/A')} | {c.get('port', '-')} | {c['status']} | {ecn} | {q_dp} | {cnp} | {c.get('details')} |\n"

        content += "\n#### Congestion Action Matrix\n"
        content += "| Signal | Queue Depth | Spine Util | Priority | Action |\n"
        content += "| --- | --- | --- | --- | --- |\n"
        content += "| ECN >1% | 30-60% | 60-80% | HIGH | Perform ECMP Symmetry Scan |\n"
        content += "| ECN >5% | >60% | >80% | CRITICAL | Emergency Port Isolation |\n"
        content += "| CNP Storm | >80% | 90%+ | PFC RISK | Enable Watchdog & Alpha=5 |\n\n"

        content += "**Recommendations**:\n\n"
        content += "1. **Check for Elephant Flows**: If ECN is high on specific spine uplinks, use `show sflow top-talkers` to identify rank-pairs hogging capacity.\n"
        content += "2. **Fix Hash Polarization**: If 3-4 spines are hot while others are cold, check BGP ECMP symmetry (Target: 8/8 paths per leaf).\n"
        content += "3. **Standardize DCQCN**: Ensure `RP=50us` and `NP=5us` across all AMD Pollara NICs to prevent oscillatory congestion.\n\n"
    else:
        content += "✅ **No Congestion Detected**: All interfaces showing ECN < 0.1% and Q-Depth < 30% sustained.\n\n"

    # ------------------------------------------
    # Section: QoS Consistency
    # ------------------------------------------
    content += "---\n\n"
    content += "### QoS Consistency\n\n"
    if getattr(validation, 'qos_checks', []):
        content += "Consistency check of QoS/DCQCN configurations across all nodes.\n\n"

        # Check overall status
        failed = [c for c in validation.qos_checks if '❌' in c.get('status', '')]
        if failed:
             content += "> [!CAUTION]\n"
             content += "> **Inconsistent QoS Profiles**: Different nodes have different QoS settings. This can lead to unpredictable traffic handling and congestion control issues.\n"
             content += ">\n\n"

        content += "| Group/Check | Status | Count | Details |\n"
        content += "| --- | --- | --- | --- |\n"
        # QoS Check Special Handling
        qos_summary_rows = []
        qos_diff_rows = []

        for c in validation.qos_checks:
            # Handle Group variants
            if 'group' in c:
                row_name = c['group']
                status = ""
                count = c.get('count', 0)

                # Summary Table Logic
                host_list_str = ""
                if 'hosts' in c and c['hosts']:
                    host_list_str = ", ".join(c['hosts'])
                else:
                    host_list_str = f"Example: {c.get('example_host', 'N/A')}"

                qos_summary_rows.append(f"| {row_name} | {count} | {host_list_str} |")

                # Diff Table Logic
                if 'diff_data' in c and c['diff_data']:
                    # c['diff_data'] is a list of dicts: {'context':..., 'param':..., 'maj':..., 'var':...}
                    # We might want to deduplicate here too if there are too many rows?
                    # For now, listing them all is accurate.

                    # Heuristic: If "All Interfaces" was detected in the summary string, maybe we collapse?
                    # The analyzer summary string logic handles that "All Interfaces" text for the legacy view.
                    # For this table, let's group by Param+Values to avoid spanning 100 rows if they are all same mismatch.

                    # Dedup Logic for Table
                    dedupped_diffs = {} # Key=(Param,Maj,Var) -> List of Contexts

                    for d in c['diff_data']:
                         key = (d['param'], d['maj'], d['var'])
                         ctx = d['context']
                         if key not in dedupped_diffs:
                             dedupped_diffs[key] = []
                         dedupped_diffs[key].append(ctx)

                    for (param, maj, var), contexts in dedupped_diffs.items():
                        # If contexts contain all NICs/Ports, we can simplify
                        # For now, just truncating list if distinct
                        if len(contexts) > 5:
                            ctx_str = "All/Multiple"
                        else:
                            ctx_str = ", ".join(contexts)

                        qos_diff_rows.append(f"| {row_name} | {ctx_str} | {param} | {maj} | {var} |")

            else:
                # Main check, just general status
                content += f"| {c.get('check', 'QoS Check')} | {c['status']} | - | {c['details']} |\n"
            content += "\n"

        if qos_summary_rows:
            content += "#### QoS Configuration Groups\n\n"
            content += "| Group | Count | Hosts |\n"
            content += "| --- | --- | --- |\n"
            content += "\n".join(qos_summary_rows)
            content += "\n\n"

        if qos_diff_rows:
            content += "#### QoS Configuration Differences\n\n"
            content += "| Variant Group | Scope | Parameter | Majority Value | Variant Value |\n"
            content += "| --- | --- | --- | --- | --- |\n"
            content += "\n".join(qos_diff_rows)
            content += "\n\n"

        # ----------------------------------------------------------------------
        # DCQCN Config
        # ----------------------------------------------------------------------
        content += "### DCQCN Config\n\n"
        content += "Consistency check of DCQCN (Congestion Control) profiles across all nodes.\n\n"

        failed_dcqcn = [c for c in validation.dcqcn_checks if '❌' in c.get('status', '')]

        content += "| Group/Check | Status | Count | Details |\n"
        content += "| --- | --- | --- | --- |\n"

        dcqcn_summary_rows = []
        dcqcn_diff_rows = []

        for c in validation.dcqcn_checks:
            if 'group' in c:
                row_name = c['group']
                count = c.get('count', 0)

                # Summary Table
                host_list_str = ""
                if 'hosts' in c and c['hosts']:
                    host_list_str = ", ".join(c['hosts'])
                else:
                    host_list_str = "N/A"

                dcqcn_summary_rows.append(f"| {row_name} | {count} | {host_list_str} |")

                # Diff Table
                if 'diff_data' in c and c['diff_data']:
                    dedupped_diffs = {}
                    for d in c['diff_data']:
                         key = (d['param'], d['maj'], d['var'])
                         ctx = d['context']
                         if key not in dedupped_diffs:
                             dedupped_diffs[key] = []
                         dedupped_diffs[key].append(ctx)

                    for (param, maj, var), contexts in dedupped_diffs.items():
                        if len(contexts) > 5:
                            ctx_str = "All/Multiple"
                        else:
                            ctx_str = ", ".join(contexts)
                        dcqcn_diff_rows.append(f"| {row_name} | {ctx_str} | {param} | {maj} | {var} |")

            else:
                content += f"| {c.get('check', 'DCQCN Check')} | {c['status']} | - | {c['details']} |\n"
            content += "\n"

        if dcqcn_summary_rows:
            content += "#### DCQCN Configuration Groups\n\n"
            content += "| Group | Count | Hosts |\n"
            content += "| --- | --- | --- |\n"
            content += "\n".join(dcqcn_summary_rows)
            content += "\n\n"

        if dcqcn_diff_rows:
            content += "#### DCQCN Configuration Differences\n\n"
            content += "| Variant Group | Scope | Parameter | Majority Value | Variant Value |\n"
            content += "| --- | --- | --- | --- | --- |\n"
            content += "\n".join(dcqcn_diff_rows)
            content += "\n\n"

        # ----------------------------------------------------------------------
        # PFC Config
        # ----------------------------------------------------------------------
        content += "---\n\n"
        content += "### PFC Config\n\n"
        content += "Consistency check of Priority Flow Control (PFC) settings on both Nodes (Lossless Priorities) and Switches (Admin Mode & Priorities).\n\n"

        # Helper for tables
        def render_pfc_table(scope_name, checks):
             c_checks = [x for x in checks if x.get('scope') == scope_name]
             if not c_checks: return ""

             buffer = ""
             # Find status check
             main_status = next((x for x in c_checks if 'check' in x), None)
             if main_status:
                 buffer += f"**{scope_name} Status**: {main_status.get('status')} {main_status.get('details')}\n\n"

             sum_rows = []
             diff_rows = []

             for c in c_checks:
                 if 'group' in c:
                     row_name = c['group']
                     count = c.get('count', 0)
                     hl = ", ".join(c['hosts']) if c.get('hosts') and len(c['hosts']) < 15 else f"{len(c.get('hosts',[]))} hosts"
                     if len(c.get('hosts', [])) <= 10: hl = ", ".join(c['hosts'])

                     sum_rows.append(f"| {row_name} | {count} | {hl} | {c.get('details', '')} |")

                     if c.get('diff_data'):
                         # Dedup
                         dedupped = {}
                         for d in c['diff_data']:
                             k = (d['param'], d['maj'], d['var'])
                             ctx = d['context']
                             if k not in dedupped: dedupped[k] = []
                             dedupped[k].append(ctx)

                         for (param, maj, var), contexts in dedupped.items():
                             if len(contexts) > 5: ctx_str = "All/Multiple"
                             else: ctx_str = ", ".join(contexts)
                             diff_rows.append(f"| {row_name} | {ctx_str} | {param} | {maj} | {var} |")

             if sum_rows:
                 buffer += f"#### {scope_name} Groups\n\n"
                 buffer += "| Group | Count | Hosts | Details |\n| --- | --- | --- | --- |\n" + "\n".join(sum_rows) + "\n\n"

             if diff_rows:
                 buffer += f"#### {scope_name} Differences\n\n"
                 buffer += "| Variant Group | Context | Parameter | Majority | Variant |\n| --- | --- | --- | --- | --- |\n" + "\n".join(diff_rows) + "\n\n"

             return buffer

        content += render_pfc_table("Node", validation.pfc_checks)
        content += "---\n\n"
        content += render_pfc_table("Switch", validation.pfc_checks)


        if failed:
             content += "**Recommendations**:\n\n"
             content += "1. **Review Variants**: Identify the unintended configuration groups above.\n"
             content += "2. **Standardize**: Apply the 'Majority' configuration to all nodes using the fabric playbook.\n"
             content += "3. **Inspect**: Check `qos_config.json` for specific nodes to see differences.\n\n"

        # ----------------------------------------------------------------------
        # Cross-Layer PFC Check
        # ----------------------------------------------------------------------
        cross_checks = getattr(validation, 'cross_layer_checks', [])
        # Only show if there are issues or explicit pass record

        # If list has one item and it's just status=PASS summary
        simple_pass = False
        if len(cross_checks) == 1 and 'host' not in cross_checks[0] and cross_checks[0].get('status') == '✅ PASS':
            simple_pass = True

        content += "### Cross-Layer PFC\n\n"
        content += "Verification of end-to-end Priority Flow Control handshake between Nodes and Switches.\n\n"

        if simple_pass:
            content += "**Status**: ✅ PASS All Node-Switch links have consistent PFC settings.\n\n"
        elif not cross_checks:
             content += "**Status**: ⚠️ SKIP No cross-layer data generated.\n\n"
        else:
             content += "**Status**: ❌ FAIL Inconsistencies detected.\n\n"
             content += "| Host | Interface | Host Priorities | Switch | Port | Switch Priorities | Status | Details |\n"
             content += "| --- | --- | --- | --- | --- | --- | --- | --- |\n"

             count = 0
             for c in cross_checks:
                 if 'host' not in c: continue # Skip summary items if any
                 if count > 50:
                      content += f"| ... | | | | | | | (+{len(cross_checks)-count} more) |\n"
                      break

                 content += f"| {c.get('host')} | {c.get('host_port')} | {c.get('host_cfg')} | {c.get('switch')} | {c.get('switch_port')} | {c.get('switch_cfg')} | {c.get('status')} | {c.get('details')} |\n"
                 count += 1
             content += "\n"

             content += "\n**Recommendations**:\n\n"
             content += "1. **Enable Switch PFC**: If Host has Lossless Priorities (e.g. [3]), enable PFC on the switch port for that priority.\n"
             content += "2. **Disable Host PFC**: If Switch is not capable or configured for PFC, ensure Host is set to Lossy mode to avoid head-of-line blocking expectations.\n"
             content += "3. **Inspect**: Check `qos_config.json` for specific nodes to see differences.\n\n"
    else:
        content += "✅ **No available QoS data**\n\n"

    # ------------------------------------------
    # Section: BGP Sessions
    # ------------------------------------------
    content += "---\n\n"
    content += "### BGP Sessions\n\n"
    if getattr(validation, 'bgp_checks', []):
        content += "Validation of BGP routing session health across spine and superspine switches.\n\n"
        content += "> [!WARNING]\n"
        content += "> Non-established BGP sessions break fabric-wide ECMP reachability, causing rack-local hosts to lose spine anycast gateway paths and creating blackholes or suboptimal routing.\n\n"

        content += "| Device | Status | Total | Estab | Active | Connect | IDLE/AS0 | Details |\n"
        content += "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        for c in validation.bgp_checks:
            active_str = f"{c.get('active', 0)}" if c.get('active', 0) > 0 else '-'
            connect_str = f"{c.get('connect', 0)}" if c.get('connect', 0) > 0 else '-'
            idle_str = f"{c.get('idle', 0)}" if c.get('idle', 0) > 0 else '-'
            content += f"| {c['device']} | {c['status']} | {c.get('total', 0)} | **{c.get('established', 0)}** | {active_str} | {connect_str} | {idle_str} | {c['details']} |\n"

        # Add link-BGP mismatch section if any found
        if getattr(validation, 'bgp_link_mismatches', []):
            content += "\n#### Physical Links Missing BGP Sessions\n\n"
            content += "The following interfaces have physical connectivity but NO BGP session configured:\n\n"
            content += "| Device | Missing BGP Interfaces | Count |\n"
            content += "| --- | --- | --- |\n"
            for mismatch in validation.bgp_link_mismatches:
                interfaces_str = ', '.join(mismatch['interfaces'][:10])
                if len(mismatch['interfaces']) > 10:
                    interfaces_str += f", ... (+{len(mismatch['interfaces'])-10} more)"
                content += f"| **{mismatch['device']}** | {interfaces_str} | {mismatch['count']} |\n"
            content += "\n"

        # Add recommendations if there are issues
        issues_found = [c for c in validation.bgp_checks if '❌' in c['status'] or '⚠️' in c['status']]
        if issues_found or getattr(validation, 'bgp_link_mismatches', []):
             content += "\n**Recommendations**:\n\n"
             content += "1. **Check L3 Reachability (80% of Cases)**: Verify interface IPs and pings in the underlay VRF/namespace.\n"
             content += "2. **Review Physical Layer**: High FEC uncorrectable rates can cause TCP 179 resets and session flapping.\n"
             content += "3. **Diagnose Non-Established States**:\n"
             content += "   - **Active/Connect**: TCP handshake timeout (Check L3 connectivity/ACLs/Firewalls).\n"
             content += "   - **OpenSent/OpenConfirm**: Config mismatch (Check Remote-AS and protocol capabilities).\n"
             content += "   - **Idle/AS 0**: Unconfigured session or complete reachability failure.\n\n"
             content += "3. **Impact Assessment:**\n\n"
             content += "   - **Load Distribution**: Missing BGP sessions reduce available ECMP paths.\n"
             content += "   - **Packet Drops**: Traffic concentrated on fewer links causes congestion and PFC throttling.\n"
             content += "   - **Performance**: High bus_bw variance during training collectives (RCCL all-reduce).\n\n"

             content += "4. **Verification After Fix:**\n\n"
             content += "   - Confirm sessions are established: `vtysh -c 'show ip bgp summary'`\n"
             content += "   - Check ECMP path count: `ip route show | grep nexthop` for anycast loopbacks.\n\n"
    else:
        content += "✅ **No BGP Data Available**: BGP may not be configured on this fabric or discovery artifacts are missing.\n\n"




    with open(path, 'w') as f:
        f.write(content)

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
    generate_fabric_topology_report(model, args.output_dir)
    generate_dot_topology(model, args.output_dir, ignored_hosts=host_exceptions, graph_rules=graph_rules)

    print("Generating Discovery Report...")
    generate_discovery_report(model, validation, args.output_dir)

    print("Generating Validation Report...")
    generate_validation_report(model, validation, args.output_dir)

    print(f"Reports generated in {args.output_dir}")

if __name__ == "__main__":
    main()
