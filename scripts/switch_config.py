
import os
import json
import glob
from collections import defaultdict
from pathlib import Path

def generate_config_script(json_path):
    try:
        with open(json_path, 'r') as f:
            db = json.load(f)
    except Exception as e:
        print(f"Error loading {json_path}: {e}")
        return

    output_dir = os.path.dirname(json_path)
    output_path = os.path.join(output_dir, "switch_config.sh")

    commands = []
    commands.append("#!/bin/bash")
    commands.append("# Auto-generated SONiC configuration script")
    commands.append(f"# Source: {json_path}")
    commands.append("")
    commands.append("# Function to execute commands")
    commands.append("run_cmd() {")
    commands.append("    echo \"> $1\"")
    commands.append("    $1")
    commands.append("}")
    commands.append("")

    # DEVICE_METADATA
    hostname = "sonic"
    if 'DEVICE_METADATA' in db and 'localhost' in db['DEVICE_METADATA']:
        meta = db['DEVICE_METADATA']['localhost']
        if 'hostname' in meta:
            hostname = meta['hostname']
            commands.append(f"# Hostname")
            commands.append(f"run_cmd \"sudo config hostname {hostname}\"")
            commands.append("")

    # VLANs
    if 'VLAN' in db:
        commands.append("# VLAN Configuration")
        # Group VLANs by creating simple list first
        vlans = [k.replace('Vlan', '') for k in db['VLAN'] if k.startswith('Vlan')]
        if vlans:
            commands.append(f"VLANS=({' '.join(vlans)})")
            commands.append("for vid in \"${VLANS[@]}\"; do")
            commands.append("    run_cmd \"sudo config vlan add $vid\"")
            commands.append("done")

            # IP allocation on VLAN
            for intf_key in db.get('VLAN_INTERFACE', {}):
                 if '|' in intf_key:
                     vlan_part, ip_mask = intf_key.split('|')
                     vid = vlan_part.replace('Vlan', '')
                     commands.append(f"run_cmd \"sudo config vlan ip add {vid} {ip_mask}\"")
        commands.append("")

    # VLAN Members
    if 'VLAN_MEMBER' in db:
        commands.append("# VLAN Member Configuration")
        vlan_members = defaultdict(list)
        for member_key in db['VLAN_MEMBER']:
            if '|' in member_key:
                vlan, port = member_key.split('|')
                vid = vlan.replace('Vlan', '')
                tagging = db['VLAN_MEMBER'][member_key].get('tagging_mode', 'untagged')
                key = (vid, tagging)
                vlan_members[key].append(port)

        for (vid, tagging), ports in vlan_members.items():
             ports.sort(key=lambda x: int(x.replace('Ethernet', '')) if x.startswith('Ethernet') else x)
             port_str = " ".join(ports)
             var_name = f"VLAN_{vid}_{tagging.upper()}_PORTS"
             commands.append(f"{var_name}=({port_str})")

             flag = "-u" if tagging == 'untagged' else ""
             commands.append(f"for port in \"${{{var_name}[@]}}\"; do")
             commands.append(f"    run_cmd \"sudo config vlan member add {vid} $port {flag}\"")
             commands.append("done")
        commands.append("")

    # PORT Configuration (Optimized with Loops)
    if 'PORT' in db:
        commands.append("# Port Configuration")

        port_profiles = defaultdict(list)
        for port, data in db['PORT'].items():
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

            try:
                ports.sort(key=lambda x: int(x.replace('Ethernet', '')))
            except:
                ports.sort()

            port_list = " ".join(ports)
            group_var = f"PORT_GROUP_{profile_idx}"
            commands.append(f"# Profile {profile_idx}: Speed={speed}, MTU={mtu}, FEC={fec}, Admin={admin}")
            commands.append(f"{group_var}=({port_list})")
            commands.append(f"for port in \"${{{group_var}[@]}}\"; do")

            if admin == 'up':
                commands.append("    run_cmd \"sudo config interface startup $port\"")
            elif admin == 'down':
                commands.append("    run_cmd \"sudo config interface shutdown $port\"")

            if speed != 'N/A':
                commands.append(f"    run_cmd \"sudo config interface speed $port {speed}\"")

            if mtu != 'N/A':
                commands.append(f"    run_cmd \"sudo config interface mtu $port {mtu}\"")

            if fec != 'N/A':
                commands.append(f"    run_cmd \"sudo config interface fec $port {fec}\"")

            if autoneg != 'N/A':
                 val = "enabled" if autoneg == 'on' else "disabled"
                 commands.append(f"    run_cmd \"sudo config interface autoneg $port {val}\"")

            commands.append("done")
            commands.append("")
            profile_idx += 1

    # INTERFACE (IP Addresses) - Optimized with Loop
    if 'INTERFACE' in db:
        commands.append("# Interface IP Configuration")
        ip_entries = []
        for key in db['INTERFACE']:
            if '|' in key:
                iface, ip_mask = key.split('|')
                # Use a separator that is unlikely to be in interface names or IPs (e.g. :: or |)
                # But simple space separated string works well if handled carefully
                # Better: "Interface|IP" string
                ip_entries.append(f"{iface}|{ip_mask}")

        if ip_entries:
             # Sort for niceness
             ip_entries.sort()
             commands.append("IP_CONFIGS=(")
             for entry in ip_entries:
                 commands.append(f"    \"{entry}\"")
             commands.append(")")

             commands.append("for entry in \"${IP_CONFIGS[@]}\"; do")
             commands.append("    # Bash string manipulation to extract intf and ip")
             commands.append("    intf=${entry%|*}")
             commands.append("    ip=${entry#*|}")
             commands.append("    run_cmd \"sudo config interface ip add $intf $ip\"")
             commands.append("done")
        commands.append("")

    # LOOPBACK_INTERFACE
    if 'LOOPBACK_INTERFACE' in db:
        commands.append("# Loopback Configuration")
        # Loopback creation
        loopbacks = sorted(list(set(k.split('|')[0] for k in db['LOOPBACK_INTERFACE'])))
        if loopbacks:
            commands.append(f"LOOPBACKS=({' '.join(loopbacks)})")
            commands.append("for lb in \"${LOOPBACKS[@]}\"; do")
            commands.append("    run_cmd \"sudo config loopback add $lb\"")
            commands.append("done")

        # Loopback IP Assignment
        lb_ips = []
        for key in db['LOOPBACK_INTERFACE']:
            if '|' in key:
                name, ip_mask = key.split('|')
                lb_ips.append(f"{name}|{ip_mask}")

        if lb_ips:
            commands.append("")
            commands.append("LB_IPS=(")
            for entry in sorted(lb_ips):
                commands.append(f"    \"{entry}\"")
            commands.append(")")
            commands.append("for entry in \"${LB_IPS[@]}\"; do")
            commands.append("    lb=${entry%|*}")
            commands.append("    ip=${entry#*|}")
            commands.append("    run_cmd \"sudo config loopback ip add $lb $ip\"")
            commands.append("done")
        commands.append("")

    # BGP Configuration (vtysh) - Optimized with Loop and File Generation
    local_asn = None
    if 'BGP_GLOBALS' in db and 'default' in db['BGP_GLOBALS']:
        local_asn = db['BGP_GLOBALS']['default'].get('local_asn')

    if local_asn:
        commands.append("# BGP Configuration (vtysh)")
        commands.append(f"BGP_ASN={local_asn}")

        # Organize Neighbors by peer group
        mpg = defaultdict(list)
        if 'BGP_NEIGHBOR' in db:
             for nbr_key in db['BGP_NEIGHBOR'].keys():
                 if '|' in nbr_key:
                     parts = nbr_key.split('|')
                     if len(parts) == 2 and parts[1].startswith('Ethernet'):
                          target = parts[1]
                          pg = db['BGP_NEIGHBOR'][nbr_key].get('peer_group_name', 'default')
                          mpg[pg].append(target)

        # Generate Arrays for each Peer Group
        for pg, neighbors in mpg.items():
            try:
                neighbors.sort(key=lambda x: int(x.replace('Ethernet', '')))
            except:
                neighbors.sort()

            clean_pg = pg.replace('-', '_').upper()
            var_name = f"BGP_NEIGHBORS_{clean_pg}"
            nbr_str = " ".join(neighbors)
            commands.append(f"{var_name}=({nbr_str})")

        commands.append("")
        commands.append("# Generate BGP Config File")
        commands.append("BGP_CFG=/tmp/bgp_config.cmd")
        commands.append("cat <<EOF > $BGP_CFG")
        commands.append("configure terminal")
        commands.append("router bgp $BGP_ASN")
        commands.append("EOF")

        # Bash Loops to append to file
        for pg in mpg.keys():
            clean_pg = pg.replace('-', '_').upper()
            var_name = f"BGP_NEIGHBORS_{clean_pg}"
            commands.append(f"for nbr in \"${{{var_name}[@]}}\"; do")
            commands.append(f"   echo \" neighbor interface $nbr\" >> $BGP_CFG")
            commands.append(f"   echo \"  peer-group {pg}\" >> $BGP_CFG")
            commands.append("done")

        commands.append("echo \"exit\" >> $BGP_CFG")
        commands.append("")
        commands.append("echo \"> Configuring BGP via vtysh...\"")
        commands.append("sudo vtysh -f $BGP_CFG")
        commands.append("rm $BGP_CFG")
        commands.append("")

    # Load Balance / ARS Configuration
    if 'ARS_OBJECT' in db or 'LOAD_BALANCE' in db:
        commands.append("# Load Balance / ARS Configuration")
        # Ensure optimal performance (packet spraying) if ARS/DLB is involved
        if 'ARS_OBJECT' in db:
            commands.append("run_cmd \"sudo config loadbalance hashing-mode packet\"")

        # If LOAD_BALANCE table explicitly sets it, we might want to respect it,
        # but ARS usually demands packet mode.
        elif 'LOAD_BALANCE' in db and 'global' in db['LOAD_BALANCE']:
             lb_config = db['LOAD_BALANCE']['global']
             if lb_config.get('ipv4_switch_service') == 'packet' or lb_config.get('ipv6_switch_service') == 'packet':
                 commands.append("run_cmd \"sudo config loadbalance hashing-mode packet\"")

    # Save configuration
    commands.append("# Save Configuration")
    commands.append("run_cmd \"sudo config save -y\"")

    with open(output_path, 'w') as f:
        f.write("\n".join(commands))

    os.chmod(output_path, 0o755)
    print(f"Generated {output_path}")

def main():
    base_dir = "results/switch_config"
    path_pattern = os.path.join(base_dir, "*", "config_db.latest.json")
    files = glob.glob(path_pattern)

    if not files:
        print(f"No config files found in {path_pattern}")
        return

    print(f"Found {len(files)} config files. Generating optimized scripts...")
    for json_file in files:
        generate_config_script(json_file)

if __name__ == "__main__":
    main()
