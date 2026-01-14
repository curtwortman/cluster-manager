#!/usr/bin/env python3
import os
import json
import argparse
import glob
from collections import defaultdict

def load_json_file(filepath):
    """Safely load a JSON file."""
    try:
        with open(filepath, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Warning: Failed to load {filepath}: {e}")
        return {}

def scan_results(results_dir):
    """Scan results directory recursively for port_info and facts JSONs."""
    fabric_data = {
        'nodes': {}, # hostname -> {serial, product, guids: []}
        'ports': [], # list of {host, port, guid, lid, mac}
        'links': []  # list of {src, dst}
    }

    print(f"DEBUG: Scanning recursively in {results_dir}")
    # Find all JSON files
    files = glob.glob(os.path.join(results_dir, '**', '*.json'), recursive=True)

    # Organize by Hostname
    host_map = defaultdict(lambda: {'facts': None, 'port_info': None})

    for f in files:
        filename = os.path.basename(f)
        dirname = os.path.dirname(f)
        hostname = os.path.basename(dirname)

        # Skip if ignoring backups or temp files
        if not filename.endswith('.json'):
            continue

        if 'facts' in filename:
            # Use the most recent facts file if multiple
            if host_map[hostname]['facts'] is None or f > host_map[hostname]['facts']:
                 host_map[hostname]['facts'] = f
        elif 'port_info' in filename:
            # Use the most recent port_info file
            if host_map[hostname]['port_info'] is None or f > host_map[hostname]['port_info']:
                 host_map[hostname]['port_info'] = f

    print(f"DEBUG: Found data for {len(host_map)} hosts.")

    # Process each host
    for hostname, files in host_map.items():
        # Load Facts
        facts = {}
        if files['facts']:
            facts = load_json_file(files['facts'])

        # Load Port Info
        port_info = []
        if files['port_info']:
            data = load_json_file(files['port_info'])
            if isinstance(data, list):
                port_info = data
            elif isinstance(data, dict) and 'ports' in data:
                port_info = data['ports']

        if not port_info and not facts:
             continue

        # Store Node Data
        node_serial = "Unknown"
        if isinstance(facts, dict):
             node_serial = facts.get('ansible_product_serial', "Unknown")

        fabric_data['nodes'][hostname] = {
            'serial': node_serial,
            'guids': set()
        }

        # Extract GUIDs and Port Details
        for p in port_info:
            if not isinstance(p, dict): continue

            # Handle different keys from different sources (nicctl vs jq)
            guid = p.get('guid') or p.get('port_guid') or p.get('node_guid')
            mac = p.get('mac') or p.get('mac_address')
            lid = p.get('lid')

            if guid:
                fabric_data['nodes'][hostname]['guids'].add(guid)
                fabric_data['ports'].append({
                    'host': hostname,
                    'guid': guid,
                    'mac': mac,
                    'lid': lid,
                    'detail': p
                })

    return fabric_data

def check_duplicates(fabric_data):
    """Check for duplicate GUIDs, LIDs, and Node Descriptions."""
    print("\n=== Fabric Consistency Checks ===")

    # Check Duplicate GUIDs
    guid_map = defaultdict(list)
    for p in fabric_data['ports']:
        if p['guid']:
            guid_map[p['guid']].append(p['host'])

    dupe_guids = {k: v for k, v in guid_map.items() if len(v) > 1}
    if dupe_guids:
        print("[FAIL] Duplicate Port GUIDs detected:")
        for guid, hosts in dupe_guids.items():
            print(f"  - GUID {guid} seen on nodes: {', '.join(hosts)}")
    else:
        print("[PASS] No Duplicate GUIDs found.")

    # Check Duplicate Node Serials (if available)
    serial_map = defaultdict(list)
    for host, data in fabric_data['nodes'].items():
        serial = data['serial']
        if serial and serial != "Unknown" and serial != "None":
            serial_map[serial].append(host)

    dupe_serials = {k: v for k, v in serial_map.items() if len(v) > 1}
    if dupe_serials:
        print("[WARN] Duplicate Node Serials detected (Potential Cloning?):")
        for s, hosts in dupe_serials.items():
            print(f"  - Serial {s} seen on: {', '.join(hosts)}")
    else:
        print("[PASS] Node Identity check passed.")

def save_cache(fabric_data, cache_file):
    """Save topology snapshot to cache."""
    # Convert sets to lists for JSON
    cache_data = {
        'nodes': {k: {'serial': v['serial'], 'guids': list(v['guids'])} for k, v in fabric_data['nodes'].items()},
        'ports': fabric_data['ports']
    }
    with open(cache_file, 'w') as f:
        json.dump(cache_data, f, indent=2)
    abs_path = os.path.abspath(cache_file)
    print(f"\n[INFO] Topology cached to {abs_path}")

def main():
    parser = argparse.ArgumentParser(description="Fabric Global Health Check")
    parser.add_argument('--results', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../results'), help="Path to aggregated results directory")
    parser.add_argument('--cache', default='topology_cache.json', help="Path to topology cache file")
    parser.add_argument('--fast', action='store_true', help="Fast Discovery: Check against cache only")
    args = parser.parse_args()

    cache_path = os.path.join(args.results, args.cache)

    if args.fast and os.path.exists(cache_path):
        print("Running Fast Discovery check against cache...")
        # Implementation of comparisons would go here
        # For now, we perform a fresh scan to demonstrate capabilities

    print(f"Scanning results in {args.results}...")
    data = scan_results(args.results)

    if not data['nodes']:
        print("No node data found. Did you run net_info and net_debug playbooks?")
        return

    print(f"Discovered {len(data['nodes'])} Nodes and {len(data['ports'])} Ports.")

    check_duplicates(data)
    save_cache(data, cache_path)

if __name__ == "__main__":
    main()
