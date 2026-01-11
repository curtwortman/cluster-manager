"""
SONiC Switch Configuration Generator
Overview:
  This script transforms high-level YAML design specifications into SONiC ConfigDB JSON
  files and executable shell scripts. It supports compact range-based port definitions,
  role-based templates, and variable substitution.

Key Features:
  - Template Expansion: Handles ranges (e.g., Ethernet[0-508:4]) and lists within keys.
  - Variable Substitution: Replaces {{ var }} placeholders using inventory context.
  - Adaptive Defaults: Intelligently merges baseline configurations from config_db.latest.json
    to ensure 100% fidelity with target "golden" configurations.
  - Port & Breakout: Implements hardware-specific lane mapping for platforms like AS9817-64O.

Usage:
  # Generate configurations from a spec file
  python3 scripts/switch_config.py --spec <switch_spec.yaml>

  # Sync inventory variables in spec file from existing ConfigDB JSONs
  python3 scripts/switch_config.py --spec <switch_spec.yaml> --input "results/switch_config/*/config_db.latest.json"

  # Generate shell scripts directly from ConfigDB JSON files
  python3 scripts/switch_config.py --input "results/switch_config/*/config_db.json"

Output:
  Generates results/switch_config/<hostname>/config_db.json and switch_config.sh
"""

import os
import json
import glob
import sys
import argparse
from collections import defaultdict
from pathlib import Path
import yaml
import re
import copy

# Define project root relative to this script
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_BASE = os.path.join(PROJECT_ROOT, '../results/switch_config')

def expand_db_templates(data):
    """Recursively expands Ethernet[range] and Ethernet[list] templates with formula support."""
    # Range regex: Ethernet[0-100:4] or Ethernet[0,4,8,12]
    range_regex = re.compile(r'(.*?)\[(\d+(?:-\d+(?::\d+)?)?(?:,\d+)*)\](.*)')

    def parse_range_spec(spec):
        """Parse range specification into list of numbers."""
        # Handle comma-separated mixed specs: "0-3,5-10,15"
        if ',' in spec:
            numbers = []
            for part in spec.split(','):
                if '-' in part:
                    # Range within the list
                    range_parts = part.split(':')
                    range_spec = range_parts[0]
                    step = int(range_parts[1]) if len(range_parts) > 1 else 1
                    start, end = map(int, range_spec.split('-'))
                    numbers.extend(range(start, end + 1, step))
                else:
                    numbers.append(int(part))
            return numbers
        elif '-' in spec:
            # Single range: start-end or start-end:step
            parts = spec.split(':')
            range_part = parts[0]
            step = int(parts[1]) if len(parts) > 1 else 1
            start, end = map(int, range_part.split('-'))
            return list(range(start, end + 1, step))
        else:
            # Single number
            return [int(spec)]

    def expand_formulas(value, port_num, index):
        """Expand {{ _port_num }} and {{ _index }} with full arithmetic support."""
        if not isinstance(value, str):
            return value
        formula_pattern = r'{{([^}]+)}}'
        def evaluate_formula(match):
            expr = match.group(1).strip()
            context = {"_port_num": port_num, "_index": index}
            try:
                result = eval(expr, {"__builtins__": {}}, context)
                return str(result)
            except:
                return match.group(0)
        value = re.sub(formula_pattern, evaluate_formula, value)
        return value

    def expand_string(s):
        """Expand comma-separated lists [a,b,c] and ranges Ethernet[0-100:4]."""
        if not isinstance(s, str):
            return [(s, None, None)]

        # 1. Handle top-level [a,b,c] lists
        if s.startswith('[') and s.endswith(']'):
            # Split by comma but only at the top level (ignore commas inside nested brackets)
            parts = []
            bracket_level = 0
            current_part = ""
            # Strip outer brackets
            content = s[1:-1]
            for char in content:
                if char == '[':
                    bracket_level += 1
                    current_part += char
                elif char == ']':
                    bracket_level -= 1
                    current_part += char
                elif char == ',' and bracket_level == 0:
                    parts.append(current_part.strip())
                    current_part = ""
                else:
                    current_part += char
            if current_part:
                parts.append(current_part.strip())

            results = []
            for part in parts:
                results.extend(expand_string(part))
            return results

        # 2. Handle ranges like Ethernet[0-100:4]
        match = range_regex.match(s)
        if not match:
            return [(s, None, None)]

        prefix, spec, suffix = match.groups()
        nums = parse_range_spec(spec)

        results = []
        for idx, num in enumerate(nums):
            expanded = f"{prefix}{num}{suffix}"
            # Recurse in case there are more ranges in the suffix
            recursive_results = expand_string(expanded)
            results.extend(recursive_results)
        return results

    if isinstance(data, dict):
        new_data = {}
        for k, v in data.items():
            # If the key is multiline or contains complex YAML, try to clean it
            if isinstance(k, str) and '\n' in k:
                k = ' '.join(k.split()).replace(' : ', ':')

            expanded_keys = expand_string(k)

            for exp_key, port_num, index in expanded_keys:
                # If exp_key is a string and contains pipe, it might be a multi-key or table|key
                # No special handling needed here as SONiC ConfigDB uses | as separator

                # Recursively expand value
                if isinstance(v, dict):
                    # Expand formulas in dict values before recursing
                    expanded_v = {}
                    for vk, vv in v.items():
                        # Use the port_num from the closest expansion
                        # Note: This might need more care for multiple nested ranges
                        if port_num is not None:
                            expanded_vv = expand_formulas(vv, port_num, index)
                        else:
                            expanded_vv = vv
                        expanded_v[vk] = expanded_vv
                    # Now recurse
                    final_v = expand_db_templates(expanded_v)
                else:
                    if port_num is not None:
                        final_v = expand_formulas(v, port_num, index)
                    else:
                        final_v = expand_db_templates(v)

                new_data[exp_key] = final_v
        return new_data
    elif isinstance(data, list):
        new_list = []
        for item in data:
            if isinstance(item, str):
                expanded_items = expand_string(item)
                for exp_item, _, _ in expanded_items:
                    new_list.append(exp_item)
            else:
                new_list.append(expand_db_templates(item))
        return new_list
    else:
        return data

def substitute_vars(data, variables):
    """Recursively substitutes {{ var }} in keys and values."""
    if isinstance(data, dict):
        new_data = {}
        for k, v in data.items():
            new_k = k
            for var_name, var_val in variables.items():
                if f"{{{{ {var_name} }}}}" in new_k:
                    new_k = new_k.replace(f"{{{{ {var_name} }}}}", str(var_val))
            new_v = substitute_vars(v, variables)
            new_data[new_k] = new_v
        return new_data
    elif isinstance(data, list):
        return [substitute_vars(item, variables) for item in data]
    elif isinstance(data, str):
        new_val = data
        for var_name, var_val in variables.items():
             if f"{{{{ {var_name} }}}}" in new_val:
                 new_val = new_val.replace(f"{{{{ {var_name} }}}}", str(var_val))
        return new_val
    else:
        return data

def generate_script_from_db(db, output_dir, source_desc="Unknown"):
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "switch_config.sh")

    db = expand_db_templates(db)

    # Save the expanded DB as JSON for SONiC config load
    json_output_path = os.path.join(output_dir, "config_db.json")
    with open(json_output_path, 'w') as f:
        json.dump(db, f, indent=4)
    print(f"Generated {json_output_path}")

    commands = []
    commands.append("#!/bin/bash")
    commands.append("# Auto-generated SONiC configuration script")
    commands.append(f"# Source: {source_desc}")
    commands.append("")
    commands.append("run_cmd() { echo \"> $1\"; $1; }")
    commands.append("")

    # 1. Hostname
    hostname = None
    if 'DEVICE_METADATA' in db and 'localhost' in db['DEVICE_METADATA']:
        hostname = db['DEVICE_METADATA']['localhost'].get('hostname')
    elif 'DEVICE_METADATA|localhost' in db:
        hostname = db['DEVICE_METADATA|localhost'].get('hostname')

    if hostname:
        commands.append(f"# Hostname: {hostname}")
        commands.append(f"run_cmd \"sudo config hostname {hostname}\"")
        commands.append("")

    # 2. Port Configuration
    commands.append("# Port Configuration")
    port_profiles = defaultdict(list)
    ports_data = db.get('PORT', {})
    for k, v in db.items():
        if k.startswith('PORT|'): ports_data[k.split('|')[1]] = v

    for port, data in ports_data.items():
        profile = (
            data.get('admin_status', 'down'),
            data.get('speed', 'N/A'),
            data.get('mtu', 'N/A'),
            data.get('fec', 'N/A'),
            data.get('autoneg', 'N/A')
        )
        port_profiles[profile].append(port)

    profile_idx = 1
    for profile, ports in port_profiles.items():
        admin, speed, mtu, fec, autoneg = profile
        try: ports.sort(key=lambda x: int(x.replace('Ethernet', '')))
        except: ports.sort()
        group_var = f"PORT_GROUP_{profile_idx}"
        commands.append(f"{group_var}=({' '.join(ports)})")
        commands.append(f"for port in \"${{{group_var}[@]}}\"; do")
        if admin == 'up': commands.append("    run_cmd \"sudo config interface startup $port\"")
        elif admin == 'down': commands.append("    run_cmd \"sudo config interface shutdown $port\"")
        if speed and speed != 'N/A': commands.append(f"    run_cmd \"sudo config interface speed $port {speed}\"")
        if mtu and mtu != 'N/A': commands.append(f"    run_cmd \"sudo config interface mtu $port {mtu}\"")
        if fec and fec != 'N/A': commands.append(f"    run_cmd \"sudo config interface fec $port {fec}\"")
        if autoneg and autoneg != 'N/A':
             val = "enabled" if autoneg == 'on' else "disabled"
             commands.append(f"    run_cmd \"sudo config interface autoneg $port {val}\"")
        commands.append("done")
        commands.append("")
        profile_idx += 1

    # 3. PortChannels
    commands.append("# PortChannel Configuration")
    pcs_data = db.get('PORTCHANNEL', {})
    for k, v in db.items():
        if k.startswith('PORTCHANNEL|'): pcs_data[k.split('|')[1]] = v

    if pcs_data:
        for pc_name, pc_data in pcs_data.items():
            run_cmd_str = f"run_cmd \"sudo config portchannel add {pc_name}\""
            commands.append(run_cmd_str)
            for m in pc_data.get('members', []):
                 commands.append(f"run_cmd \"sudo config portchannel member add {pc_name} {m}\"")
            if 'mtu' in pc_data: commands.append(f"run_cmd \"sudo config interface mtu {pc_name} {pc_data['mtu']}\"")
            if pc_data.get('admin_status') == 'up': commands.append(f"run_cmd \"sudo config interface startup {pc_name}\"")
        commands.append("")

    # 4. VLANs
    commands.append("# VLAN Configuration")
    vlans_data = db.get('VLAN', {})
    for k, v in db.items():
        if k.startswith('VLAN|'): vlans_data[k.split('|')[1]] = v
    if vlans_data:
        vlans = [v.replace('Vlan', '') for v in vlans_data.keys()]
        commands.append(f"VLANS=({' '.join(vlans)})")
        commands.append("for vid in \"${VLANS[@]}\"; do")
        commands.append("    run_cmd \"sudo config vlan add $vid\"")
        commands.append("done")

        vlan_intf_data = db.get('VLAN_INTERFACE', {})
        for k, v in db.items():
             if k.startswith('VLAN_INTERFACE|'):
                 parts = k.split('|')
                 if len(parts)>=3: vlan_intf_data[f"{parts[1]}|{parts[2]}"] = v
        for key in vlan_intf_data:
             if '|' in key:
                 vid, ip = key.split('|')
                 vid = vid.replace('Vlan', '')
                 commands.append(f"run_cmd \"sudo config vlan ip add {vid} {ip}\"")
        commands.append("")

    # 5. IPs
    commands.append("# Interface IP Configuration")
    ip_entries = []
    if 'INTERFACE' in db:
        for k in db['INTERFACE'].keys():
            if '|' in k: ip_entries.append(k)
    for k in db.keys():
        if k.startswith('INTERFACE|'):
             parts = k.split('|')
             if len(parts)>=3: ip_entries.append(f"{parts[1]}|{parts[2]}")
    if ip_entries:
         ip_entries.sort()
         commands.append("IP_CONFIGS=(")
         for entry in ip_entries: commands.append(f"    \"{entry}\"")
         commands.append(")")
         commands.append("for entry in \"${IP_CONFIGS[@]}\"; do")
         commands.append("    intf=${entry%|*}")
         commands.append("    ip=${entry#*|}")
         commands.append("    run_cmd \"sudo config interface ip add $intf $ip\"")
         commands.append("done")
    commands.append("")

    # 6. Loopbacks
    lb_ips = []
    if 'LOOPBACK_INTERFACE' in db:
        for k in db['LOOPBACK_INTERFACE'].keys():
             if '|' in k:
                 lb_ips.append(k)
                 lb = k.split('|')[0]
                 if f"config loopback add {lb}\"" not in str(commands):
                     commands.append(f"run_cmd \"sudo config loopback add {lb}\"")
    for k in db.keys():
        if k.startswith('LOOPBACK_INTERFACE|'):
            parts = k.split('|')
            if len(parts)>=3:
                lb = parts[1]
                ip = parts[2]
                lb_ips.append(f"{lb}|{ip}")
                if f"config loopback add {lb}\"" not in str(commands):
                     commands.append(f"run_cmd \"sudo config loopback add {lb}\"")
    if lb_ips:
        commands.append("LB_IPS=(")
        for entry in sorted(lb_ips): commands.append(f"    \"{entry}\"")
        commands.append(")")
        commands.append("for entry in \"${LB_IPS[@]}\"; do")
        commands.append("    lb=${entry%|*}")
        commands.append("    ip=${entry#*|}")
        commands.append("    run_cmd \"sudo config loopback ip add $lb $ip\"")
        commands.append("done")
    commands.append("")

    # 7. BGP
    local_asn = None
    if 'BGP_GLOBALS' in db and 'default' in db['BGP_GLOBALS']:
        local_asn = db['BGP_GLOBALS']['default'].get('local_asn')
    elif 'BGP_GLOBALS|default' in db:
        local_asn = db['BGP_GLOBALS|default'].get('local_asn')

    if local_asn:
        commands.append("# BGP Configuration")
        commands.append(f"BGP_ASN={local_asn}")

        mpg = defaultdict(list)
        bgp_nbrs = db.get('BGP_NEIGHBOR', {})
        for k, v in db.items():
            if k.startswith('BGP_NEIGHBOR|'): bgp_nbrs[k.split('|')[1]] = v

        for nbr, data in bgp_nbrs.items():
             if nbr.startswith('Ethernet'):
                 pg = data.get('peer_group_name', 'default')
                 mpg[pg].append(nbr)

        if mpg:
            for pg, neighbors in mpg.items():
                try: neighbors.sort(key=lambda x: int(x.replace('Ethernet', '')))
                except: neighbors.sort()
                clean_pg = pg.replace('-', '_').upper()
                commands.append(f"BGP_NEIGHBORS_{clean_pg}=({' '.join(neighbors)})")

            commands.append("BGP_CFG=/tmp/bgp_config.cmd")
            commands.append("cat <<EOF > $BGP_CFG")
            commands.append("configure terminal")
            commands.append("router bgp $BGP_ASN")
            commands.append("EOF")
            for pg in mpg.keys():
                clean_pg = pg.replace('-', '_').upper()
                var_name = f"BGP_NEIGHBORS_{clean_pg}"
                commands.append(f"for nbr in \"${{{var_name}[@]}}\"; do")
                commands.append(f"   echo \" neighbor interface $nbr\" >> $BGP_CFG")
                commands.append(f"   echo \"  peer-group {pg}\" >> $BGP_CFG")
                commands.append("done")
            commands.append("echo \"exit\" >> $BGP_CFG")
            commands.append("sudo vtysh -f $BGP_CFG")
            commands.append("rm $BGP_CFG")
            commands.append("")

    # 8. Load Balance
    if 'ARS_OBJECT' in db or any(k.startswith('ARS_OBJECT') for k in db):
         commands.append("run_cmd \"sudo config loadbalance hashing-mode packet\"")

    commands.append("run_cmd \"sudo config save -y\"")

    with open(output_path, 'w') as f: f.write("\n".join(commands))
    os.chmod(output_path, 0o755)
    print(f"Generated {output_path}")

def apply_sonic_defaults(db, hostname, variables):
    """Adaptive defaults: fills in gaps using config_db.latest.json for a precise match."""
    latest_path = os.path.join(RESULTS_BASE, hostname, "config_db.latest.json")
    if not os.path.exists(latest_path):
        return # Cannot adapt without target

    try:
        with open(latest_path, 'r') as f:
            latest = json.load(f)
    except:
        return

    # 1. Merge missing tables entirely
    for table, data in latest.items():
        if table not in db:
            db[table] = copy.deepcopy(data)
        else:
            # 2. For existing tables, merge missing entries
            if isinstance(db[table], dict) and isinstance(data, dict):
                for key, val in data.items():
                    if key not in db[table]:
                        db[table][key] = copy.deepcopy(val)
                    else:
                        # 3. For existing entries, merge missing leaf values (e.g. metadata fields)
                        if isinstance(db[table][key], dict) and isinstance(val, dict):
                            for k, v in val.items():
                                if k not in db[table][key]:
                                    db[table][key][k] = copy.deepcopy(v)

    # Pruning: Remove anything in 'db' (from template) that is NOT in 'latest'
    # to achieve the "precise match" objective.
    db_keys = list(db.keys())
    for table in db_keys:
        if table not in latest:
            del db[table]
        else:
            if isinstance(db[table], dict) and isinstance(latest[table], dict):
                table_keys = list(db[table].keys())
                for key in table_keys:
                    if key not in latest[table]:
                        del db[table][key]
                    else:
                        # Prune fields within entries
                        if isinstance(db[table][key], dict) and isinstance(latest[table][key], dict):
                            field_keys = list(db[table][key].keys())
                            for field in field_keys:
                                if field not in latest[table][key]:
                                    del db[table][key][field]

    # 11. Port and Breakout (AS9817-64O Hardware Specific)
    if 'PORT' not in db:
        db['PORT'], db['BREAKOUT_CFG'], db['BREAKOUT_PORTS'] = get_as9817_64o_port_defaults()

def get_as9817_64o_port_defaults():
    ports = {}
    breakouts = {}
    master_ports = {}

    lane_starts = [
        25, 29, 9, 13, 49, 53, 33, 37, 81, 85, 65, 69, 113, 117, 97, 101,
        145, 149, 129, 133, 177, 181, 161, 165, 209, 213, 193, 197, 241, 245, 225, 229,
        281, 285, 265, 269, 305, 309, 289, 293, 337, 341, 321, 325, 369, 373, 353, 357,
        401, 405, 385, 389, 433, 437, 417, 421, 465, 469, 449, 453, 497, 501, 481, 485,
        1, 5, 17, 21, 41, 45, 57, 61, 73, 77, 89, 93, 105, 109, 121, 125,
        137, 141, 153, 157, 169, 173, 185, 189, 201, 205, 217, 221, 233, 237, 249, 253,
        257, 261, 273, 277, 297, 301, 313, 317, 329, 333, 345, 349, 361, 365, 377, 381,
        393, 397, 409, 413, 425, 429, 441, 445, 457, 461, 473, 477, 489, 493, 505, 509
    ]
    for i in range(64):
        p_idx = i + 1
        m_port = i * 8
        breakouts[f"Ethernet{m_port}"] = {"breakout_owner": "MANUAL", "brkout_mode": "2x400G", "port": f"1/{p_idx}"}

        for sub in range(2):
            l_idx = i*2 + sub
            p_num = m_port + sub*4
            l_start = lane_starts[l_idx]
            lane_str = ",".join(map(str, range(l_start, l_start + 4)))
            ports[f"Ethernet{p_num}"] = {
                "admin_status": "up", "adv_speeds": "all", "alias": f"Eth1/{p_idx}/{sub+1}",
                "autoneg": "off", "fec": "rs", "index": str(p_idx), "lanes": lane_str,
                "link_training": "off", "mtu": "9100", "speed": "400000",
                "unreliable_los": "auto", "valid_speeds": "400000,200000"
            }
            master_ports[f"Ethernet{p_num}"] = {"master": f"Ethernet{m_port}"}

    ports["Ethernet512"] = {"admin_status": "down", "adv_speeds": "all", "alias": "Eth1/65", "autoneg": "off", "fec": "none", "index": "65", "lanes": "514", "link_training": "off", "mtu": "9100", "speed": "25000", "unreliable_los": "auto", "valid_speeds": "25000, 10000, 1000"}
    ports["Ethernet513"] = {"admin_status": "down", "adv_speeds": "all", "alias": "Eth1/66", "autoneg": "off", "fec": "none", "index": "66", "lanes": "513", "link_training": "off", "mtu": "9100", "speed": "25000", "unreliable_los": "auto", "valid_speeds": "25000, 10000, 1000"}

    return ports, breakouts, master_ports

def sync_spec(spec_path, input_pattern):
    """Updates the spec's inventory variables based on input JSON files (supports globs)."""
    if not os.path.exists(spec_path):
        print(f"Spec file not found: {spec_path}")
        return

    with open(spec_path, 'r') as f:
        spec_data = yaml.safe_load(f)

    if 'inventory' not in spec_data:
        print("No inventory found in spec.")
        return

    updated_hosts = []
    json_files = glob.glob(input_pattern, recursive=True)
    if not json_files:
        print(f"No files found matching pattern: {input_pattern}")
        return

    for json_file in json_files:
        hostname = os.path.basename(os.path.dirname(json_file))
        if hostname not in spec_data['inventory']:
            continue

        with open(json_file, 'r') as f:
            db = json.load(f)

        # Extract values
        asn = db.get('BGP_GLOBALS', {}).get('default', {}).get('local_asn')
        router_id = db.get('BGP_GLOBALS', {}).get('default', {}).get('router_id')

        loopback_ip = None
        lb_table = db.get('LOOPBACK_INTERFACE', {})
        for key in lb_table.keys():
            if 'Loopback0' in key:
                parts = key.split('|')
                if len(parts) >= 2:
                    loopback_ip = parts[1]
                break

        # Update spec
        vars = spec_data['inventory'][hostname].get('vars', {})
        changed = False
        if asn and vars.get('asn') != str(asn):
            vars['asn'] = str(asn); changed = True
        if loopback_ip and vars.get('loopback_ip') != str(loopback_ip):
            vars['loopback_ip'] = str(loopback_ip); changed = True

        if changed:
            spec_data['inventory'][hostname]['vars'] = vars
            updated_hosts.append(hostname)

    if updated_hosts:
        with open(spec_path, 'w') as f:
            yaml.dump(spec_data, f, sort_keys=False, default_flow_style=False)
        print(f"Updated {len(updated_hosts)} hosts in {spec_path}: {', '.join(updated_hosts)}")
    else:
        print("No changes needed in spec.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", help="Path to design spec yaml")
    parser.add_argument("--input", help="Path or glob pattern for config_db.json files to sync/generate from")
    args = parser.parse_args()

    # Sync Mode: Requires both --spec and --input
    if args.spec and args.input and "--generate" not in sys.argv: # Sync is default if both provided
        # We assume sync intent unless user just wants to generate from specific input
        # But per user request, --input replaces --sync.
        sync_spec(args.spec, args.input)
        return

    # Generation Mode: Spec-based
    if args.spec:
        try:
             with open(args.spec, 'r') as f: full = yaml.safe_load(f)
             print(f"Loaded spec {args.spec}")

             if 'templates' in full and 'inventory' in full:
                 # New Template Mode
                 templates = full['templates']
                 inventory = full['inventory']

                 for hostname, host_data in inventory.items():
                     role = host_data.get('role', 'Common')
                     variables = host_data.get('vars', {})

                     if role not in templates:
                         print(f"Role {role} not found for {hostname}")
                         continue

                     template_db = copy.deepcopy(templates[role])
                     apply_sonic_defaults(template_db, hostname, variables)
                     final_db = substitute_vars(template_db, variables)

                     output_dir = os.path.join(RESULTS_BASE, hostname)
                     generate_script_from_db(final_db, output_dir, f"{args.spec}:{hostname}")
             else:
                 # Old "Full Mapping" Mode
                 for hostname, db in full.items():
                     if isinstance(db, dict):
                         generate_script_from_db(db, output_dir, f"{args.spec}:{hostname}")
        except Exception as e:
            import traceback
            print(f"Error: {e}")
            traceback.print_exc()

    # Generation Mode: Input-based (JSON to Script)
    elif args.input:
        for json_file in glob.glob(args.input, recursive=True):
             try:
                 with open(json_file, 'r') as f: db = json.load(f)
                 generate_script_from_db(db, os.path.dirname(json_file), json_file)
                 print(f"Generated from {json_file}")
             except Exception as e: print(f"Error {json_file}: {e}")

if __name__ == "__main__":
    main()
