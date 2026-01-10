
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
        match = range_regex.match(s)
        if not match:
            return [(s, None, None)]  # (key, port_num, index)

        prefix, spec, suffix = match.groups()
        nums = parse_range_spec(spec)

        results = []
        for idx, num in enumerate(nums):
            expanded = f"{prefix}{num}{suffix}"
            results.append((expanded, num, idx))
        return results

    if isinstance(data, dict):
        new_data = {}
        for k, v in data.items():
            expanded_keys = expand_string(k)

            for exp_key, port_num, index in expanded_keys:
                # Recursively expand value
                if isinstance(v, dict):
                    # Expand formulas in dict values before recursing
                    expanded_v = {}
                    for vk, vv in v.items():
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

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--design", help="Path to design yaml")
    args = parser.parse_args()

    if args.design:
        try:
             with open(args.design, 'r') as f: full = yaml.safe_load(f)
             print(f"Loaded design {args.design}")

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
                     final_db = substitute_vars(template_db, variables)

                     output_dir = f"results/switch_config/{hostname}"
                     generate_script_from_db(final_db, output_dir, f"{args.design}:{hostname}")

             else:
                 # Old "Full Mapping" Mode
                 for hostname, db in full.items():
                     if isinstance(db, dict):
                         generate_script_from_db(db, f"results/switch_config/{hostname}", f"{args.design}:{hostname}")

        except Exception as e:
            import traceback
            print(f"Error: {e}")
            traceback.print_exc()
    else:
        for json_file in glob.glob("results/switch_config/*/config_db.latest.json"):
             try:
                 with open(json_file, 'r') as f: db = json.load(f)
                 generate_script_from_db(db, os.path.dirname(json_file), json_file)
                 print(f"Generated from {json_file}")
             except Exception as e: print(f"Error {json_file}: {e}")

if __name__ == "__main__":
    main()
