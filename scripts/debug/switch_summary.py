#!/usr/bin/env python3
"""
Generate consolidated switch_debug summary report from individual switch JSON files.
Displays all switches in a unified table format.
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
    """Determine switch status and return (status_code, status_label, check_summary)."""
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


def generate_matrix_report(results_dir, timestamp, reports, report_type='switch_debug'):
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
        f.write("=" * 210 + "\n")
        f.write(f"   {report_type.upper()} INTERFACE MATRIX\n")
        f.write(f"   Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
        f.write(f"   Run ID: {timestamp}\n")
        f.write("=" * 210 + "\n\n")

        # Table Header
        header = f"{'Hostname':<25} {'Interface':<15} {'Physical':<20} {'IP Address':<18} {'Link':<6} {'Speed':<8} {'RX_OK':<15} {'TX_OK':<15} {'RX_ERR':<10} {'TX_ERR':<10} {'RX_DRP':<10} {'TX_DRP':<10} {'RX_OVR':<10} {'TX_OVR':<10} {'Status':<6}\n"
        separator = "─" * 210 + "\n"
        f.write(header)
        f.write(separator)

        for row in all_rows:
            physical = row.get('physical', 'N/A')
            f.write(f"{row['hostname']:<25} {row['interface']:<15} {physical:<20} {row['ip_address']:<18} {row['link_status']:<6} {row['speed']:<8} "
                    f"{row['RX_OK']:<15} {row['TX_OK']:<15} "
                    f"{row['RX_ERR']:<10} {row['TX_ERR']:<10} {row['RX_DRP']:<10} {row['TX_DRP']:<10} "
                    f"{row['RX_OVR']:<10} {row['TX_OVR']:<10} {row['status']:<6}\n")

        f.write("\n" + "=" * 210 + "\n")
        f.write("END OF MATRIX REPORT\n")
        f.write("=" * 210 + "\n")

    return matrix_file


def generate_report(results_dir, timestamp, report_type='switch_debug'):
    """Generate the consolidated summary report."""
    report_file = f"{results_dir}/{report_type}_summary.{timestamp}.log"
    reports = load_reports(results_dir, timestamp, report_type)

    if not reports:
        print(f"No reports found in {results_dir} matching {report_type} and {timestamp}", file=sys.stderr)
        return None, None

    # Generate the separate matrix report first
    matrix_file = generate_matrix_report(results_dir, timestamp, reports, report_type)

    # Calculate statistics
    total_switches = len(reports)
    failed_switches = sum(1 for r in reports if r.get('has_failures'))
    warning_switches = sum(1 for r in reports if r.get('has_warnings'))
    passing_switches = total_switches - failed_switches

    title = report_type.replace('_', ' ').upper()

    # Generate report
    with open(report_file, 'w') as f:
        # Header (match cpu_debug_summary style: 80 =, 3-space indent)
        f.write("=" * 80 + "\n")
        f.write(f"{title} REPORT\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
        f.write(f"Run ID: {timestamp}\n")
        f.write("=" * 80 + "\n\n")

        # Summary statistics
        f.write("SUMMARY STATISTICS:\n")
        f.write("----------------------------------------\n")
        f.write(f"  Total Switches Checked: {total_switches}\n")
        f.write(f"  Switches with FAILURES: {failed_switches}\n")
        f.write(f"  Switches with WARNINGS: {warning_switches}\n")
        f.write(f"  Switches PASSING: {passing_switches}\n")
        f.write("----------------------------------------\n")
        f.write("\n")

        # Add link to matrix report
        f.write(f"INTERFACE MATRIX REPORT: {matrix_file}\n\n")

        f.write("=" * 80 + "\n\n")

        # Unified switch table
        f.write("ALL SWITCHES:\n")
        f.write("=" * 80 + "\n\n")

        for i, report in enumerate(reports, 1):
            status_code, status_icon, status_summary = get_status_summary(report)

            # Switch header
            f.write(f"{i}. [{status_code}] {status_icon} {report['hostname']} ({report['host']})\n")
            f.write(f"    Status: {status_summary}\n")
            f.write(f"    Detail Log: {report.get('detail_log', 'N/A')}\n")

            # Check details (for failures and warnings)
            if status_code in ('FAIL', 'WARN'):
                write_check_details(f, report, status_code)

            # Display all checks for reference
            if report.get('all_checks'):
                f.write(f"    All Checks ({len(report['all_checks'])}):\n")
                for check in report['all_checks']:
                    check_status = '❌' if 'FAIL' in check else ('⚠️' if 'WARN' in check else '✅')
                    f.write(f"      {check_status} {check}\n")

            # Separator between switches
            if i < total_switches:
                f.write("\n" + "-" * 100 + "\n\n")

        # Footer
        f.write("\n" + "=" * 80 + "\n")
        f.write("END OF SUMMARY REPORT\n")
        f.write("=" * 80 + "\n")

    return report_file, matrix_file


def main():
    """Main entry point."""
    if len(sys.argv) < 3:
        print("Usage: switch_summary.py <results_dir> <timestamp> [report_type]")
        sys.exit(1)

    results_dir = sys.argv[1]
    timestamp = sys.argv[2]
    report_type = sys.argv[3] if len(sys.argv) > 3 else 'switch_debug'

    report_file, matrix_file = generate_report(results_dir, timestamp, report_type)

    if report_file:
        print(f"Summary Report: {report_file}")
    if matrix_file:
        print(f"Matrix Table:   {matrix_file}")


if __name__ == "__main__":
    main()
