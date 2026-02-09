#!/usr/bin/env python3
"""
Fabric Interactive Dashboard Generator
Constructs a single-pane-of-glass HTML visualization featuring D3.js topology
graphs, connectivity heatmaps, rail balance matrices, and embedded markdown
reports for deep-dive validation insights.
"""

import json
import os
from collections import defaultdict
from datetime import datetime
import yaml
import re
import csv


def calculate_link_status_color(link, rules=None):
    """
    Calculate status color based on merged stats.
    Red: FEC Uncorr > 0, Tx/Rx Bad > 0, Speed != 400G, Link != UP
    Yellow: Tx/Rx Pause > 0, Temperature > Threshold
    Green: Otherwise
    """
    details = link.get('details', {})
    host_stats = details.get('Host Statistics', {})
    switch_stats = details.get('Switch Statistics', {})

    def get_int(d, k):
        try: return int(float(d.get(k, 0)))
        except: return 0

    # 1. Check RED Conditions
    # FEC Uncorrection (Host only mostly)
    if get_int(host_stats, 'FEC Uncorr') > 0: return 'red'

    # Bad Packets (Host)
    if get_int(host_stats, 'TxBad') > 0 or get_int(host_stats, 'RxBad') > 0: return 'red'

    # Error Packets (Switch)
    if get_int(switch_stats, 'RX_ERR') > 0 or get_int(switch_stats, 'TX_ERR') > 0: return 'red'

    # Drops and Overruns (Switch)
    # Check for both standard SONiC keys (RX_DRP...) and potential variants
    for k in ['RX_DRP', 'TX_DRP', 'RX_OVR', 'TX_OVR', 'RxDrop', 'TxDrop', 'RxOvr', 'TxOvr']:
        if get_int(switch_stats, k) > 0: return 'red'

    # Speed Check (Host side 400G is usually 400000 or similar, Switch "400G")
    # Simplify: If speed is reported and not containing "400", flag it.
    # Note: Host reports Speed='400000', Switch reports Speed='400G' or '400000'.
    speed = str(link.get('speed', 'Unknown'))

    # Determine target speed from rules or default to 400
    target_speed = '400'
    if rules:
        g_rules = rules.get('validation_rules', {}).get('global', {})
        link_type = link.get('type')
        if link_type == 'host-link':
            r_speed = g_rules.get('nic_speed', g_rules.get('speed', '400G'))
        elif link_type == 'switch-link':
            r_speed = g_rules.get('switch_speed', g_rules.get('speed', '400G'))
        else:
            r_speed = g_rules.get('speed', '400G')
        # Extract numeric part e.g. 400 from 400G
        m = re.search(r'\d+', str(r_speed))
        if m: target_speed = m.group(0)

    if target_speed not in speed and speed != 'Unknown':
         # Check host identity speed if available
         h_speed = str(details.get('Host Interface', {}).get('Speed', ''))
         if target_speed not in h_speed and h_speed != 'N/A' and h_speed != '':
              return 'red'
         # If switch speed is definitely not target (e.g. 100G)
         if speed != 'Unknown': return 'red'

    # Link Status
    status = str(link.get('status', 'Unknown')).lower()
    if status not in ['up', 'active', 'connected']:
         # Double check host side
         h_status = str(details.get('Host Interface', {}).get('Link', '')).lower()
         if h_status not in ['up', 'active', 'connected', 'unknown', '']: # 'unknown' fallback
             return 'red'
         if status != 'unknown': return 'red'

    # Temperature Check
    temp_threshold = 65
    if rules:
        temp_threshold = rules.get('validation_rules', {}).get('error_thresholds', {}).get('temperature', 65)

    def is_hot(d):
        t = d.get('Temperature', d.get('temperature', 'N/A'))
        if not t or t == 'N/A' or t == 'Unknown': return False
        try:
            val = float(re.sub(r'[^\d\.]', '', str(t)))
            return val > temp_threshold
        except: return False

    if is_hot(details.get('Host Interface', {})) or is_hot(details.get('Switch Port', {})) or is_hot(details):
        return 'yellow'

    # 2. Check YELLOW Conditions
    # Pause Frames
    if get_int(host_stats, 'TxPause') > 0 or get_int(host_stats, 'RxPause') > 0: return 'yellow'

    return 'green'

def infer_link_root_cause(link):
    """Provide a concise root-cause description for a link issue."""
    details = link.get('details', {}) or {}
    custom = link.get('custom_fields', {}) or {}

    if link.get('source') == "Disconnected" or link.get('target') == "Disconnected":
        return "No LLDP neighbor / cable missing or port down"

    phys_state = custom.get('rdma_phys_state') or details.get('Physical State')
    rdma_state = custom.get('rdma_state') or details.get('RDMA State')

    host_iface = details.get('Host Interface', {}) or {}
    host_link = host_iface.get('Link') or host_iface.get('Status')

    switch_port = details.get('Switch Port', {}) or {}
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
    if status not in ['up', 'active', 'connected', 'good']:
        return f"Link status {status}"

    return "Healthy"

def _load_embedded_csvs(output_dir):
    data = {}
    csv_files = ['devices', 'links', 'issues', 'port_errors', 'health_score', 'nic_interfaces', 'switch_interfaces']
    for name in csv_files:
        path = os.path.join(output_dir, 'exports', f'{name}.csv')
        if os.path.exists(path):
            with open(path, 'r') as f:
                data[name] = list(csv.DictReader(f))
        else:
            data[name] = []
    return json.dumps(data)

def _load_embedded_markdown(output_dir):
    data = {}
    md_files = {
        'summary': 'fabric_report.md',
        'details': 'fabric_topology.md',
        'validation': 'fabric_validation.md',
        'rules': 'fabric_rules.yaml'
    }
    for key, filename in md_files.items():
        path = os.path.join(output_dir, filename)
        if os.path.exists(path):
            with open(path, 'r') as f:
                content = f.read()
                if key == 'rules':
                    data[key] = "```yaml\n" + content + "\n```"
                else:
                    data[key] = content
        else:
            data[key] = "# " + filename + "\nReport not found. Please ensure discovery/analysis scripts have run."
    return json.dumps(data)

def _count_issue_severity(output_dir):
    """Count critical vs warning issues from issues.csv."""
    issues_path = os.path.join(output_dir, 'exports', 'issues.csv')
    critical = 0
    warning = 0
    if not os.path.exists(issues_path):
        return critical, warning

    with open(issues_path, 'r') as f:
        for row in csv.DictReader(f):
            severity = str(row.get('Severity', '')).strip()
            if severity == 'Critical':
                critical += 1
            elif severity == 'Warning':
                warning += 1
    return critical, warning

def _build_topology_json(devices, links, rules=None):
    # Nodes
    viz_nodes = set(devices.keys())
    for l in links:
        viz_nodes.add(l['source'])
        viz_nodes.add(l['target'])

    nodes_list = []
    for n in viz_nodes:
        if n in devices:
            nodes_list.append({"id": n, "group": devices[n]['role']})
        else:
            nodes_list.append({"id": n, "group": "unknown"})

    # Links
    links_list = []
    for l in links:
        # Determine roles
        s_role = "unknown"
        if l['source'] in devices: s_role = devices[l['source']]['role']
        t_role = "unknown"
        if l['target'] in devices: t_role = devices[l['target']]['role']

        # Always recalculate health based on detailed error statistics
        # This ensures links with errors (drops, FEC errors, etc.) are properly marked
        # even if they are operationally 'up'
        c = calculate_link_status_color(l, rules)
        health = 'critical' if c == 'red' else ('warning' if c == 'yellow' else 'healthy')

        # Check if link was marked as ignored due to host exceptions
        if l.get('health') == 'ignored':
            health = 'ignored'

        # Override for unknown nodes
        if s_role == 'unknown' or t_role == 'unknown':
             health = 'unknown'

        root_cause = infer_link_root_cause(l) if health in ['critical', 'warning'] else "Healthy"
        links_list.append({
            "source": l['source'],
            "target": l['target'],
            "value": 1,
            "health": health,
            "speed": str(l.get('speed', 'Unknown')),
            "rail": l.get('rail', 'N/A'),
            "issue": root_cause
        })

    return json.dumps(nodes_list), json.dumps(links_list)

def _build_rail_data(leaf_rail_map, devices, rules):
    # Prepare rail balance data
    # 1. Identify expected rails (default to host_nics or found max)
    expected_rails_count = 8
    if rules:
        expected_rails_count = rules.get('validation_rules', {}).get('global', {}).get('host_nics', 8)

    # Collect found rails
    rail_ids = set()
    for rails in leaf_rail_map.values():
        for r_key in rails.keys():
             try: rail_ids.add(int(r_key))
             except: pass

    # Ensure we cover at least 0 to expected-1
    for i in range(expected_rails_count):
        rail_ids.add(i)

    sorted_rails = sorted(list(rail_ids))

    # 2. Ensure all known leaves are included
    all_leaves = set(leaf for leaf, d in devices.items() if d.get('role') == 'leaf')

    final_leaf_map = leaf_rail_map.copy()
    for leaf in all_leaves:
        if leaf not in final_leaf_map:
            final_leaf_map[leaf] = {}

    rail_data = []
    for leaf in sorted(final_leaf_map.keys()):
        role = devices.get(leaf, {}).get('role', 'unknown')
        if role != 'leaf' and leaf not in all_leaves:
             if 'leaf' not in leaf.lower():
                  continue

        rails = final_leaf_map[leaf]
        row = {'leaf': leaf}
        for r in sorted_rails:
             row[f'rail{r}'] = rails.get(r) or rails.get(str(r)) or 0
        rail_data.append(row)

    return json.dumps(rail_data), json.dumps(sorted_rails)

def _build_breakdown_data(devices, links, rules):
    # Adj Map Construction
    adj_details = defaultdict(lambda: defaultdict(list))
    total_conns = defaultdict(int)

    unique_links = {}
    for l in links:
        endpoints = sorted([(l['source'], l['source_port']), (l['target'], l['target_port'])])
        key = tuple(endpoints)

        if key not in unique_links:
            unique_links[key] = {
                'source': endpoints[0][0],
                'source_port': endpoints[0][1],
                'target': endpoints[1][0],
                'target_port': endpoints[1][1],
                'details': l.get('details', {}).copy()
            }
        else:
             if l.get('details'):
                 unique_links[key]['details'].update(l['details'])

    for l in unique_links.values():
        src, dst = l['source'], l['target']
        adj_details[src][dst].append({
            'local': l['source_port'],
            'remote': l['target_port'],
            'details': l['details']
        })
        adj_details[dst][src].append({
            'local': l['target_port'],
            'remote': l['source_port'],
            'details': l['details']
        })
        total_conns[src] += 1
        total_conns[dst] += 1

    # Breakdown Construction
    breakdown_data = []
    role_priority = {'superspine': 0, 'spine': 1, 'leaf': 2, 'host': 3}

    def get_sort_key(dev_name):
        role = devices.get(dev_name, {}).get('role', 'unknown')
        if role == 'unknown':
            short = dev_name.split('.')[0]
            role = devices.get(short, {}).get('role', 'unknown')
        return (role_priority.get(role, 99), dev_name)

    for dev in sorted(adj_details.keys(), key=get_sort_key):
        role = devices.get(dev, {}).get('role', 'unknown')
        if role == 'unknown':
             short = dev.split('.')[0]
             role = devices.get(short, {}).get('role', 'unknown')

        neighbors = []
        for neighbor, connections in sorted(adj_details[dev].items()):
             n_role = devices.get(neighbor, {}).get('role', 'unknown')
             if n_role == 'unknown':
                 n_role = devices.get(neighbor.split('.')[0], {}).get('role', 'unknown')

             port_pairs = []
             for c in connections:
                 port_item = {'details': c['details']}
                 port_item['dev'] = dev
                 port_item['neighbor'] = neighbor
                 if role == 'host':
                     h_details = c['details'].get('Host Interface', {})
                     port_item['type'] = 'host'
                     port_item['local'] = c['local']
                     port_item['remote'] = c['remote']
                     port_item['rdma'] = h_details.get('RDMA Dev', 'N/A')
                     port_item['ip'] = h_details.get('IP Address', 'N/A')
                     port_item['temperature'] = h_details.get('Temperature', 'N/A')
                     port_item['RxOk'] = h_details.get('frames_rx_ok', '')
                     if not port_item['RxOk'] and 'Host Statistics' in c['details']:
                         port_item['RxOk'] = c['details']['Host Statistics'].get('frames_rx_ok', '')

                     port_item['TxOk'] = h_details.get('frames_tx_ok', '')
                     if not port_item['TxOk'] and 'Host Statistics' in c['details']:
                         port_item['TxOk'] = c['details']['Host Statistics'].get('frames_tx_ok', '')

                     port_item['label'] = f"{c['local']}"
                 else:
                     port_item['type'] = 'switch'
                     port_item['local'] = c['local']
                     port_item['remote'] = c['remote']
                     port_item['temperature'] = c['details'].get('Temperature', 'N/A')
                     port_item['label'] = f"{dev} : {c['local']} &harr; {neighbor} : {c['remote']}"

                 # Calculate Status Color
                 tmp_link = {
                     'details': c['details'],
                     'speed': c['details'].get('Switch Port', {}).get('Speed', 'Unknown'),
                     'status': c['details'].get('Switch Port', {}).get('Status', 'Unknown')
                 }
                 port_item['status_color'] = calculate_link_status_color(tmp_link, rules)

                 port_pairs.append(port_item)

             port_pairs.sort(key=lambda x: x['label'])

             mgmt_ip = devices.get(neighbor, {}).get('mgmt_ip', 'N/A')
             if mgmt_ip == 'N/A':
                 # Try to fallback to neighbor IP if possible (not always available in devices dict if it's external)
                 # But usually detailed neighbors are in devices dict
                 pass

             neighbors.append({
                 "name": neighbor,
                 "role": n_role,
                 "mgmt_ip": mgmt_ip,
                 "links": len(connections),
                 "ports": port_pairs
             })

        mgmt_ip = devices.get(dev, {}).get('mgmt_ip', 'N/A')
        breakdown_data.append({
            "device": dev,
            "role": role.upper(),
            "mgmt_ip": mgmt_ip,
            "total": total_conns[dev],
            "neighbors": neighbors
        })
    return json.dumps(breakdown_data)

def generate_enhanced_dashboard(devices, links, port_errors_count, summary, leaf_rail_map, output_dir):
    """Generate interactive HTML dashboard with embedded CSV data."""
    path = os.path.join(output_dir, "fabric_dashboard.html")

    # Load Rules for dynamic thresholds
    rules_path = os.path.join(output_dir, "fabric_rules.yaml")
    rules = {}
    if os.path.exists(rules_path):
        with open(rules_path, 'r') as f:
            rules = yaml.safe_load(f)

    # Load Embedded Data
    csv_data_json = _load_embedded_csvs(output_dir)
    md_data_json = _load_embedded_markdown(output_dir)

    # Build Visualization Data
    nodes_json, links_json = _build_topology_json(devices, links, rules)
    rail_json, rails_list_json = _build_rail_data(leaf_rail_map, devices, rules)
    breakdown_json = _build_breakdown_data(devices, links, rules)

    # Get max expected count for heatmap intensity from rules
    max_rail_count = 8
    if rules:
         max_rail_count = rules.get('validation_rules', {}).get('topology', {}).get('expected_links', {}).get('hosts_per_leaf', 8)

    # Extract temperature threshold from rules for JavaScript
    temp_threshold = 65  # Default fallback
    if rules:
        temp_threshold = rules.get('validation_rules', {}).get('error_thresholds', {}).get('temperature', 65)

    html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Fabric Dashboard</title>
    <meta charset="UTF-8">
    <script src="https://d3js.org/d3.v7.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
    <style>
        :root {{
            --bg-color: #1a1a1a;
            --header-bg: #2a2a2a;
            --card-bg: #2a2a2a;
            --text-color: #e5e5e5;
            --text-muted: #9ca3af;
            --border-color: #404040;
            --shadow-color: rgba(0,0,0,0.5);
            --gradient: linear-gradient(135deg, #1a1a1a 0%, #2a2a2a 100%);
            --th-bg: #353535;
            --tr-hover: #404040;
            --link-color: #6b7280;
            --rail-text-color: #ffffff;
        }}

        summary::-webkit-details-marker {{
            display: none;
        }}
        .custom-marker {{
            display: inline-block;
            margin-right: 8px;
            color: var(--text-muted);
            font-size: 0.8em;
            transition: transform 0.2s;
        }}
        details[open] > summary > .custom-marker {{
            transform: rotate(90deg);
        }}

        body.light-mode {{
            --bg-color: #f0f2f5;
            --header-bg: #ffffff;
            --card-bg: #ffffff;
            --text-color: #334155;
            --text-muted: #64748b;
            --border-color: #e2e8f0;
            --shadow-color: rgba(0,0,0,0.1);
            --gradient: linear-gradient(135deg, #f0f2f5 0%, #e2e8f0 100%);
            --th-bg: #f8f9fa;
            --tr-hover: #f8f9fa;
            --link-color: #94a3b8;
            --rail-text-color: #1e293b;
        }}

        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            background: var(--gradient);
            color: var(--text-color);
            min-height: 100vh;
            padding: 20px;
            transition: background 0.3s, color 0.3s;
        }}
        .container {{ max-width: 1600px; margin: 0 auto; }}
        .header {{
            background: var(--header-bg);
            padding: 30px;
            border-radius: 12px;
            box-shadow: 0 10px 40px var(--shadow-color);
            margin-bottom: 30px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        h1 {{ color: var(--text-color); font-size: 32px; }}
        h3 {{ color: var(--text-color); margin-bottom: 20px; font-size: 20px; }}
        .timestamp {{ color: var(--text-muted); font-size: 14px; }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}
        .card {{
            background: var(--card-bg);
            padding: 25px;
            border-radius: 12px;
            box-shadow: 0 4px 15px var(--shadow-color);
            transition: transform 0.2s, box-shadow 0.2s;
            cursor: pointer;
            user-select: none;
        }}
        .card:hover {{
            transform: translateY(-5px);
            box-shadow: 0 8px 25px var(--shadow-color);
        }}
        .card:active {{
            transform: translateY(-2px);
        }}
        .metric {{
            font-size: 36px;
            font-weight: bold;
            color: var(--text-color);
            margin-bottom: 8px;
        }}
        .label {{
            color: var(--text-muted);
            font-size: 14px;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        .graph-container {{
            background: var(--card-bg);
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 20px;
            box-shadow: 0 4px 6px var(--shadow-color);
            border: 1px solid var(--border-color);
        }}

        .heatmap-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 20px;
            margin-bottom: 20px;
        }}

        .heatmap-wrapper {{
            flex: 1;
            min-width: 300px;
            background: var(--card-bg);
            border-radius: 8px;
            padding: 20px;
            box-shadow: 0 4px 6px var(--shadow-color);
            border: 1px solid var(--border-color);
            display: flex;
            flex-direction: column;
        }}
        #network-graph {{ width: 100%; height: 600px; }}
        .legend {{
            display: flex;
            gap: 20px;
            margin-top: 15px;
            flex-wrap: wrap;
        }}
        .legend-item {{
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 13px;
            color: var(--text-muted);
        }}
        .legend-dot {{
            width: 12px;
            height: 12px;
            border-radius: 50%;
        }}
        .legend-line {{
            width: 20px;
            height: 3px;
            border-radius: 2px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
            color: var(--text-color);
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid var(--border-color);
        }}
        th {{
            background: var(--th-bg);
            font-weight: 600;
            color: var(--text-color);
        }}
        tr:hover {{ background: var(--tr-hover); }}
        .rail-cell {{
            padding: 8px 12px;
            border-radius: 6px;
            text-align: center;
            font-weight: 600;
            color: var(--rail-text-color);
        }}
        .collapsible {{
            background-color: var(--card-bg);
            color: var(--text-color);
            cursor: pointer;
            padding: 18px;
            width: 100%;
            border: 1px solid var(--border-color);
            text-align: left;
            outline: none;
            font-size: 15px;
            border-radius: 6px;
            transition: 0.2s;
            margin-bottom: 5px;
            font-weight: 600;
        }}
        .active, .collapsible:hover {{
            background-color: var(--th-bg);
        }}
        .content {{
            padding: 0 18px;
            display: none;
            overflow: hidden;
            background-color: var(--card-bg);
            margin-top: 10px;
            border-top: 1px solid var(--border-color);
        }}
        .rail-balanced {{ background: #10b981; }}
        .rail-warning {{ background: #f59e0b; }}
        .rail-critical {{ background: #ef4444; }}

        button#theme-toggle {{
            background: var(--border-color);
            color: var(--text-color);
            border: none;
            padding: 10px 14px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 20px;
            line-height: 1;
            transition: background 0.3s, transform 0.2s;
            display: flex;
            align-items: center;
            justify-content: center;
        }}
        button#theme-toggle:hover {{
            background: var(--text-muted);
            transform: scale(1.1);
        }}

        /* Modal Styles */
        .modal {{
            display: none;
            position: fixed;
            z-index: 1000;
            left: 0;
            top: 0;
            width: 100%;
            height: 100%;
            overflow: auto;
            background-color: rgba(0, 0, 0, 0.7);
            animation: fadeIn 0.2s;
        }}
        .modal-content {{
            background-color: var(--card-bg);
            margin: 1% auto;
            padding: 0;
            border: 1px solid var(--border-color);
            border-radius: 12px;
            width: 90%;
            max-width: 1500px;
            max-height: 95vh;
            box-shadow: 0 10px 50px var(--shadow-color);
            animation: slideDown 0.3s;
            display: flex;
            flex-direction: column;
        }}
        .modal-header {{
            padding: 20px 30px;
            background: var(--header-bg);
            border-bottom: 1px solid var(--border-color);
            border-radius: 12px 12px 0 0;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .modal-header h2 {{
            margin: 0;
            color: var(--text-color);
        }}
        .modal-body {{
            padding: 20px 30px;
            overflow-y: auto;
            flex: 1;
        }}
        .close {{
            color: var(--text-muted);
            font-size: 32px;
            font-weight: bold;
            cursor: pointer;
            transition: color 0.2s;
        }}
        .close:hover {{
            color: var(--text-color);
        }}
        .csv-table {{
            width: 100%;
            font-size: 13px;
        }}
        .csv-table th {{
            position: sticky;
            top: 0;
            background: var(--th-bg);
            z-index: 10;
        }}
        @keyframes fadeIn {{
            from {{ opacity: 0; }}
            to {{ opacity: 1; }}
        }}
        @keyframes slideDown {{
            from {{ transform: translateY(-50px); opacity: 0; }}
            to {{ transform: translateY(0); opacity: 1; }}
        }}

        /* Markdown Styles for Modal */
        .markdown-content {{
            line-height: 1.6;
            color: var(--text-color);
        }}
        .markdown-content h1, .markdown-content h2, .markdown-content h3 {{
            margin-top: 24px;
            margin-bottom: 16px;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 8px;
        }}
        .markdown-content table {{
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 16px;
        }}
        .markdown-content th, .markdown-content td {{
            padding: 8px;
            border: 1px solid var(--border-color);
            text-align: left;
        }}
        .markdown-content th {{ background: var(--th-bg); }}
        .markdown-content code {{
            background: rgba(128,128,128,0.2);
            padding: 2px 4px;
            border-radius: 4px;
            font-family: monospace;
        }}
        .markdown-content pre {{
            background: rgba(128,128,128,0.1);
            padding: 15px;
            border-radius: 8px;
            overflow-x: auto;
            margin-bottom: 16px;
        }}
        .markdown-content a {{
            color: royalblue;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1>Fabric Discovery Dashboard</h1>
                <p class="timestamp">Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
            </div>
            <button id="theme-toggle" onclick="toggleTheme()" title="Toggle theme">☀</button>
        </div>

        <div class="stats-grid">
            <div class="card" onclick="showModal('devices')">
                <div class="metric">{len(devices)}</div>
                <div class="label">Total Devices</div>
            </div>
            <div class="card" onclick="showModal('links')">
                <div class="metric">{len(links)}</div>
                <div class="label">Total Links</div>
            </div>
            <div class="card" onclick="showModal('critical')">
                <div class="metric" style="color: #ef4444">{summary['critical']}</div>
                <div class="label">Critical Issues</div>
            </div>
            <div class="card" onclick="showModal('warnings')">
                <div class="metric" style="color: #f59e0b">{summary['warnings']}</div>
                <div class="label">Warnings</div>
            </div>
            <div class="card" onclick="showModal('port_errors')">
                <div class="metric" style="color: #8b5cf6">{port_errors_count}</div>
                <div class="label">Port Errors</div>
            </div>
            <div class="card" onclick="showModal('health_score')">
                <div class="metric" style="color: #10b981">{summary['healthy_percentage']:.1f}%</div>
                <div class="label">Health Score</div>
            </div>
        </div>

        <div class="graph-container">
            <h3>Network Topology</h3>
            <div id="network-graph"></div>
            <div class="legend">
                <div class="legend-item">
                    <div class="legend-dot" style="background: #00c2de"></div>
                    <span>Host</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: royalblue"></div>
                    <span>Leaf</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: #7c4dff"></div>
                    <span>Spine</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: #ba55d3"></div>
                    <span>Superspine</span>
                </div>
                <div class="legend-item">
                    <div class="legend-dot" style="background: transparent; border: 1px solid #707070"></div>
                    <span>Unknown</span>
                </div>
                <div class="legend-item">
                    <div class="legend-line" style="background: #94a3b8; height: 1px;"></div>
                    <span>Healthy Link</span>
                </div>
                <div class="legend-item">
                    <div class="legend-line" style="background: #f59e0b; height: 3px;"></div>
                    <span>Warning Link</span>
                </div>
                <div class="legend-item">
                    <div class="legend-line" style="background: #ef4444; height: 3px;"></div>
                    <span>Critical Link</span>
                </div>
            </div>
        </div>

        <div class="heatmap-row">
            <div class="heatmap-wrapper">
                <h3>Switch Connectivity</h3>
                <div id="connectivity-matrix" style="overflow-x: auto; padding-top: 10px;"></div>
                <div id="switch-stats" style="font-family: monospace; margin-top: auto; padding-top: 10px; font-size: 0.9em; margin-bottom: 0;">Loading stats...</div>
            </div>

            <div class="heatmap-wrapper">
                <h3>Host Connectivity</h3>
                <div id="host-matrix" style="overflow-x: auto; padding-top: 10px;"></div>
                <div id="host-stats" style="font-family: monospace; margin-top: auto; padding-top: 10px; font-size: 0.9em; margin-bottom: 0;">Loading stats...</div>
            </div>

            <div class="heatmap-wrapper">
                <h3>NIC Connectivity</h3>
                <div id="nic-heatmap" style="overflow-x: auto; padding-top: 10px;"></div>
                <div id="nic-stats" style="font-family: monospace; margin-top: auto; padding-top: 10px; font-size: 0.9em; margin-bottom: 0;">Loading stats...</div>
            </div>
        </div>

        <div class="graph-container">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
                <h3>Connection Details</h3>
                <div>
                     <button onclick="expandAll()" style="padding: 5px 12px; cursor: pointer; border: 1px solid var(--border-color); background: var(--card-bg); color: var(--text-color); border-radius: 4px; font-weight: bold; font-size: 1.2em;" title="Expand All">+</button>
                     <button onclick="collapseAll()" style="padding: 5px 12px; cursor: pointer; border: 1px solid var(--border-color); background: var(--card-bg); color: var(--text-color); border-radius: 4px; font-weight: bold; font-size: 1.2em;" title="Collapse All">-</button>
                </div>
            </div>
            <div id="breakdown-list"></div>
        </div>

        <div class="heatmap-row" style="margin-top: 10px; margin-bottom: 30px;">
            <div class="card" onclick="showModal('summary')" style="flex: 1; text-align: center; border: 1px solid var(--border-color); display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 120px;">
                <div class="label" style="font-size: 14px; font-weight: bold; color: var(--text-color);">Discovery Report</div>
            </div>
            <div class="card" onclick="showModal('details')" style="flex: 1; text-align: center; border: 1px solid var(--border-color); display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 120px;">
                <div class="label" style="font-size: 14px; font-weight: bold; color: var(--text-color);">Topology Details</div>
            </div>
            <div class="card" onclick="showModal('nic_interfaces')" style="flex: 1; text-align: center; border: 1px solid var(--border-color); display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 120px;">
                <div class="label" style="font-size: 14px; font-weight: bold; color: var(--text-color);">NIC Interfaces</div>
            </div>
            <div class="card" onclick="showModal('switch_interfaces')" style="flex: 1; text-align: center; border: 1px solid var(--border-color); display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 120px;">
                <div class="label" style="font-size: 14px; font-weight: bold; color: var(--text-color);">Switch Interfaces</div>
            </div>
            <div class="card" onclick="showModal('rules')" style="flex: 1; text-align: center; border: 1px solid var(--border-color); display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 120px;">
                <div class="label" style="font-size: 14px; font-weight: bold; color: var(--text-color);">Fabric Rules</div>
            </div>
            <div class="card" onclick="showModal('graph')" style="flex: 1; text-align: center; border: 1px solid var(--border-color); display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 120px;">
                <div class="label" style="font-size: 14px; font-weight: bold; color: var(--text-color);">Fabric Graph</div>
            </div>
            <div class="card" onclick="showModal('validation')" style="flex: 1; text-align: center; border: 1px solid var(--border-color); display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 120px;">
                <div class="label" style="font-size: 14px; font-weight: bold; color: var(--text-color);">Validation Results</div>
            </div>
        </div>

    </div>

    <!-- Modal -->
    <div id="csvModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h2 id="modalTitle">Data Details</h2>
                <span class="close" onclick="closeModal()">&times;</span>
            </div>
            <div class="modal-body" id="modalBody">
                <p style="text-align: center; color: var(--text-muted);">Loading...</p>
            </div>
        </div>
    </div>

    <script>
        const nodes = {nodes_json};
        const links = {links_json};
        const railData = {rail_json};
        const railsList = {rails_list_json};
        const maxRailCount = {max_rail_count};
        const breakdownData = {breakdown_json};
        const csvData = {csv_data_json};
        const mdData = {md_data_json};
        const tempThreshold = {temp_threshold};  // Temperature threshold from fabric_rules.yaml

        // CSV Modal Functions
        function showModal(type) {{
            const modal = document.getElementById('csvModal');
            const modalTitle = document.getElementById('modalTitle');
            const modalBody = document.getElementById('modalBody');

            modal.style.display = 'block';

            const titles = {{
                'devices': 'Device Inventory',
                'links': 'Link Details',
                'issues': 'All Issues',
                'critical': 'Critical Issues',
                'warnings': 'Warnings',
                'port_errors': 'Port Error Details',
                'health_score': 'Health Score Breakdown',
                'summary': 'Discovery Report',
                'details': 'Topology Details',
                'validation': 'Validation Results',
                'rules': 'Fabric Rules',
                'nic_interfaces': 'NIC Interfaces',
                'switch_interfaces': 'Switch Interfaces',
                'graph': 'Fabric Graph'
            }};

            modalTitle.textContent = titles[type] || 'Data Details';
            modalBody.innerHTML = '<p style="text-align: center; color: var(--text-muted);">Loading...</p>';

            // Use embedded data
            setTimeout(() => {{
                if (['summary', 'details', 'validation', 'rules'].includes(type)) {{
                    if (mdData[type]) {{
                        modalBody.innerHTML = `<div class="markdown-content">${{marked.parse(mdData[type])}}</div>`;
                    }} else {{
                        modalBody.innerHTML = '<p style="color: var(--text-muted);">Report not available</p>';
                    }}
                }} else if (type === 'graph') {{
                    modalBody.innerHTML = `
                        <div style="display:flex; gap:8px; justify-content:center; margin-bottom:10px;">
                            <button onclick="zoomGraph(1.2)" style="padding:6px 10px; cursor:pointer; border:1px solid var(--border-color); background:var(--card-bg); color:var(--text-color); border-radius:4px;">+</button>
                            <button onclick="zoomGraph(0.8)" style="padding:6px 10px; cursor:pointer; border:1px solid var(--border-color); background:var(--card-bg); color:var(--text-color); border-radius:4px;">-</button>
                            <button onclick="resetGraphZoom()" style="padding:6px 10px; cursor:pointer; border:1px solid var(--border-color); background:var(--card-bg); color:var(--text-color); border-radius:4px;">Reset</button>
                            <a href="fabric_topology.png" download style="padding:6px 10px; text-decoration:none; border:1px solid var(--border-color); background:var(--card-bg); color:var(--text-color); border-radius:4px;">Download</a>
                        </div>
                        <div style="text-align:center; overflow:auto; width:100%; height:100%; max-height:100%;">
                            <img id="fabricGraphImage" src="fabric_topology.png" alt="Fabric Graph" style="display:block; width: 100%; height: 100%; max-height: 100%; object-fit: contain; transform-origin: top center; transform: scale(1);" />
                        </div>
                    `;
                }} else if (type === 'critical' || type === 'warnings') {{
                    // Combine filtered Issues + Links
                    const severity = type === 'critical' ? 'Critical' : 'Warning';
                    const linkStatus = type === 'critical' ? 'critical' : 'warning';
                    const icon = type === 'critical' ? '❌' : '⚠️';

                    let contentFound = false;
                    let html = '';

                    // 1. High-Level Issues (from CSV)
                    let filteredIssues = [];
                    if (csvData['issues']) {{
                        filteredIssues = csvData['issues'].filter(row => {{
                           // Flexible matching: check Severity column OR icon in Description
                           const s = row['Severity'] || '';
                           const d = row['Description'] || ''; // Issue text
                           return s.includes(severity) || d.includes(icon) || (row['Issue_Type'] && row['Issue_Type'].includes(severity));
                        }});
                    }}

                    if (filteredIssues.length > 0) {{
                        html += `<h4>${{severity}} Validation Issues</h4>`;
                        html += arrayToTable(filteredIssues);
                        contentFound = true;
                    }}

                    // Link issues are sourced only from issues.csv

                    if (!contentFound) {{
                        html = '<p style="color: var(--text-muted);">No issues found in this category.</p>';
                    }}
                    modalBody.innerHTML = html;
                }} else if (csvData[type] && csvData[type].length > 0) {{
                    modalBody.innerHTML = arrayToTable(csvData[type]);
                }} else {{
                    modalBody.innerHTML = '<p style="color: var(--text-muted);">No data available</p>';
                }}
            }}, 100);
        }}

        function showContentModal(title, element) {{
            const modal = document.getElementById('csvModal');
            document.getElementById('modalTitle').textContent = title;
            const body = document.getElementById('modalBody');
            body.innerHTML = '';
            body.appendChild(element);
            modal.style.display = 'block';
        }}

        let graphZoom = 1;
        function updateGraphModalSize() {{
            const modalContent = document.querySelector('#csvModal .modal-content');
            const modalBody = document.querySelector('#csvModal .modal-body');
            if (!modalContent) return;
            if (graphZoom > 1) {{
                modalContent.style.maxHeight = '100vh';
                modalContent.style.height = '100vh';
                modalContent.style.width = '100%';
                modalContent.style.maxWidth = '100%';
                modalContent.style.margin = '0';
                modalContent.style.borderRadius = '0';
                if (modalBody) {{
                    modalBody.style.maxHeight = 'calc(100vh - 80px)';
                    modalBody.style.height = 'calc(100vh - 80px)';
                }}
            }} else {{
                modalContent.style.maxHeight = '95vh';
                modalContent.style.height = '';
                modalContent.style.width = '90%';
                modalContent.style.maxWidth = '1500px';
                modalContent.style.margin = '1% auto';
                modalContent.style.borderRadius = '12px';
                if (modalBody) {{
                    modalBody.style.maxHeight = 'calc(95vh - 100px)';
                    modalBody.style.height = '';
                }}
            }}
        }}
        function zoomGraph(factor) {{
            graphZoom = Math.max(0.2, Math.min(4, graphZoom * factor));
            const img = document.getElementById('fabricGraphImage');
            if (img) img.style.transform = 'scale(' + graphZoom + ')';
            updateGraphModalSize();
        }}
        function resetGraphZoom() {{
            graphZoom = 1;
            const img = document.getElementById('fabricGraphImage');
            if (img) img.style.transform = 'scale(1)';
            updateGraphModalSize();
        }}
        // Render Rail Balance Matrix
        function renderRailBalanceMatrix() {{
            if (!railData || railData.length === 0) {{
                document.getElementById('nic-heatmap').innerHTML = '<p style="color:var(--text-muted)">No rail data available</p>';
                document.getElementById('nic-stats').innerHTML = '';
                return;
            }}

            // Build Role Map for coloring
            const roleMap = {{}};
            if (typeof nodes !== 'undefined') {{
                nodes.forEach(n => {{ roleMap[n.id] = n.group; }});
            }}

            const leaves = railData.map(d => d.leaf);
            const rails = railsList;

            // Transposed Table: Columns = Leaves, Rows = Rails
            let html = '<table style="border-collapse: collapse; width: auto; font-size: 0.8em; border: 1px solid var(--border-color);">';

            // Header Row: "NIC / Leaf" then Leaves
            html += '<thead><tr>';
            html += '<th style="background: var(--th-bg); padding: 8px; text-align: left; border: 1px solid var(--border-color); min-width: 80px; z-index: 20;">NIC / Leaf</th>';

            leaves.forEach(leaf => {{
                const role = (roleMap[leaf] || 'unknown').toLowerCase();
                let color = 'var(--text-color)';

                if (role === 'leaf') {{
                    color = 'royalblue'; // RoyalBlue
                }} else if (['external', 'unknown', 'management'].some(t => role.includes(t))) {{
                    color = '#9ca3af'; // Grey
                }}

                html += '<th style="background: var(--th-bg); padding: 8px; vertical-align: bottom; height: 120px; border: 1px solid var(--border-color);"><div style="writing-mode: vertical-rl; transform: rotate(180deg); color: ' + color + '; width: 20px; white-space: nowrap; margin: 0 auto; font-weight: bold;">' + leaf + '</div></th>';
            }});
            html += '</tr></thead><tbody>';

            // Rows: Iterate Rails
            rails.forEach(r => {{
                html += '<tr>';
                html += '<td style="background: var(--th-bg); font-weight: bold; padding: 6px; color: var(--rail-text-color); border: 1px solid var(--border-color); text-align: center;">NIC ' + r + '</td>';

                // Cells: Iterate Leaves (Columns)
                railData.forEach(row => {{
                    const count = row['rail' + r] || 0;

                    let bg = '';
                    let text = 'var(--text-muted)';
                    let weight = 'normal';

                    if (count > 0) {{
                        const intensity = Math.min(count / maxRailCount, 1);
                         if (document.body.classList.contains('light-mode')) {{
                             bg = 'rgba(100, 116, 139, ' + (0.2 + (intensity * 0.8)) + ')';
                         }} else {{
                             bg = 'rgba(148, 163, 184, ' + (0.2 + (intensity * 0.7)) + ')';
                         }}
                        text = document.body.classList.contains('light-mode') ? '#fff' : '#000';
                        weight = 'bold';
                    }} else {{
                        text = 'rgba(128,128,128,0.2)';
                    }}

                    html += '<td style="background: ' + bg + '; color: ' + text + '; font-weight: ' + weight + '; text-align: center; border: 1px solid var(--border-color); padding: 6px; min-width: 30px;">' + count + '</td>';
                }});
                html += '</tr>';
            }});
            html += '</tbody></table>';

            document.getElementById('nic-heatmap').innerHTML = html;

            // Updated Stats Calculation (Dynamic)
            let balancedCount = 0;
            let imbalancedCount = 0;
            let totalHostLinks = 0;

            railData.forEach(row => {{
                const counts = rails.map(r => row['rail'+r] || 0).filter(v => v > 0);

                // Calculate total links
                counts.forEach(c => totalHostLinks += c);

                if (counts.length > 0) {{
                    const max = Math.max(...counts);
                    const min = Math.min(...counts);
                    // Heuristic: If spread is low and sufficient rails connected
                    if (max - min <= 1 && counts.length >= Math.min(rails.length, 4)) {{
                        balancedCount++;
                    }} else {{
                        imbalancedCount++;
                    }}
                }}
            }});

            document.getElementById('nic-stats').innerHTML = `
                <div>Balanced Leaves: ${{balancedCount}} | Imbalanced: ${{imbalancedCount}}</div>
                <div style="margin-top: 5px; color: var(--text-muted);">Total NIC Links: ${{totalHostLinks}}</div>
            `;

        }}
        function closeModal() {{
            document.getElementById('csvModal').style.display = 'none';
        }}

        // Close modal when clicking outside
        window.onclick = function(event) {{
            const modal = document.getElementById('csvModal');
            if (event.target == modal) {{
                closeModal();
            }}
        }}

        // Convert array of objects to HTML table
        function arrayToTable(data) {{
            if (!data || data.length === 0) return '<p>No data available</p>';

            const headers = Object.keys(data[0]);
            let html = '<table class="csv-table"><thead><tr>';

            // Header row
            headers.forEach(header => {{
                const displayHeader = header === 'Issue' ? 'Description' : header;
                html += `<th>${{displayHeader}}</th>`;
            }});
            html += '</tr></thead><tbody>';

            // Data rows (limit to first 1000 for performance)
            const maxRows = Math.min(data.length, 1000);
            for (let i = 0; i < maxRows; i++) {{
                html += '<tr>';
                headers.forEach(header => {{
                    const value = data[i][header] || '';
                    html += `<td>${{value}}</td>`;
                }});
                html += '</tr>';
            }}

            html += '</tbody></table>';

            if (data.length > 1000) {{
                html += `<p style="margin-top: 10px; color: var(--text-muted); font-style: italic;">Showing first 1000 rows of ${{data.length}} total</p>`;
            }}

            return html;
        }}

        // Theme Toggle
        function toggleTheme() {{
            document.body.classList.toggle('light-mode');
            const btn = document.getElementById('theme-toggle');
            if (document.body.classList.contains('light-mode')) {{
                btn.innerHTML = '&#9680;';  // Black circle (dark mode icon)
                btn.title = 'Switch to dark mode';
                updateGraphColors('#94a3b8');
            }} else {{
                btn.innerHTML = '&#9675;';  // White circle (light mode icon)
                btn.title = 'Switch to light mode';
                updateGraphColors('#64748b');
            }}
        }}

        // Render Breakdown
        const bdList = document.getElementById('breakdown-list');

        function createNeighborElement(n) {{
            // Calculate rollup status for neighbor level
            let neighborWorstStatus = 'green';
            n.ports.forEach(p => {{
                if (p.status_color === 'red') neighborWorstStatus = 'red';
                else if (p.status_color === 'yellow' && neighborWorstStatus !== 'red') neighborWorstStatus = 'yellow';
            }});

            // Neighbor Block
            const nBlock = document.createElement('details');
            nBlock.className = 'level-2';
            nBlock.style.cssText = "margin-bottom: 8px; padding-left: 10px;";

            const nSummary = document.createElement('summary');
            nSummary.style.cssText = "cursor: pointer; outline: none; margin-bottom: 5px; color: var(--text-color); display: flex; justify-content: space-between; align-items: center;";

            const neighborStatusDot = `<span style="display:inline-block; width:10px; height:10px; border-radius:50%; background-color:${{neighborWorstStatus === 'red' ? '#ef4444' : neighborWorstStatus === 'yellow' ? '#f59e0b' : '#10b981'}}; margin-left: 8px;" title="Worst status: ${{neighborWorstStatus}}"></span>`;

            // Consistent Grid Layout for alignment: [Name (Flex) | IP (140px) | Info (110px) | Status (40px)]
            const gridStyle = "display: grid; grid-template-columns: 1fr 140px 110px 40px; align-items: center; width: 100%; gap: 10px;";
            const ipStyle = "text-align: right; color: #c084fc; font-family: monospace; font-size: 0.9em;";
            const infoStyle = "text-align: right; font-size: 0.9em;";
            const dotStyle = "display: flex; justify-content: center;";

            nSummary.innerHTML = `
                <div style="${{gridStyle}}">
                    <div style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                        <strong>${{n.name}}</strong>
                        <span style="color: var(--text-muted); font-size: 0.85em;">(${{n.role}})</span>
                    </div>
                    <div style="${{ipStyle}}">${{n.mgmt_ip}}</div>
                    <div style="${{infoStyle}}">${{n.links}} links</div>
                    <div style="${{dotStyle}}">${{neighborStatusDot}}</div>
                </div>
            `;

            const nContent = document.createElement('div');
            nContent.style.cssText = "padding-left: 35px; font-size: 0.9em; color: var(--text-muted); margin-bottom: 10px;";

            // Port mapping pairs
            nContent.innerHTML = n.ports.map(p => {{
                let statusDot = `<span style="display:inline-block; width:10px; height:10px; border-radius:50%; background-color:${{p.status_color === 'red' ? '#ef4444' : p.status_color === 'yellow' ? '#f59e0b' : '#10b981'}};" title="Status: ${{p.status_color}}"></span>`;

                let displayHtml = p.label;
                if (p.type === 'host') {{
                    // Host Grid: [Name | IP | RDMA | Status]
                    displayHtml = `<div style="${{gridStyle}}">
                                    <div style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                                        <span style="color: #94a3b8;">${{p.dev}} :</span>
                                        <span style="color: #e2e8f0;">${{p.local}}</span>
                                        <span style="color: #94a3b8;"> &harr; ${{p.neighbor}} :</span>
                                        <span style="color: #e2e8f0;">${{p.remote}}</span>
                                    </div>
                                    <div style="${{ipStyle}}">${{p.ip}}</div>
                                    <div style="${{infoStyle}} color: #60a5fa;">${{p.rdma}}</div>
                                    <div style="${{dotStyle}}">${{statusDot}}</div>
                                </div>`;
                }} else {{
                    // Switch Grid: [Name | - | - | Status]
                    displayHtml = `<div style="${{gridStyle}}">
                                    <div style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                                        <span style="color: #94a3b8;">${{p.dev}} :</span>
                                        <span style="color: #e2e8f0;">${{p.local}}</span>
                                        <span style="color: #94a3b8;"> &harr; ${{p.neighbor}} :</span>
                                        <span style="color: #e2e8f0;">${{p.remote}}</span>
                                    </div>
                                    <div style="${{ipStyle}}"></div>
                                    <div style="${{infoStyle}}"></div>
                                    <div style="${{dotStyle}}">${{statusDot}}</div>
                                </div>`;
                }}

                if (p.details && Object.keys(p.details).length > 0) {{
                        const rows = Object.entries(p.details).map(([k, v]) => {{
                            if (typeof v === 'object' && v !== null) {{
                                // Nested object (e.g. Port Statistics)
                                const subRows = Object.entries(v).map(([sk, sv]) => {{
                                    // Check for various error conditions matching calculate_link_status_color
                                    const skUpper = sk.toUpperCase();
                                    const svStr = String(sv).toLowerCase();
                                    const numValue = parseInt(sv);

                                    // RED conditions: Errors, Drops, Bad packets, FEC Uncorr, Overruns, Link down
                                    const isRedMetric =
                                        skUpper.includes('ERR') ||          // RX_ERR, TX_ERR
                                        skUpper.includes('DRP') ||          // RX_DRP, TX_DRP, RxDrop, TxDrop
                                        skUpper.includes('DROP') ||         // Alternate spelling
                                        skUpper.includes('OVR') ||          // RX_OVR, TX_OVR, RxOvr, TxOvr
                                        skUpper.includes('BAD') ||          // TxBad, RxBad
                                        skUpper.includes('FEC UNCORR') ||   // FEC Uncorr errors
                                        skUpper.includes('UNCORR') ||       // Uncorrection errors
                                        skUpper.includes('ERROR') ||        // General errors
                                        skUpper.includes('DISCARD') ||      // Discards
                                        (skUpper.includes('LINK') && svStr === 'down') ||     // Link down
                                        (skUpper.includes('STATUS') && svStr === 'down');     // Status down

                                    // YELLOW conditions: Pause frames (warnings)
                                    const isYellowMetric =
                                        skUpper.includes('PAUSE');          // TxPause, RxPause

                                    // Temperature check (uses threshold from fabric_rules.yaml)
                                    // Extract numeric value from temperature strings like "52C", "52.5508C", or "52"
                                    const isTempError = skUpper.includes('TEMPERATURE') && (() => {{
                                        const tempStr = String(sv).replace(/[^0-9.]/g, '');
                                        const tempVal = parseFloat(tempStr);
                                        return !isNaN(tempVal) && tempVal > tempThreshold;
                                    }})();

                                    // Speed check (not 400G/400000)
                                    const isSpeedError = skUpper.includes('SPEED') &&
                                        !svStr.includes('400') &&
                                        svStr !== 'n/a' &&
                                        svStr !== 'unknown' &&
                                        svStr !== '';

                                    // Determine if this row has an error (non-zero value for numeric metrics)
                                    const hasRedError = isRedMetric && !isNaN(numValue) && numValue > 0;
                                    const hasYellowWarning = isYellowMetric && !isNaN(numValue) && numValue > 0;
                                    const hasLinkError = (skUpper.includes('LINK') || skUpper.includes('STATUS')) &&
                                        (svStr === 'down' || svStr === 'inactive');

                                    // Set color based on condition
                                    let textColor = 'var(--text-color)';
                                    let fontWeight = 'normal';

                                    if (hasRedError || isSpeedError || hasLinkError) {{
                                        textColor = 'red';
                                        fontWeight = 'bold';
                                    }} else if (hasYellowWarning || isTempError) {{
                                        textColor = '#f59e0b';  // Orange/yellow for warnings (Temperature, Pause)
                                        fontWeight = 'bold';
                                    }}

                                    return `<div style="margin-left: 10px; font-size: 0.95em; display: flex; justify-content: space-between; border-bottom: 1px solid rgba(128,128,128,0.2); padding: 2px 0; color: ${{textColor}}; font-weight: ${{fontWeight}};"><span style="opacity: 0.7">${{sk}}</span> <span>${{sv}}</span></div>`;
                                }});

                                // Special handling to add RxOk/TxOk if they exist in this object but weren't fully iterated or just to ensure position
                                if ('frames_rx_ok' in v && !subRows.some(r => r.includes('>frames_rx_ok<'))) {{
                                    const rxVal = v['frames_rx_ok'];
                                    subRows.unshift(`<div style="margin-left: 10px; font-size: 0.95em; display: flex; justify-content: space-between; border-bottom: 1px solid rgba(128,128,128,0.2); padding: 2px 0; color: var(--text-color); font-weight: normal;"><span style="opacity: 0.7">RxOk (frames_rx_ok)</span> <span>${{rxVal}}</span></div>`);
                                }}
                                if ('frames_tx_ok' in v && !subRows.some(r => r.includes('>frames_tx_ok<'))) {{
                                    const txVal = v['frames_tx_ok'];
                                    subRows.unshift(`<div style="margin-left: 10px; font-size: 0.95em; display: flex; justify-content: space-between; border-bottom: 1px solid rgba(128,128,128,0.2); padding: 2px 0; color: var(--text-color); font-weight: normal;"><span style="opacity: 0.7">TxOk (frames_tx_ok)</span> <span>${{txVal}}</span></div>`);
                                }}

                                const subRowsHtml = subRows.join('');
                                return `<div style="margin-top: 8px; margin-bottom: 8px;">
                                        <details open>
                                            <summary style="opacity: 0.9; color: var(--text-color); font-weight: bold; cursor: pointer; outline: none;">${{k}}</summary>
                                            <div style="background: rgba(128,128,128,0.1); border-radius: 4px; padding: 8px; margin-top: 4px; color: var(--text-color); font-family: monospace;">${{subRowsHtml}}</div>
                                        </details>
                                        </div>`;
                            }}
                            // For non-object values (simple key-value pairs like "Alias", "Temperature", etc.)
                            // Check if this is a temperature field that should be highlighted in red
                            let displayKey = k;
                            if (k === 'Temperature') {{
                                displayKey = 'Transceiver Temperature';
                            }}

                            const isTemp = k.toUpperCase().includes('TEMPERATURE');
                            let fieldColor = 'var(--text-color)';
                            let fieldWeight = 'normal';

                            if (isTemp) {{
                                const tempStr = String(v).replace(/[^0-9.]/g, '');
                                const tempVal = parseFloat(tempStr);
                                if (!isNaN(tempVal) && tempVal > tempThreshold) {{
                                    fieldColor = '#f59e0b';  // Orange/yellow for warning
                                    fieldWeight = 'bold';
                                }}
                            }}

                            return `<div style="margin-bottom: 2px; color: ${{fieldColor}}; font-weight: ${{fieldWeight}};"><strong style="opacity: 0.8">${{displayKey}}:</strong> ${{v}}</div>`;
                        }}).join('');
                        const detailBlock = `<div style="padding: 8px 12px; background: rgba(128,128,128,0.1); border-left: 2px solid var(--border-color); margin-top: 4px; border-radius: 4px; font-size: 0.95em; color: var(--text-color); font-family: monospace;">${{rows}}</div>`;
                        return `<details class="level-3" style="margin-bottom: 4px;">
                                    <summary style="display: flex; align-items: center; cursor: pointer; outline: none; padding: 2px 0; width: 100%; list-style: none;">
                                        <span class="custom-marker">&#9654;</span>
                                        ${{displayHtml}}
                                    </summary>
                                    ${{detailBlock}}
                                </details>`;
                }} else {{
                        return `<div style="padding: 2px 0; width: 100%;">${{displayHtml}}</div>`;
                }}
            }}).join('');

            nBlock.appendChild(nSummary);
            nBlock.appendChild(nContent);
            return nBlock;
        }}

        function createDeviceElement(dev) {{
            // Calculate rollup status for device level
            let devWorstStatus = 'green';
            dev.neighbors.forEach(n => {{
                n.ports.forEach(p => {{
                    if (p.status_color === 'red') devWorstStatus = 'red';
                    else if (p.status_color === 'yellow' && devWorstStatus !== 'red') devWorstStatus = 'yellow';
                }});
            }});

            const details = document.createElement('details');
            details.className = 'level-1';
            details.style.cssText = "margin-bottom: 8px; border: 1px solid var(--border-color); border-radius: 6px; overflow: hidden;";

            const summary = document.createElement('summary');
            summary.style.cssText = "padding: 12px 15px; background: var(--th-bg); cursor: pointer; display: flex; align-items: center; justify-content: space-between; outline: none;";

            const devStatusDot = `<span style="display:inline-block; width:12px; height:12px; border-radius:50%; background-color:${{devWorstStatus === 'red' ? '#ef4444' : devWorstStatus === 'yellow' ? '#f59e0b' : '#10b981'}}; margin-left: 8px;" title="Worst status: ${{devWorstStatus}}"></span>`;

            // Consistent Grid Layout
            const gridStyle = "display: grid; grid-template-columns: 1fr 140px 110px 40px; align-items: center; width: 100%; gap: 10px;";
            const ipStyle = "text-align: right; color: #c084fc; font-family: monospace; font-size: 0.9em;";
            const infoStyle = "text-align: right; font-weight: 600; font-size: 0.9em;";
            const dotStyle = "display: flex; justify-content: center;";

            summary.innerHTML = `
                <div style="${{gridStyle}}">
                    <div style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                        <strong>${{dev.device}}</strong>
                        <span style="font-size: 0.85em; opacity: 0.8; margin-left: 8px; background: rgba(0,0,0,0.1); padding: 2px 6px; border-radius: 4px;">${{dev.role}}</span>
                    </div>
                    <div style="${{ipStyle}}">${{dev.mgmt_ip}}</div>
                    <div style="${{infoStyle}}">${{dev.total}} Links</div>
                    <div style="${{dotStyle}}">${{devStatusDot}}</div>
                </div>
            `;

            const content = document.createElement('div');
            content.style.cssText = "padding: 15px; background: var(--card-bg); border-top: 1px solid var(--border-color);";

            dev.neighbors.forEach(n => {{
                content.appendChild(createNeighborElement(n));
            }});

            details.appendChild(summary);
            details.appendChild(content);
            return details;
        }}

        breakdownData.forEach(dev => {{
            bdList.appendChild(createDeviceElement(dev));
        }});

        // Progressive Multi-level Expand/Collapse Functions
        let currentExpandLevel = 0; // Track current expansion depth

        function expandAll() {{
            currentExpandLevel++;

            if (currentExpandLevel === 1) {{
                // First click: expand level-1 (devices)
                const level1 = document.querySelectorAll('details.level-1');
                level1.forEach(el => el.open = true);
            }} else if (currentExpandLevel === 2) {{
                // Second click: expand level-2 (neighbors)
                const level2 = document.querySelectorAll('details.level-2');
                level2.forEach(el => el.open = true);
            }} else {{
                // Third+ click: expand level-3 (port details)
                const level3 = document.querySelectorAll('details.level-3');
                level3.forEach(el => el.open = true);
                currentExpandLevel = 3; // Cap at level 3
            }}
        }}

        function collapseAll() {{
            if (currentExpandLevel === 0) {{
                // Already fully collapsed, do nothing
                return;
            }}

            if (currentExpandLevel === 3) {{
                // First collapse: close level-3 (port details)
                const level3 = document.querySelectorAll('details.level-3');
                level3.forEach(el => el.open = false);
                currentExpandLevel = 2;
            }} else if (currentExpandLevel === 2) {{
                // Second collapse: close level-2 (neighbors)
                const level2 = document.querySelectorAll('details.level-2');
                level2.forEach(el => el.open = false);
                currentExpandLevel = 1;
            }} else if (currentExpandLevel === 1) {{
                // Third collapse: close level-1 (devices)
                const level1 = document.querySelectorAll('details.level-1');
                level1.forEach(el => el.open = false);
                currentExpandLevel = 0;
            }}
        }}

        // D3 Network Graph
        const width = document.getElementById('network-graph').clientWidth;
        const height = 600;

        const svg = d3.select("#network-graph").append("svg")
            .attr("width", width)
            .attr("height", height);

        const simulation = d3.forceSimulation(nodes)
            .force("link", d3.forceLink(links).id(d => d.id).distance(100))
            .force("charge", d3.forceManyBody().strength(-300))
            .force("center", d3.forceCenter(width / 2, height / 2))
            .force("collision", d3.forceCollide().radius(20));

        const link = svg.append("g")
            .selectAll("line")
            .data(links)
            .join("line")
            .attr("stroke", d => {{
               if(d.health === 'critical') return '#ef4444';  // Red for critical
               if(d.health === 'warning') return '#f59e0b';   // Orange for warning
               if(d.health === 'unknown') return '#9ca3af';   // Gray for unknown
               if(d.health === 'ignored') return '#6b7280';   // Gray for ignored
               return '#6b7280';  // Default gray
            }})
            .attr("stroke-width", d => {{
               if(d.health === 'critical') return 3;          // Thick for critical
               if(d.health === 'warning') return 3;           // Thick for warning
               if(d.health === 'unknown' || d.health === 'ignored') return 0.5;  // Thin for unknown/ignored
               return 1;  // Normal for healthy/warning
            }})
            .attr("stroke-dasharray", d => {{
               if(d.health === 'unknown') return "5,5";
               if(d.health === 'ignored') return "none";  // Solid line for ignored
               return "none";
            }})
            .attr("stroke-opacity", 0.6)
            .style("cursor", "pointer")
            .on("click", (event, d) => {{
                // Find source device
                const sId = typeof d.source === 'object' ? d.source.id : d.source;
                const tId = typeof d.target === 'object' ? d.target.id : d.target;

                const sDev = breakdownData.find(x => x.device === sId);
                const tDev = breakdownData.find(x => x.device === tId);

                const div = document.createElement('div');
                div.innerHTML = `<p style="margin-bottom:15px; text-align:center;">Link Details: <strong>${{sId}}</strong> &harr; <strong>${{tId}}</strong></p>`;

                if(sDev) {{
                    const n = sDev.neighbors.find(x => x.name === tId);
                    if(n) {{
                        const el = createNeighborElement(n);
                        el.open = true; // Expand
                        el.querySelectorAll('details').forEach(d => d.open = true);
                        const label = document.createElement('div');
                        label.innerHTML = `<strong>${{sId}} View:</strong>`;
                        label.style.marginBottom = "5px";
                        div.appendChild(label);
                        div.appendChild(el);
                    }}
                }}

                if(tDev) {{
                    const n = tDev.neighbors.find(x => x.name === sId);
                    if(n) {{
                        const el = createNeighborElement(n);
                        el.open = true;
                        el.querySelectorAll('details').forEach(d => d.open = true);
                        const label = document.createElement('div');
                        label.innerHTML = `<strong style="display:block; margin-top:15px; margin-bottom:5px;">${{tId}} View:</strong>`;
                        div.appendChild(label);
                        div.appendChild(el);
                    }}
                }}

                showContentModal('Link Interaction Details', div);
            }});

        // Calculate Critical Nodes (Red Status)
        const criticalNodes = new Set();
        if(csvData['port_errors']) {{
             csvData['port_errors'].forEach(e => criticalNodes.add(e.Device));
        }}

        const node = svg.append("g")
            .selectAll("circle")
            .data(nodes)
            .join("circle")
            .attr("r", 10 )
            .attr("fill", d => {{
                if(d.group === 'host') return '#00c2de';
                if(d.group === 'leaf') return 'royalblue';
                if(d.group === 'spine') return '#7c4dff';
                if(d.group === 'superspine') return '#ba55d3';
                return 'transparent';
            }})
            .attr("stroke", d => {{
                if(criticalNodes.has(d.id)) return '#ef4444';
                if(['host', 'leaf', 'spine', 'superspine'].includes(d.group)) return '#ffffff';
                return '#707070';
            }})
            .attr("stroke-width", d => {{
              if(criticalNodes.has(d.id)) return 3;
              if(['host', 'leaf', 'spine', 'superspine'].includes(d.group)) return 0;
              return 1;
            }})
            .attr("stroke-dasharray", d => {{
               // Only apply dashed border to nodes with RED status (port errors)
               //if(criticalNodes.has(d.id)) return "3,2";
               return "none";
            }})
            .style("cursor", "pointer")
            .on("click", (event, d) => {{
                const dev = breakdownData.find(x => x.device === d.id);
                if(dev) {{
                    const el = createDeviceElement(dev);
                    el.open = true; // Expand main device
                    showContentModal(dev.device + ' Details', el);
                }} else {{
                    showContentModal(d.id, document.createTextNode('No details available for this node.'));
                }}
            }})
            .call(d3.drag()
                .on("start", dragstarted)
                .on("drag", dragged)
                .on("end", dragended));

        node.append("title").text(d => d.id + "\\nRole: " + d.group);

        const labels = svg.append("g")
            .selectAll("text")
            .data(nodes)
            .join("text")
            .text(d => d.id)
            .attr("font-size", 10)
            .attr("dx", 12)
            .attr("dy", 4)
            .attr("fill", "#e2e8f0"); // Default text color

        function updateGraphColors(linkColor) {{
            // Update link color for non-critical links
            link.attr("stroke", d => {{
               if(d.health === 'critical') return '#ef4444';  // Red for critical
               if(d.health === 'warning') return '#f59e0b';  // Orange for warning
               if(d.health === 'unknown') return '#9ca3af';  // Gray for unknown
               if(d.health === 'ignored') return '#6b7280';  // Gray for ignored (excepted hosts)
               return linkColor;  // Green for healthy
            }});

            // Update label text color based on mode
            const textColor = document.body.classList.contains('light-mode') ? '#334155' : '#e2e8f0';
            labels.attr("fill", textColor);
        }}

        simulation.on("tick", () => {{
            link
                .attr("x1", d => d.source.x)
                .attr("y1", d => d.source.y)
                .attr("x2", d => d.target.x)
                .attr("y2", d => d.target.y);
            node
                .attr("cx", d => d.x)
                .attr("cy", d => d.y);
            labels
                .attr("x", d => d.x)
                .attr("y", d => d.y);
        }});

        function dragstarted(event) {{
            if (!event.active) simulation.alphaTarget(0.3).restart();
            event.subject.fx = event.subject.x;
            event.subject.fy = event.subject.y;
        }}

        function dragged(event) {{
            event.subject.fx = event.x;
            event.subject.fy = event.y;
        }}

        function dragended(event) {{
            if (!event.active) simulation.alphaTarget(0);
            event.subject.fx = null;
            event.subject.fy = null;
        }}


        // Render Connectivity Matrix
        function renderConnectivityMatrix() {{
            // Filter switch nodes only (exclude hosts)
            const matrixNodes = nodes.filter(n => ['spine', 'superspine', 'leaf'].includes(n.group));

            // Stats Calculations
            const ssCount = matrixNodes.filter(n => n.group === 'superspine').length;
            const sCount = matrixNodes.filter(n => n.group === 'spine').length;
            const lCount = matrixNodes.filter(n => n.group === 'leaf').length;

            // Calculate total switch-to-switch links
            let totalSwitchLinks = 0;
            links.forEach(l => {{
                const sType = typeof l.source === 'object' ? l.source.group : nodes.find(n => n.id === l.source)?.group;
                const tType = typeof l.target === 'object' ? l.target.group : nodes.find(n => n.id === l.target)?.group;
                if (['spine', 'superspine', 'leaf'].includes(sType) && ['spine', 'superspine', 'leaf'].includes(tType)) {{
                    totalSwitchLinks++;
                }}
            }});

            // Update Stats UI
            document.getElementById('switch-stats').innerHTML = `
                <div>SuperSpine: ${{ssCount}} | Spine: ${{sCount}} | Leaf: ${{lCount}}</div>
                <div style="margin-top: 5px; color: var(--text-muted);">Total Switch Links: ${{totalSwitchLinks}}</div>
            `;

            // Sort: Superspine -> Spine -> Leaf -> Alphabetical
            const roleOrder = {{'superspine': 1, 'spine': 2, 'leaf': 3}};
            matrixNodes.sort((a, b) => {{
                if (roleOrder[a.group] !== roleOrder[b.group]) return roleOrder[a.group] - roleOrder[b.group];
                return a.id.localeCompare(b.id);
            }});

            // Initialize matrix
            const matrix = {{}};
            matrixNodes.forEach(row => {{
                matrix[row.id] = {{}};
                matrixNodes.forEach(col => {{
                    matrix[row.id][col.id] = 0;
                }});
            }});

            // Count links
            links.forEach(l => {{
                const s = typeof l.source === 'object' ? l.source.id : l.source;
                const t = typeof l.target === 'object' ? l.target.id : l.target;

                // Only count if both ends are in our switch list
                if (matrix[s] && matrix[s][t] !== undefined) matrix[s][t]++;
                if (matrix[t] && matrix[t][s] !== undefined) matrix[t][s]++;
            }});

            // Generate HTML Table
            let html = '<table style="border-collapse: collapse; width: auto; font-size: 0.8em; border: 1px solid var(--border-color);">';

            // Header Row: "Switch / Switch" then Switches
            html += '<thead><tr>';
            html += '<th style="background: var(--th-bg); padding: 8px; text-align: left; border: 1px solid var(--border-color); min-width: 80px; z-index: 20;">Switch / Switch</th>';
            matrixNodes.forEach(n => {{
                let color = n.group === 'superspine' ? '#ba55d3' : n.group === 'spine' ? '#7c4dff' : 'royalblue';
                html += '<th style="background: var(--th-bg); padding: 8px; vertical-align: bottom; border: 1px solid var(--border-color); height: 120px;"><div style="writing-mode: vertical-rl; transform: rotate(180deg); color: ' + color + '; width: 20px; white-space: nowrap; margin: 0 auto; font-weight: bold;">' + n.id + '</div></th>';
            }});
            html += '</tr></thead><tbody>';

            // Rows
            matrixNodes.forEach(row => {{
                let rowColor = row.group === 'superspine' ? '#ba55d3' : row.group === 'spine' ? '#7c4dff' : 'royalblue';
                html += '<tr><td style="background: var(--th-bg); font-weight: bold; padding: 6px; color: ' + rowColor + '; border: 1px solid var(--border-color); white-space: nowrap;">' + row.id + '</td>';

                matrixNodes.forEach(col => {{
                    const count = matrix[row.id][col.id];
                    let bg = '';
                    let text = 'var(--text-muted)';
                    let weight = 'normal';

                    if (row.id === col.id) {{
                        bg = 'rgba(128,128,128,0.1)';
                        text = 'transparent';
                    }} else if (count > 0) {{
                        // Heatmap intensity
                        const intensity = Math.min(count / 12, 1);
                        if (document.body.classList.contains('light-mode')) {{
                             bg = 'rgba(100, 116, 139, ' + (0.2 + (intensity * 0.8)) + ')';
                        }} else {{
                             bg = 'rgba(148, 163, 184, ' + (0.2 + (intensity * 0.7)) + ')';
                        }}
                        text = document.body.classList.contains('light-mode') ? '#fff' : '#000';
                        weight = 'bold';
                    }} else {{
                        text = 'rgba(128,128,128,0.2)';
                    }}

                    const cellContent = row.id === col.id ? '·' : (count > 0 ? count : '·');
                    html += '<td style="background: ' + bg + '; color: ' + text + '; font-weight: ' + weight + '; text-align: center; border: 1px solid var(--border-color); padding: 4px; min-width: 25px;">' + cellContent + '</td>';
                }});
                html += '</tr>';
            }});
            html += '</tbody></table>';

            document.getElementById('connectivity-matrix').innerHTML = html;
        }}

        // Render Host Connectivity Matrix
        function renderHostConnectivityMatrix() {{
            const hostNodes = nodes.filter(n => n.group === 'host');
            const leafNodes = nodes.filter(n => n.group === 'leaf');

            // Sort
            const numericHostSort = (a, b) => {{
                const aMatch = String(a.id).match(/^([^0-9]*)(\d+)?(.*)$/);
                const bMatch = String(b.id).match(/^([^0-9]*)(\d+)?(.*)$/);
                const aPrefix = (aMatch && aMatch[1]) ? aMatch[1] : String(a.id);
                const bPrefix = (bMatch && bMatch[1]) ? bMatch[1] : String(b.id);
                if (aPrefix !== bPrefix) return aPrefix.localeCompare(bPrefix);
                const aNum = aMatch && aMatch[2] ? parseInt(aMatch[2], 10) : -1;
                const bNum = bMatch && bMatch[2] ? parseInt(bMatch[2], 10) : -1;
                if (aNum !== bNum) return aNum - bNum;
                const aRest = aMatch && aMatch[3] ? aMatch[3] : '';
                const bRest = bMatch && bMatch[3] ? bMatch[3] : '';
                return aRest.localeCompare(bRest);
            }};
            hostNodes.sort(numericHostSort);
            leafNodes.sort((a, b) => a.id.localeCompare(b.id));

            // Stats
            const hostCount = hostNodes.length;
            let totalHostLinks = 0;
            const linksPerHost = {{}}; // Map host -> link count

            links.forEach(l => {{
                const sId = typeof l.source === 'object' ? l.source.id : l.source;
                const tId = typeof l.target === 'object' ? l.target.id : l.target;

                const sGroup = typeof l.source === 'object' ? l.source.group : nodes.find(n => n.id === sId)?.group;
                const tGroup = typeof l.target === 'object' ? l.target.group : nodes.find(n => n.id === tId)?.group;

                if ((sGroup === 'host' && tGroup === 'leaf') || (sGroup === 'leaf' && tGroup === 'host')) {{
                    totalHostLinks++;
                    const hostName = sGroup === 'host' ? sId : tId;
                    linksPerHost[hostName] = (linksPerHost[hostName] || 0) + 1;
                }}
            }});

            const avgLinks = Math.round(totalHostLinks / (hostCount || 1));

            // Update Stats UI
            document.getElementById('host-stats').innerHTML = `
                <div>Nodes: ${{hostCount}} | Links Per Node: ${{avgLinks}}</div>
                <div style="margin-top: 5px; color: var(--text-muted);">Total Host Links: ${{totalHostLinks}}</div>
            `;

            // Initialize Matrix
            const matrix = {{}};
            hostNodes.forEach(row => {{
                matrix[row.id] = {{}};
                leafNodes.forEach(col => {{
                    matrix[row.id][col.id] = 0;
                }});
            }});

            // Count Links
            links.forEach(l => {{
                const sId = typeof l.source === 'object' ? l.source.id : l.source;
                const tId = typeof l.target === 'object' ? l.target.id : l.target;

                if (matrix[sId] && matrix[sId][tId] !== undefined) matrix[sId][tId]++;
                if (matrix[tId] && matrix[tId][sId] !== undefined) matrix[tId][sId]++;
            }});

            // Generate HTML
            let html = '<table style="border-collapse: collapse; width: auto; font-size: 0.8em; border: 1px solid var(--border-color);">';

            // Header Row: "Host / Leaf" then Leaves
            html += '<thead><tr>';
            html += '<th style="background: var(--th-bg); padding: 8px; text-align: left; border: 1px solid var(--border-color); min-width: 80px; z-index: 20;">Host / Leaf</th>';
            leafNodes.forEach(n => {{
                html += '<th style="background: var(--th-bg); padding: 8px; vertical-align: bottom; border: 1px solid var(--border-color); height: 120px;"><div style="writing-mode: vertical-rl; transform: rotate(180deg); color: royalblue; width: 20px; white-space: nowrap; margin: 0 auto; font-weight: bold;">' + n.id + '</div></th>';
            }});
            html += '</tr></thead><tbody>';

            // Rows
            hostNodes.forEach(row => {{
                html += '<tr><td style="background: var(--th-bg); font-weight: bold; padding: 6px; color: #00c2de; border: 1px solid var(--border-color); white-space: nowrap;">' + row.id + '</td>';

                leafNodes.forEach(col => {{
                    const count = matrix[row.id][col.id];
                    let bg = '';
                    let text = 'var(--text-muted)';
                    let weight = 'normal';

                    if (count > 0) {{
                        const intensity = Math.min(count / 4, 1); // Hosts usually have fewer links
                        if (document.body.classList.contains('light-mode')) {{
                             bg = 'rgba(100, 116, 139, ' + (0.2 + (intensity * 0.8)) + ')';
                         }} else {{
                             bg = 'rgba(148, 163, 184, ' + (0.2 + (intensity * 0.7)) + ')';
                         }}
                        text = document.body.classList.contains('light-mode') ? '#fff' : '#000';
                        weight = 'bold';
                    }} else {{
                        text = 'rgba(128,128,128,0.2)';
                    }}

                    const cellContent = count > 0 ? count : '·';
                    html += '<td style="background: ' + bg + '; color: ' + text + '; font-weight: ' + weight + '; text-align: center; border: 1px solid var(--border-color); padding: 4px; min-width: 25px;">' + cellContent + '</td>';
                }});
                html += '</tr>';
            }});
            html += '</tbody></table>';

            document.getElementById('host-matrix').innerHTML = html;
        }}

        // Initial render
        renderConnectivityMatrix();
        renderHostConnectivityMatrix();
        renderRailBalanceMatrix();

        // Re-render on theme toggle
        const originalToggle = toggleTheme;
        toggleTheme = function() {{
             originalToggle();
             renderConnectivityMatrix();
             renderHostConnectivityMatrix();
             renderRailBalanceMatrix();
        }}
    </script>
</body>
</html>
"""
    with open(path, 'w') as f:
        f.write(html)

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description='Generate Fabric Dashboard HTML')
    parser.add_argument('--input', required=True, help='Path to fabric_topology.json')
    parser.add_argument('--output-dir', required=True, help='Output directory for dashboard')
    args = parser.parse_args()

    # Load topology data
    with open(args.input, 'r') as f:
        topology_data = json.load(f)

    # Extract required data from topology JSON
    devices = topology_data.get('devices', {})
    links = topology_data.get('links', [])
    summary = topology_data.get('summary', {
        'critical': 0,
        'warnings': 0,
        'healthy_links': 0,
        'healthy_percentage': 100.0
    })
    leaf_rail_map = topology_data.get('leaf_rail_map', {})
    port_errors = topology_data.get('port_errors', [])
    port_errors_count = len(port_errors)

    # Load host_exceptions from config/fabric_rules.yaml to filter summary stats
    host_exceptions = []
    config_rules_path = os.path.join(os.path.dirname(args.output_dir), '..', 'config', 'fabric_rules.yaml')
    config_rules_path = os.path.abspath(config_rules_path)
    rules_path = config_rules_path if os.path.exists(config_rules_path) else os.path.join(args.output_dir, 'fabric_rules.yaml')

    if os.path.exists(rules_path):
        try:
            with open(rules_path, 'r') as f:
                rules = yaml.safe_load(f) or {}
                exceptions = rules.get('validation_rules', {}).get('host_exceptions', [])
                if isinstance(exceptions, list):
                    host_exceptions = exceptions
                elif isinstance(exceptions, dict):
                    host_exceptions = list(exceptions.keys())
                print(f"Loaded {len(host_exceptions)} host exceptions for dashboard filtering: {host_exceptions}")
        except Exception as e:
            print(f"Warning: Could not load host_exceptions: {e}")

    # Filter summary issues to exclude host_exceptions
    if host_exceptions and 'issues' in summary:
        original_issues = summary.get('issues', [])
        filtered_issues = []

        for issue in original_issues:
            skip_issue = False
            for host in host_exceptions:
                if host in str(issue):
                    skip_issue = True
                    break
            if not skip_issue:
                filtered_issues.append(issue)

        summary['issues'] = filtered_issues
        print(f"Filtered summary: {len(filtered_issues)} issues (was {len(original_issues)} total issues)")

    # Issue counts should reflect issues.csv, not link health
    issues_critical, issues_warning = _count_issue_severity(args.output_dir)
    summary['critical'] = issues_critical
    summary['warnings'] = issues_warning

    # --------------------------------------------------------------------------
    # Strict Health Score Calculation (Matching fabric_report.py)
    # --------------------------------------------------------------------------

    # --------------------------------------------------------------------------
    # Strict Health Score Calculation (Link-Iterative)
    # --------------------------------------------------------------------------
    # Instead of relying on potentially incomplete 'summary' stats from discovery,
    # we iterate every link and apply the centralized status logic (Red/Yellow/Green).
    # This aligns the Health Score with the Graph visual state.

    recalc_critical = 0
    recalc_warning = 0
    recalc_healthy = 0
    recalc_ignored = 0

    # Track ignored IDs to prevent double counting if needed
    ignored_ids = set()

    for l in links:
        # 1. Check for Host Exception (Ignored)
        s_id = l.get('source', '')
        t_id = l.get('target', '')
        if isinstance(s_id, dict): s_id = s_id.get('id', '')
        if isinstance(t_id, dict): t_id = t_id.get('id', '')

        is_ignored = False
        if host_exceptions:
            if any(ex in str(s_id) or ex in str(t_id) for ex in host_exceptions):
                is_ignored = True
                recalc_ignored += 1
                ignored_ids.add(l.get('id'))

        # 2. Determine Link Status
        if is_ignored:
            continue

        color = calculate_link_status_color(l, rules)

        if color == 'red':
            recalc_critical += 1
        elif color == 'yellow':
            recalc_warning += 1
        else:
            recalc_healthy += 1

    # Update Summary with Recalculated Link Stats (separate from issues)
    summary['link_critical'] = recalc_critical
    summary['link_warnings'] = recalc_warning
    summary['ignored_links'] = recalc_ignored
    summary['healthy_links'] = recalc_healthy

    total_active_links = recalc_healthy + recalc_warning + recalc_critical

    if total_active_links > 0:
        summary['healthy_percentage'] = (recalc_healthy / total_active_links) * 100
    else:
        summary['healthy_percentage'] = 0.0

    print(f"Recalculated Health Score: {summary['healthy_percentage']:.1f}% (Healthy: {recalc_healthy}, Warn: {recalc_warning}, Crit: {recalc_critical}, Ignored: {recalc_ignored})")

    # Generate dashboard
    print(f"Regenerating dashboard with validation report...")
    generate_enhanced_dashboard(devices, links, port_errors_count, summary, leaf_rail_map, args.output_dir)
    print(f"✓ Dashboard regenerated: {args.output_dir}/fabric_dashboard.html")
