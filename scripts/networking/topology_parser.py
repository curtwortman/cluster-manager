import json
import argparse
import sys
import os

def parse_args():
    parser = argparse.ArgumentParser(description="Parse network discovery data into managed topology format.")
    parser.add_argument("--input", required=True, help="Input JSON file containing Ansible hostvars.")
    parser.add_argument("--output-dir", required=True, help="Directory to save output files (fabric_topology.json and connections.txt).")
    return parser.parse_args()

def normalize_node_lldp(lldp_output):
    """
    Parse `lldpcli show neighbors -f json` output.
    Returns list of neighbor tuples: (local_if, remote_sys, remote_port)
    """
    neighbors = []
    if not lldp_output or 'lldp' not in lldp_output:
        return neighbors

    # Structure varies by version, usually lldp -> interface -> [] or {}
    interfaces = lldp_output.get('lldp', {}).get('interface', [])
    if isinstance(interfaces, dict):
        interfaces = [interfaces] # Single interface case

    for iface_entry in interfaces:
        for ifname, data in iface_entry.items():
            # data can be a dict for one neighbor or list for multiple
            chassis_list = data.get('chassis', [])
            port_list = data.get('port', [])

            if isinstance(chassis_list, dict):
                chassis_list = [chassis_list]
            if isinstance(port_list, dict):
                port_list = [port_list]

            for i, chassis in enumerate(chassis_list):
                remote_sys = chassis.get('name', {}).get('value', 'unknown')
                # Try to get corresponding port info
                remote_port = "unknown"
                if i < len(port_list):
                    remote_port = port_list[i].get('id', {}).get('value', 'unknown')

                neighbors.append({
                    "local_if": ifname,
                    "remote_device": remote_sys,
                    "remote_port": remote_port,
                    "remote_desc": ""
                })
    return neighbors

def normalize_switch_lldp(lldp_neighbors):
    """
    Parse sonic_parser.py output format (already normalized).
    Input format: [{"local_if": "Ethernet0", "remote_device": "...", "remote_port": "...", "remote_desc": "...", "mgmt_ip": "..."}, ...]
    Returns same format for consistency.
    """
    if not lldp_neighbors or not isinstance(lldp_neighbors, list):
        return []

    # Already in normalized format from sonic_parser.py
    return lldp_neighbors

def main():
    args = parse_args()

    with open(args.input, 'r') as f:
        hostvars = json.load(f)

    nodes = []
    switches = []
    edges = []

    # Processing loop
    for hostname, vars in hostvars.items():
        # Skip localhost/controller if not part of topology
        if hostname == 'localhost':
            continue

        # Determine Role
        groups = vars.get('group_names', [])
        role = 'unknown'
        if 'ubuntu_servers' in groups:
            role = 'host'
        elif 'switch_servers' in groups:
            # Simple heuristic for role based on naming convention locally since flat group
            if 'SSP' in hostname:
                role = 'superspine'
            elif '-S' in hostname:
                role = 'spine'
            elif '-L' in hostname:
                role = 'leaf'
            else:
                role = 'switch' # Default fallback

        mgmt_ip = vars.get('mgmt_ip', vars.get('ansible_host', ''))

        # Process Linux Nodes
        if role == 'host':
            # Gather Interfaces
            interfaces = []
            ip_info = vars.get('ip_info', []) # from ip -j addr

            # Create a map of interface name to IP list
            if_ip_map = {}
            for iface in ip_info:
                ifname = iface.get('ifname')
                addrs = [addr['local'] for addr in iface.get('addr_info', []) if 'local' in addr]
                if_ip_map[ifname] = addrs

            # Process LLDP Neighbors
            lldp_raw = vars.get('lldp_info', {})
            lldp_neighbors = normalize_node_lldp(lldp_raw)

            # Merge into interfaces list
            # We iterate over the union of interfaces from IP and LLDP
            all_ifnames = set(if_ip_map.keys()) | {n['local_if'] for n in lldp_neighbors}

            for ifname in all_ifnames:
                neighbor = next((n for n in lldp_neighbors if n['local_if'] == ifname), None)
                interfaces.append({
                    "ifname": ifname,
                    "ip_addrs": if_ip_map.get(ifname, []),
                    "lldp_neighbor": neighbor
                })

                if neighbor:
                    edges.append({
                        "source": hostname,
                        "source_if": ifname,
                        "target": neighbor['remote_device'],
                        "target_if": neighbor['remote_port'],
                        "type": "host-switch"
                    })

            nodes.append({
                "name": hostname,
                "role": role,
                "mgmt_ip": mgmt_ip,
                "interfaces": interfaces
            })


        # Process Switches
        elif role in ['leaf', 'spine', 'superspine', 'switch']:
            ports = []

            # First try to use the parsed LLDP neighbors from sonic_parser.py
            # This is stored in 'switch_neighbors' variable from the playbook
            if 'switch_neighbors' in vars and isinstance(vars['switch_neighbors'], list):
                normalized_neighbors = normalize_switch_lldp(vars['switch_neighbors'])
                for item in normalized_neighbors:
                    ports.append({
                        "port": item.get('local_if', ''),
                        "neighbor": item.get('remote_device', ''),
                        "neighbor_port": item.get('remote_port', ''),
                        "description": item.get('remote_desc', ''),
                        "mgmt_ip": item.get('mgmt_ip', '')
                    })

                    if item.get('remote_device'):
                        edges.append({
                            "source": hostname,
                            "source_if": item.get('local_if', ''),
                            "target": item.get('remote_device', ''),
                            "target_if": item.get('remote_port', ''),
                            "type": "switch-switch"
                        })

            # Fallback to raw LLDP JSON (lldpcli format)
            elif 'switch_neighbors_raw' in vars:
                lldp_raw = vars.get('switch_neighbors_raw', {})
                normalized_neighbors = normalize_node_lldp(lldp_raw)
                for item in normalized_neighbors:
                    ports.append({
                        "port": item['local_if'],
                        "neighbor": item['remote_device'],
                        "neighbor_port": item['remote_port'],
                        "description": item.get('remote_desc', ''),
                        "mgmt_ip": ""
                    })

                    if item['remote_device']:
                        edges.append({
                            "source": hostname,
                            "source_if": item['local_if'],
                            "target": item['remote_device'],
                            "target_if": item['remote_port'],
                            "type": "switch-switch"
                        })

            switches.append({
                "name": hostname,
                "role": role,
                "mgmt_ip": mgmt_ip,
                "ports": ports
            })

    # Deduplicate Edges (A->B and B->A are same link)
    unique_edges = []
    seen_links = set()

    for e in edges:
        # Create a sorted tuple of endpoints to identify uniqueness
        # (dev1, port1, dev2, port2)
        end1 = (e['source'], e['source_if'])
        end2 = (e['target'], e['target_if'])

        # Sort by device name to treat A->B and B->A identically
        if end1[0] < end2[0]:
            link_id = (end1, end2)
        else:
            link_id = (end2, end1)

        if link_id not in seen_links:
            seen_links.add(link_id)
            unique_edges.append(e)

    # Final Output Structure
    output = {
        "nodes": nodes,
        "switches": switches,
        "edges": unique_edges
    }

    os.makedirs(args.output_dir, exist_ok=True)

    topo_file = os.path.join(args.output_dir, "fabric_topology.json")
    with open(topo_file, 'w') as f:
        json.dump(output, f, indent=2)

    # Create a quick lookup for device roles
    device_role_map = {}
    for n in nodes:
        device_role_map[n['name']] = n['role'].capitalize()
    for s in switches:
        device_role_map[s['name']] = s['role'].capitalize()

    # Generate CSV Table (Based on Switch LLDP)
    csv_file = os.path.join(args.output_dir, "connections.csv")
    with open(csv_file, 'w') as f:
        # Header matching the expected format
        f.write("a_node,a_port,a_portname,a_type,z_node,z_port,z_portname,z_type\n")

        # Helper to extract numeric port ID from interface name
        def extract_port_id(if_str):
            """Extract numeric port ID from interface name."""
            # Handle Ethernet interfaces: Ethernet256 -> 256
            if if_str.startswith('Ethernet'):
                try:
                    port_num = int(if_str.replace('Ethernet', ''))
                    return str(port_num)
                except ValueError:
                    pass

            # Handle Eth1/2/3 format: extract the numbers
            if if_str.startswith('Eth'):
                # Remove 'Eth' and extract first number group
                parts = if_str.replace('Eth', '').split('/')
                if parts and parts[0]:
                    return parts[0]

            # Handle standard eth0 format
            if if_str.startswith('eth'):
                try:
                    return if_str.replace('eth', '')
                except:
                    pass

            # Handle enp notation (e.g., enp233s0)
            if if_str.startswith('enp'):
                # Extract the number after 'enp'
                import re
                match = re.search(r'enp(\d+)', if_str)
                if match:
                    return match.group(1)

            # Default: return empty or the whole string
            return ""

        # Track seen links to deduplicate
        csv_seen = set()

        for sw in switches:
            src = sw['name']
            src_type = sw['role'].capitalize()

            for p in sw['ports']:
                src_if = p['port']
                dst = p['neighbor']
                dst_if = p['neighbor_port']

                if not dst or not dst_if:
                    continue

                # Deduplication key
                end1 = (src, src_if)
                end2 = (dst, dst_if)

                # Sort endpoints to identify same link direction neutral
                if end1[0] < end2[0]:
                    link_key = (end1, end2)
                else:
                    link_key = (end2, end1)

                if link_key in csv_seen:
                    continue
                csv_seen.add(link_key)

                dst_type = device_role_map.get(dst, 'Unknown')

                src_port_id = extract_port_id(src_if)
                dst_port_id = extract_port_id(dst_if)

                f.write(f"{src},{src_port_id},{src_if},{src_type},{dst},{dst_port_id},{dst_if},{dst_type}\n")

    print(f"Topology processed: {len(nodes)} nodes, {len(switches)} switches, {len(unique_edges)} edges.")
    print(f"Files saved to {args.output_dir}: fabric_topology.json, connections.csv")

if __name__ == "__main__":
    main()
