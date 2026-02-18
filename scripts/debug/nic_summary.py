#!/usr/bin/env python3
"""
Generate consolidated nic_debug summary report from individual node JSON files.
Displays all nodes in a unified table format with NIC hardware details.
"""
import json
import glob
import sys
from datetime import datetime


def load_reports(results_dir, timestamp, report_prefix):
    """Load all report JSON files for the given timestamp and prefix."""
    reports = []
    pattern = f"{results_dir}/*/{report_prefix}_summary.{timestamp}.json"

    for json_file in glob.glob(pattern):
        try:
            with open(json_file, 'r') as f:
                reports.append(json.load(f))
        except Exception as e:
            print(f"Error reading {json_file}: {e}", file=sys.stderr)

    # Sort by hostname
    reports.sort(key=lambda x: x.get('hostname', 'unknown'))
    return reports


def get_status_summary(report):
    """Determine node status and return (status_code, status_label, check_summary)."""
    # Net Info (No failure keys)
    if 'has_failures' not in report:
        return ('INFO', 'ℹ', 'node info collected')

    # Net Debug
    # Net Debug
    all_checks = report.get('all_checks', [])
    num_fails = len(report.get('failed_checks', []))
    num_warns = len(report.get('warning_checks', []))
    num_pass = sum(1 for c in all_checks if 'PASS' in c)
    num_skip = sum(1 for c in all_checks if 'SKIP' in c)

    summary = f"{num_pass} PASS, {num_fails} FAIL, {num_warns} WARN, {num_skip} SKIP"

    if report.get('has_failures'):
        return ('FAIL', '❌', summary)
    elif report.get('has_warnings'):
        return ('WARN', '⚠️', summary)
    else:
        return ('PASS', '✅', summary)


def write_nic_table(f, report):
    """Write NIC details table for a node."""
    hostname = report.get('hostname', 'Unknown')

    # Check if we have port data and it's not empty
    if report.get('port') and report['port'].get('nic'):
        # JSON-based generation using Ansible Facts (preferred)
        f.write("Hostname                   Interface    BDF           MAC Address        Port UUID                             RDMA Dev  IP Address       Link   Speed  FEC Uncorr  TxBad   RxBad   TxPause  RxPause  Status\n")
        f.write("─────────────────────────  ───────────  ────────────  ─────────────────  ────────────────────────────────────  ────────  ───────────────  ─────  ─────  ──────────  ──────  ──────  ───────  ───────  ──────\n")

        # Build map of MAC -> Interface Details from 'interfaces' fact
        # interfaces fact format: [{'iface': 'enp193s0', 'ip': '1.2.3.4', 'mac': '00:11:22...', 'rdma_dev': 'ioni_0', 'pci': '0000:c1:00.0'}]
        mac_to_iface = {}
        for iface in report.get('interfaces', []):
            if 'mac' in iface and iface['mac'] != 'N/A':
                mac_to_iface[iface['mac']] = iface

        # Build map of UUID -> Stats from 'port_stats' fact
        # port_stats format: {'nic': [{'id': 'uuid', 'port': [{'statistics': {'rsfec_uncorrectable_word': ...}}]}]}
        uuid_to_stats = {}
        if report.get('port_stats') and report['port_stats'].get('nic'):
            for nic in report['port_stats'].get('nic', []):
                nic_id = nic.get('id')
                if nic_id and nic.get('port'):
                    # Assume single port per NIC entry or take first
                    stats = nic['port'][0].get('statistics', {})
                    uuid_to_stats[nic_id] = stats

        # Parse NICCTL Port JSON
        # Structure: {'nic': [{'id': 'uuid', 'port': [{'status': {'mac_address': '...', ...}}]}]}
        port_data = report['port']
        for nic in port_data.get('nic', []):
            port_uuid = nic.get('id', 'N/A')
            for p in nic.get('port', []):
                status = p.get('status', {})
                mac = status.get('mac_address', 'N/A').strip().lower()
                link = status.get('operational_status', 'N/A')
                speed = status.get('port_speed', 'N/A')

                # Default values
                ifname = "Unknown"
                bdf = "Unknown"
                ip = "N/A"
                rdma = "N/A"

                # Match against system interfaces
                if mac in mac_to_iface:
                    details = mac_to_iface[mac]
                    ifname = details.get('iface', 'Unknown')
                    bdf = details.get('pci', 'Unknown')
                    ip = details.get('ip', 'N/A')
                    rdma = details.get('rdma_dev', 'N/A')

                # Get Stats
                stats = uuid_to_stats.get(port_uuid, {})
                rsfec = stats.get('rsfec_uncorrectable_word', 'N/A')
                tx_bad = stats.get('frames_tx_bad', 'N/A')
                rx_bad = stats.get('frames_rx_bad_all', 'N/A')
                tx_pause = stats.get('frames_tx_pause', 'N/A')
                rx_pause = stats.get('frames_rx_pause', 'N/A')
                port_status = 'BAD' if link == 'DOWN' or speed != '400G' or rsfec != '0' or tx_bad != '0' or rx_bad != '0' or tx_pause != '0' or rx_pause != '0' else 'GOOD'

                f.write(f"{hostname:<26} {ifname:<12} {bdf:<13} {mac:<18} {port_uuid:<37} {rdma:<9} {ip:<16} {link:<6} {speed:<6} {rsfec:<11} {tx_bad:<7} {rx_bad:<7} {tx_pause:<8} {rx_pause:<8} {port_status:<6}\n")
        return

    # Fallback: display basic interface info if available
    if report.get('interfaces'):
        f.write("Hostname                  Interface     BDF           MAC Address        RDMA Dev  IP Address       Status\n")
        f.write("────────────────────────  ───────────  ────────────  ─────────────────  ────────  ───────────────  ──────\n")
        for iface in report.get('interfaces', []):
            ifname = iface.get('iface', 'Unknown')
            bdf = iface.get('pci', 'Unknown')
            mac = iface.get('mac', 'N/A')
            rdma = iface.get('rdma_dev', 'N/A')
            ip = iface.get('ip', 'N/A')
            # Show only ionic interfaces (RDMA capable)
            if iface.get('driver') == 'ionic':
                f.write(f"{hostname:<26} {ifname:<12} {bdf:<13} {mac:<18} {rdma:<9} {ip:<16} (basic)\n")
        return

    f.write("      (No Pollara NICs detected or missing details)\n")


def write_check_details(f, report, status_code):
    """Write failed/warning check details if applicable."""
    if status_code == 'FAIL':
        if report.get('failed_checks'):
            f.write(f"    FAILED ({len(report['failed_checks'])}):\n")
            for check in report['failed_checks']:
                f.write(f"      ❌ {check}\n")
        if report.get('warning_checks'):
            f.write(f"    WARNINGS ({len(report['warning_checks'])}):\n")
            for check in report['warning_checks']:
                f.write(f"      ⚠️ {check}\n")
    elif status_code == 'WARN':
        if report.get('warning_checks'):
            f.write(f"    WARNINGS ({len(report['warning_checks'])}):\n")
            for check in report['warning_checks']:
                f.write(f"      ⚠️ {check}\n")


def generate_matrix_report(results_dir, timestamp, reports, report_type='nic_debug'):
    """Generate a separate matrix log file with interface details."""
    matrix_file = f"{results_dir}/{report_type}_matrix.{timestamp}.log"

    # Collect all rows from all reports for global sorting
    all_rows = []
    for report in reports:
        hostname = report.get('hostname', 'unknown')
        matrix_data = report.get('interface_matrix', [])

        for row in matrix_data:
            # Create a shallow copy and add hostname
            r = row.copy()
            r['hostname'] = hostname
            all_rows.append(r)

    # Sort Priority: BAD=0, GOOD=1, DOWN=2
    status_priority = {'BAD': 0, 'GOOD': 1, 'DOWN': 2}

    # Sort by Status, then Hostname, then Interface
    all_rows.sort(key=lambda x: (
        status_priority.get(x.get('status', 'GOOD'), 99),
        x.get('hostname', ''),
        x.get('interface', '')
    ))

    with open(matrix_file, 'w') as f:
        f.write("=" * 200 + "\n")
        f.write(f"   {report_type.upper()} INTERFACE MATRIX\n")
        f.write(f"   Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
        f.write(f"   Run ID: {timestamp}\n")
        f.write("=" * 230 + "\n\n")

        # Table Header - matching the requested format
        header = f"{'Hostname':<25} {'Interface':<12} {'BDF':<13} {'MAC Address':<18} {'Port UUID':<37} {'RDMA Dev':<10} {'IP Address':<16} {'Link':<6} {'Speed':<7} {'FEC Uncorr':<11} {'TxBad':<7} {'RxBad':<7} {'TxPause':<8} {'RxPause':<8} {'Status':<6}\n"
        separator = "─" * 230 + "\n"
        f.write(header)
        f.write(separator)

        for row in all_rows:
            f.write(f"{row['hostname']:<25} {row['interface']:<12} {row['bdf']:<13} {row.get('mac', 'N/A'):<18} {row.get('port_uuid', 'N/A'):<37} {row['rdma_dev']:<10} "
                    f"{row['ip_address']:<16} {row['link_status']:<6} {row['speed']:<7} {row['RX_ERR']:<11} {row['TX_BAD']:<7} {row['RX_BAD']:<7} "
                    f"{row['TX_PAUSE']:<8} {row['RX_PAUSE']:<8} {row['status']:<6}\n")

        f.write("\n" + "=" * 230 + "\n")
        f.write("END OF MATRIX REPORT\n")
        f.write("=" * 230 + "\n")

    return matrix_file



def generate_report(results_dir, timestamp, report_type='nic_debug'):
    """Generate the consolidated summary report."""
    report_file = f"{results_dir}/{report_type}_summary.{timestamp}.log"
    reports = load_reports(results_dir, timestamp, report_type)

    if not reports:
        print(f"No reports found in {results_dir} matching {report_type} and {timestamp}", file=sys.stderr)
        return None, None

    # Generate the separate matrix report first
    matrix_file = generate_matrix_report(results_dir, timestamp, reports, report_type)

    # Calculate statistics (only for debug type)
    total_nodes = len(reports)
    is_debug = (report_type == 'nic_debug')

    if is_debug:
        failed_nodes = sum(1 for r in reports if r.get('has_failures'))
        warning_nodes = sum(1 for r in reports if r.get('has_warnings'))
        passing_nodes = total_nodes - failed_nodes # Fix logic: passing is what remains

    title = report_type.replace('_', ' ').upper()

    # Generate report
    with open(report_file, 'w') as f:
        # Header (match cpu_debug_summary style: 80 =, 3-space indent)
        f.write("=" * 80 + "\n")
        f.write(f"{title} REPORT\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
        f.write(f"Run ID: {timestamp}\n")
        f.write("=" * 80 + "\n\n")

        # Summary statistics (Debug only)
        if is_debug:
            f.write("SUMMARY STATISTICS:\n")
            f.write("----------------------------------------\n")
            f.write(f"  Total Nodes Checked: {total_nodes}\n")
            f.write(f"  Nodes with FAILURES: {failed_nodes}\n")
            f.write(f"  Nodes with WARNINGS: {warning_nodes}\n")
            f.write(f"  Nodes PASSING: {passing_nodes}\n")
            f.write("----------------------------------------\n")
            f.write("\n")

            # Add link to matrix report
            f.write(f"INTERFACE MATRIX REPORT: {matrix_file}\n\n")
            f.write("=" * 80 + "\n\n")

        # Unified node table
        f.write("ALL NODES:\n")
        f.write("=" * 80 + "\n\n")

        for i, report in enumerate(reports, 1):
            status_code, status_icon, status_summary = get_status_summary(report)

            # Node header
            f.write(f"{i}. [{status_code}] {status_icon} {report['hostname']} ({report['host']})\n")
            if is_debug:
                f.write(f"    Status: {status_summary}\n")
                f.write(f"    Detail Log: {report.get('detail_log', 'N/A')}\n")

            # Check details (for failures and warnings)
            if status_code in ('FAIL', 'WARN'):
                write_check_details(f, report, status_code)

            # Display all checks for reference
            if report.get('all_checks'):
                f.write(f"    All Checks ({len(report['all_checks'])}):\n")
                for check in report['all_checks']:
                    check_status = '❌' if 'FAIL' in check else ('⚠️' if 'WARN' in check else ('ℹ️' if 'INFO' in check else '✅'))
                    f.write(f"      {check_status} {check}\n")

            # NIC details table
            f.write("    NIC Details:\n")
            write_nic_table(f, report)

            # Separator between nodes
            if i < total_nodes:
                f.write("\n" + "-" * 100 + "\n\n")

        # Footer
        f.write("\n" + "=" * 80 + "\n")
        f.write("END OF SUMMARY REPORT\n")
        f.write("=" * 80 + "\n")

    return report_file, matrix_file


def main():
    """Main entry point."""
    if len(sys.argv) < 3:
        print("Usage: nic_summary.py <results_dir> <timestamp> [report_type]")
        sys.exit(1)

    results_dir = sys.argv[1]
    timestamp = sys.argv[2]
    report_type = sys.argv[3] if len(sys.argv) > 3 else 'nic_debug'

    report_file, matrix_file = generate_report(results_dir, timestamp, report_type)

    if report_file:
        print(f"Summary Report: {report_file}")
    if matrix_file:
        print(f"Matrix Table:   {matrix_file}")

    if not report_file:
        sys.exit(1)


if __name__ == "__main__":
    main()
