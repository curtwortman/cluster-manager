#!/usr/bin/env python3
import csv
import sys
import os

def main():
    if len(sys.argv) != 2:
        print("Usage: count_connections.py <path_to_connections.csv>")
        sys.exit(1)

    csv_path = sys.argv[1]

    if not os.path.exists(csv_path):
        print(f"Error: {csv_path} not found.")
        sys.exit(1)

    # Categories to track
    counts = {
        'leaf': 0,
        'spine': 0,
        'superspine': 0,
        'host': 0,
        'unknown': 0
    }

    try:
        with open(csv_path, 'r') as f:
            reader = csv.reader(f)
            # Read header
            header = next(reader, None)
            if not header:
                print("Empty CSV file")
                return

            # Read all rows into memory
            rows = list(reader)

    except Exception as e:
        print(f"Error reading CSV: {e}")
        sys.exit(1)

    # 1. Count Endpoint Types
    for row in rows:
        # Row format: a_node,a_port,a_portname,a_type,z_node,z_port,z_portname,z_type
        if len(row) < 8:
            continue

        for idx in [3, 7]:
            raw_type = row[idx].strip().lower()
            if raw_type in counts:
                counts[raw_type] += 1
            else:
                counts['unknown'] += 1

    print("Connection Type Counts (Endpoints):")
    ordered_keys = ['leaf', 'spine', 'superspine', 'host', 'unknown']
    for key in ordered_keys:
        print(f"{key.capitalize()}: {counts[key]}")

    # 2. Connection Breakdown (Device Pairs)
    print("\nConnection Breakdown (Device <--> Device):")
    pair_counts = {}

    for row in rows:
        if len(row) < 5:
            continue

        node_a = row[0].strip()
        node_z = row[4].strip()

        # Sort to ensure consistent direction
        if node_a < node_z:
            pair = (node_a, node_z)
        else:
            pair = (node_z, node_a)

        if pair not in pair_counts:
            pair_counts[pair] = 0
        pair_counts[pair] += 1

    sorted_pairs = sorted(pair_counts.keys())
    for p in sorted_pairs:
        print(f"{p[0]} <--> {p[1]}: {pair_counts[p]}")

if __name__ == "__main__":
    main()
