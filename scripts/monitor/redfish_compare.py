#!/usr/bin/env python3
"""
Compares Redfish inventory JSON files to identify outliers (consistency check).
Checks: BIOS Version, BMC Version, BKC Bundle, and BIOS Settings.
"""

import json
import glob
import sys
import os
from collections import defaultdict
import hashlib

def load_json_files(directory):
    files = glob.glob(os.path.join(directory, "*_redfish_info.json"))
    data = {}
    for f in files:
        try:
            with open(f, 'r') as fd:
                # Hostname is usually in the filename or inside the json
                # We'll rely on the 'meta' field if present, else filename
                content = json.load(fd)
                hostname = content.get('meta', {}).get('hostname')
                if not hostname:
                    filename = os.path.basename(f)
                    hostname = filename.replace('_redfish_info.json', '')
                data[hostname] = content
        except Exception as e:
            print(f"Error loading {f}: {e}", file=sys.stderr)
    return data

def get_keys_recursively(d, parent_key=''):
    keys = []
    if isinstance(d, dict):
        for k, v in d.items():
            full_key = f"{parent_key}.{k}" if parent_key else k
            if isinstance(v, (dict, list)):
                keys.extend(get_keys_recursively(v, full_key))
            else:
                keys.append((full_key, v))
    elif isinstance(d, list):
         # naive list handling: just stringify
         keys.append((parent_key, str(d)))
    return keys

def compare_field(data_map, field_name, extractor_func):
    """
    Compares a specific field across all hosts.
    extractor_func(host_data) -> value
    """
    groups = defaultdict(list)
    for host, content in data_map.items():
        val = extractor_func(content)
        # Make dicts hashable (for BIOS attributes comparisons)
        if isinstance(val, dict):
            # Sort keys to ensure consistent string representation
            val_str = json.dumps(val, sort_keys=True)
            groups[val_str].append(host)
        else:
            groups[val].append(host)

    return groups

def extract_bios_version(d):
    val = d.get('system', {}).get('BiosVersion')
    if val and val != "Unknown":
        return val
    # Fallback: Check firmware inventory for "bios" id
    for fw in d.get('firmware_inventory', []):
        if fw.get('Id') == 'bios':
            return fw.get('Version', 'Unknown')
    return 'Unknown'

def extract_bmc_version(d):
    val = d.get('bmc_manager', {}).get('FirmwareVersion')
    if val and val != "Unknown":
        return val
    # Fallback: Check firmware inventory for "bmc" id
    for fw in d.get('firmware_inventory', []):
        if fw.get('Id') == 'bmc':
            return fw.get('Version', 'Unknown')
    return 'Unknown'

def extract_bkc_version(d):
    # Depending on structure, this might vary. Adjusting based on playbook structure.
    # 1. Try direct BKC object
    val = d.get('bkc_status', {}).get('Version')
    if val and val != "Unknown":
        return val

    # 2. Try Firmware Inventory -> GPU -> Version List -> bundle_active
    # (Specific to AMD Instinct MI300X structure)
    for fw in d.get('firmware_inventory', []):
        if fw.get('Id') == 'gpu':
            versions = fw.get('Version', [])
            if isinstance(versions, list):
                for v in versions:
                    if v.get('Name') == 'bundle_active':
                        return v.get('Version', 'Unknown')

    return 'Unknown'

def extract_bios_attributes(d):
    # We compare the entire Attributes dictionary
    attrs = d.get('bios_settings', {}).get('Attributes', {})
    if not attrs:
        return "No Attributes Found"
    return attrs

def print_group_summary(name, groups):
    print(f"\n--- Comparison: {name} ---")
    if len(groups) == 1:
        val = list(groups.keys())[0]
        count = len(list(groups.values())[0])

        # Check for invalid values even if consistent
        if val in ["Unknown", "No Attributes Found", "", None]:
            print(f"❌ FAILED: Consistent but Invalid Value found across all {count} hosts: '{val}'")
            return True

        # pretty print dict strings if needed, but for summary just saying "Consistent" is often enough
        if len(val) > 50 and '{' in val:
             print(f"✅ Consistent across all {count} hosts (Hash/Config validated)")
        else:
             print(f"✅ Consistent across all {count} hosts: {val}")
        return False
    else:
        print(f"⚠️  INCONSISTENT ({len(groups)} variations found)")
        # Sort by frequency (descending)
        sorted_groups = sorted(groups.items(), key=lambda item: len(item[1]), reverse=True)

        # Identify majority
        majority_val, majority_hosts = sorted_groups[0]

        for val, hosts in sorted_groups:
            label = val
            if len(str(val)) > 60:
                # If it's a long JSON string (like BIOS settings), hash it or shorten it
                label = f"<Complex Config> (Checksum: {hashlib.md5(str(val).encode()).hexdigest()[:8]})"

            status = "(Majority)" if val == majority_val else "(Outlier)"
            print(f"  - Count: {len(hosts)} | {status} | Value: {label}")
            print(f"    Hosts: {', '.join(sorted(hosts)[:5])} {'...' if len(hosts) > 5 else ''}")
        return True

def deep_compare_bios_attributes(data_map):
    """
    If BIOS attributes differ, find out WHICH specific settings differ.
    """
    # 1. Get all unique attributes keys across all hosts
    all_keys = set()
    host_attributes = {}

    for host, content in data_map.items():
        attrs = content.get('bios_settings', {}).get('Attributes', {})
        if attrs:
            host_attributes[host] = attrs
            all_keys.update(attrs.keys())

    if not host_attributes:
        return

    # 2. Check each key
    diffs = {}
    for key in all_keys:
        values = defaultdict(list)
        for host, attrs in host_attributes.items():
            val = attrs.get(key, "<MISSING>")
            values[val].append(host)

        if len(values) > 1:
            diffs[key] = values

    if diffs:
        print("\n    🔍 Detailed BIOS Attribute Differences:")
        for key, distribution in diffs.items():
            print(f"      - {key}:")
            for val, hosts in distribution.items():
                print(f"        {val!r}: {len(hosts)} hosts ({', '.join(hosts[:3])}...)")

def main():
    if len(sys.argv) < 2:
        print("Usage: redfish_compare.py <results_directory>")
        sys.exit(1)

    results_dir = sys.argv[1]
    if not os.path.exists(results_dir):
        print(f"Directory not found: {results_dir}")
        sys.exit(1)

    data = load_json_files(results_dir)
    if not data:
        print("No JSON data files found.")
        sys.exit(0)

    print(f"Loaded data for {len(data)} hosts.")

    issues_found = False

    # 1. BIOS Version
    if print_group_summary("BIOS Version", compare_field(data, "BIOS Version", extract_bios_version)):
        issues_found = True

    # 2. BMC Version
    if print_group_summary("BMC Version", compare_field(data, "BMC Version", extract_bmc_version)):
        issues_found = True

    # 3. BKC Version
    if print_group_summary("BKC Bundle", compare_field(data, "BKC Bundle", extract_bkc_version)):
        issues_found = True

    # 4. BIOS Settings
    attr_groups = compare_field(data, "BIOS Attributes", extract_bios_attributes)
    if print_group_summary("BIOS Configuration (Attributes)", attr_groups):
        issues_found = True
        deep_compare_bios_attributes(data)

    print("\n" + "="*60)
    if issues_found:
        print("❌ INTEGRITY CHECK FAILED: Inconsistencies detected across cluster.")
        sys.exit(1) # Ansible will see this as a failure
    else:
        print("✅ INTEGRITY CHECK PASSED: All nodes consistent.")
        sys.exit(0)

if __name__ == "__main__":
    main()
