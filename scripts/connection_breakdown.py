#!/usr/bin/env python3
import json
import argparse
import sys
import os
from collections import defaultdict

def main():
    parser = argparse.ArgumentParser(description="Generate Connection Details from Topology")
    parser.add_argument("--input", required=True, help="Input fabric_topology.json file")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: {args.input} not found.")
        sys.exit(1)

    with open(args.input, 'r') as f:
        data = json.load(f)

    links = data.get('links', [])
    devices = data.get('devices', {})

    # helper to find role even if name mismatch (fqdn vs short)
    def get_role(name):
        if name in devices:
            return devices[name].get('role', 'unknown')
        # Try short name
        short = name.split('.')[0]
        if short in devices:
            return devices[short].get('role', 'unknown')
        return 'unknown'

    # Adjacency map: device -> remote_device -> count
    adj = defaultdict(lambda: defaultdict(int))

    # Track total connections per device
    total_conns = defaultdict(int)

    for link in links:
        src = link.get('source')
        dst = link.get('target')

        if src and dst:
            adj[src][dst] += 1
            adj[dst][src] += 1
            total_conns[src] += 1
            total_conns[dst] += 1

    print("===============================================================")
    print("FABRIC Connection Details")
    print("===============================================================")

    # Sort devices by role if possible, else alphabetical
    # Role priority: superspine, spine, leaf, host
    role_priority = {'superspine': 0, 'spine': 1, 'leaf': 2, 'host': 3}

    def get_sort_key(dev_name):
        role = get_role(dev_name)
        return (role_priority.get(role, 99), dev_name)

    sorted_devices = sorted(adj.keys(), key=get_sort_key)

    for dev in sorted_devices:
        role = get_role(dev).upper()
        count = total_conns[dev]
        print(f"\n🔹 {dev} [{role}] (Total: {count})")

        # Sort neighbors
        neighbors = sorted(adj[dev].items(), key=lambda x: x[0])
        for neighbor, num in neighbors:
            n_role = get_role(neighbor)
            print(f"    └── {neighbor:<20} ({n_role}): {num} links")

    print("\n===============================================================")

if __name__ == "__main__":
    main()
