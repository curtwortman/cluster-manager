#!/usr/bin/env python3
"""
Fabric Topology Graph Generator
Generates comprehensive DOT reports from discovered fabric topology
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

# ==============================================================================
# Helper Functions
# ==============================================================================

def shorten(name):
    """Shorten hostnames for visualization."""
    if "smci355" in name.lower():
        match = re.search(r'g\d+-\d+', name)
        if match: return match.group(0)
    return name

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
        self.spec = data.get('spec', {})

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

    print("Generating Topology Reports...")
    generate_dot_topology(model, args.output_dir, ignored_hosts=host_exceptions, graph_rules=graph_rules)

    print(f"Reports generated in {args.output_dir}")

if __name__ == "__main__":
    main()
