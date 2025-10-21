# DELL: curl -s -k -u root:calvin https://<dell_bmc_ip>/redfish/v1/Systems/System.Embedded.1/Bios | jq .
# SMCI: curl -k -u root:calvin -X GET https://<smci_bmc_ip>/redfish/v1/Systems/1/Bios | jq .

import json
import sys
import argparse

def compare_attributes(file1, file2):
    with open(file1) as f1, open(file2) as f2:
        j1 = json.load(f1)
        j2 = json.load(f2)
    attr1 = j1.get("Attributes", {})
    attr2 = j2.get("Attributes", {})

    only_in_1 = {k: attr1[k] for k in attr1 if k not in attr2}
    only_in_2 = {k: attr2[k] for k in attr2 if k not in attr1}
    diffs = {k: (attr1[k], attr2[k]) for k in attr1 if k in attr2 and attr1[k] != attr2[k]}

    print_combined_table_with_delta(attr1, attr2)
import argparse

def print_combined_table_with_delta(attr1, attr2, delta_only=False):
    all_keys = sorted(set(attr1.keys()) | set(attr2.keys()))

    rows = []
    for k in all_keys:
        v1 = attr1.get(k, "MISSING")
        v2 = attr2.get(k, "MISSING")
        if v1 == "MISSING" or v2 == "MISSING":
            delta = "MISSING"
        elif v1 != v2:
            delta = "DIFFERENT"
        else:
            delta = ""

        # If -d flag is set, skip rows without differences
        if delta_only and delta == "":
            continue

        rows.append((k, v1, v2, delta))

    if not rows:
        print("No differences or missing keys found!")
        return

    col_widths = [
        max(len(str(row[i])) for row in rows + [("Key", "File1", "File2", "Delta")])
        for i in range(4)
    ]

    print(f"| {'Key'.ljust(col_widths[0])} | {'File1'.ljust(col_widths[1])} | {'File2'.ljust(col_widths[2])} | {'Delta'.ljust(col_widths[3])} |")
    print(f"|{'-' * (col_widths[0] + 2)}|{'-' * (col_widths[1] + 2)}|{'-' * (col_widths[2] + 2)}|{'-' * (col_widths[3] + 2)}|")

    for k, v1, v2, delta in rows:
        print(f"| {str(k).ljust(col_widths[0])} | {str(v1).ljust(col_widths[1])} | {str(v2).ljust(col_widths[2])} | {delta.ljust(col_widths[3])} |")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare BIOS JSON Attributes")
    parser.add_argument("file1", help="First JSON file")
    parser.add_argument("file2", help="Second JSON file")
    parser.add_argument("-d", "--delta-only", action="store_true",
                        help="Show only missing and different keys")
    args = parser.parse_args()

    with open(args.file1) as f1, open(args.file2) as f2:
        j1 = json.load(f1)
        j2 = json.load(f2)
    attr1 = j1.get("Attributes", {})
    attr2 = j2.get("Attributes", {})

    print_combined_table_with_delta(attr1, attr2, delta_only=args.delta_only)
