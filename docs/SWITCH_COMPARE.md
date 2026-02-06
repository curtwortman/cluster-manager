# Switch Configuration Comparison Tool

## Overview

`switch_compare.py` is a comprehensive Python tool for comparing SONiC CONFIG_DB JSON files between switch clusters. It identifies configuration differences in critical areas: WRED, PFC, ARS, BGP, buffers, and interface settings.

## Features

- ✅ **Multi-format Output**: Text, Markdown, HTML, JSON
- ✅ **15+ Critical Sections**: Compares WRED, PFC, BGP, buffers, ports, QoS maps
- ✅ **Detailed Diff Analysis**: Shows value differences, additions, and removals
- ✅ **HTML Reports**: Beautiful, interactive comparison reports
- ✅ **Exit Codes**: Non-zero exit if differences found (CI/CD friendly)
- ✅ **Section Filtering**: Focus on specific configuration areas

## Installation

No installation required - uses Python 3 standard library only.

```bash
chmod +x scripts/networking/switch_compare.py
```

## Usage

### Basic Comparison (Two Config Files)

```bash
# Compare two switches from different clusters
python3 scripts/networking/switch_compare.py \
  --cluster-a results/switch_config/cluster_a/Rail1-L1/config_db.latest.json \
  --cluster-b results/switch_config/cluster_b/Rail1-L1/config_db.latest.json
```

### Generate HTML Report

```bash
# Create beautiful HTML report for viewing in browser
python3 scripts/networking/switch_compare.py \
  -a results/switch_config/Rail1-L1/config_db.latest.json \
  -b results/switch_config/Rail1-L2/config_db.latest.json \
  --format html \
  --output comparison_report.html

# View report
firefox comparison_report.html
```

### Compare Specific Sections Only

```bash
# Focus on UEC/RoCE critical settings
python3 scripts/networking/switch_compare.py \
  -a cluster_a/Rail1-L1/config_db.latest.json \
  -b cluster_b/Rail1-L1/config_db.latest.json \
  --sections WRED_PROFILE,PFC_WD_TABLE,BUFFER_QUEUE,PORT \
  --format markdown \
  --output wred_pfc_comparison.md
```

### List Available Sections

```bash
# See all CONFIG_DB sections in both files
python3 scripts/networking/switch_compare.py \
  -a config_a.json \
  -b config_b.json \
  --list-sections
```

## Output Formats

### 1. Text (Default)

```tex
Configuration Comparison Summary
==================================================
Cluster A: config_db.latest.json
Cluster B: config_db.latest.json

Sections Compared:  15
Identical Sections: 12
Different Sections: 3
Total Differences:  8
```

### 2. Markdown

Perfect for GitHub/GitLab, includes tables and code blocks:

```markdown
# Switch Configuration Comparison Report

## Summary

| Metric             | Count |
| ------------------ | ----- |
| Sections Compared  | 15    |
| Different Sections | 3     |
```

### 3. HTML

Beautiful interactive report with color coding and badges.

### 4. JSON

Machine-readable output for automation:

```json

{
  "summary": {
    "sections_compared": 15,
    "total_differences": 8
  },
  "differences": { ... }
}
```

## Critical Sections Compared

The tool automatically compares these critical CONFIG_DB sections:

### QoS & Performance

- **WRED_PROFILE**: Drop thresholds, ECN settings (UEC vs RoCE)
- **PFC_WD_TABLE**: Watchdog timers, action (RoCE specific)
- **BUFFER_QUEUE**: Queue profiles and priorities
- **BUFFER_PG**: Priority group configurations
- **BUFFER_PROFILE**: Buffer pool sizes
- **SCHEDULER**: Queue scheduling algorithms
- **QOS_MAP**: DSCP/TC/PG mappings
- **TC_TO_PRIORITY_GROUP_MAP**: Traffic class mappings
- **DSCP_TO_TC_MAP**: DSCP markings

### Networking

- **BGP_NEIGHBOR**: BGP peer configurations and ASNs
- **DEVICE_NEIGHBOR**: LLDP neighbor information
- **PORT**: Interface speeds, MTU, FEC modes
- **PORTCHANNEL**: LAG configurations
- **VLAN**: VLAN definitions

### Security & ACLs

- **ACL_TABLE**: Access control list tables
- **ACL_RULE**: ACL rule definitions

## Workflow Examples

### 1. Compare Clusters Before Migration

```bash
# Export configs from both clusters
ansible-playbook switch_config.yaml -i prod_inventory
ansible-playbook switch_config.yaml -i staging_inventory

# Compare reference configs to current configs
for switch in Rail1-L1 Rail1-L2 Rail1-S1 Rail1-S2 SSP1 SSP2; do
  python3 scripts/networking/switch_compare.py \
    -a results/switch_config/reference/$switch/config_db.latest.json \
    -b results/switch_config/$switch/config_db.latest.json \
    --format html \
    --output diffs/$switch-comparison.html
done
```

### 2. Validate UEC vs RoCE Settings

```bash
# Compare UEC cluster to RoCE cluster
python3 scripts/networking/switch_compare.py \
  -a results/switch_config/uec_cluster/Rail1-L1/config_db.latest.json \
  -b results/switch_config/roce_cluster/Rail1-L1/config_db.latest.json \
  --sections WRED_PROFILE,PFC_WD_TABLE,BUFFER_QUEUE \
  --format markdown > uec_vs_roce.md
```

Expected differences:

- WRED: Lower min/max thresholds for UEC (64/256 vs 256/1024)
- PFC_WD_TABLE: Should be empty/disabled for UEC
- BUFFER_QUEUE: Different profiles for UEC vs RoCE

### 3. CI/CD Integration

```bash
#!/bin/bash
# validate_config_drift.sh
set -e

# Export current config
ansible-playbook switch_config.yaml --limit Rail1-L1

# Compare to baseline
python3 scripts/networking/switch_compare.py \
  -a baseline/Rail1-L1/config_db.baseline.json \
  -b results/switch_config/Rail1-L1/config_db.latest.json \
  --format json > drift_report.json

# Exit with error if differences found
if [ $? -ne 0 ]; then
  echo "❌ Configuration drift detected!"
  python3 scripts/networking/switch_compare.py \
    -a baseline/Rail1-L1/config_db.baseline.json \
    -b results/switch_config/Rail1-L1/config_db.latest.json \
    --format text
  exit 1
fi

echo "✅ Configuration matches baseline"
```

### 4. Audit Trail for Changes

```bash
# Compare before and after a config change
ansible-playbook switch_config.yaml --limit Rail1-L1  # Before

# ... make config changes ...
ansible-playbook switch_config.yaml --limit Rail1-L1  # After

# Find the two timestamped configs
python3 scripts/networking/switch_compare.py \
  -a results/switch_config/Rail1-L1/config_db.20251229_120000.json \
  -b results/switch_config/Rail1-L1/config_db.20251229_140000.json \
  --format html \
  --output audit/change_$(date +%Y%m%d).html
```

## Interpreting Results

### Identical Sections

```text
Sections Compared:  15
Identical Sections: 12
```

✅ **Good**: 12 sections match exactly - configurations are aligned

### Value Differences

```text
### WRED_PROFILE ###

  Value Differences (2 items):

    AZURE_LOSSLESS:
      Cluster A: {'green_min_threshold': '256000', 'green_max_threshold': '1024000', ...}
      Cluster B: {'green_min_threshold': '64000', 'green_max_threshold': '256000', ...}
```

⚠️ **Critical**: WRED thresholds differ - UEC vs RoCE mode mismatch

### Only in One Cluster

```text
  Only in Cluster A (3 items):
    - PFC_WD_TABLE|Ethernet256
    - PFC_WD_TABLE|Ethernet260
```

⚠️ **Config Drift**: Cluster A has PFC watchdog configured, Cluster B doesn't

## Exit Codes

- **0**: No differences found (configs identical)
- **1**: Differences detected

Perfect for CI/CD pipelines to detect configuration drift.

## Common Use Cases

### ✅ Pre-Production Validation

Ensure staging matches production before promoting changes

### ✅ UEC vs RoCE Verification

Confirm UEC clusters have correct lossy settings

### ✅ Multi-Cluster Consistency

Verify all leaf/spine switches have consistent QoS policies

### ✅ Configuration Auditing

Track what changed after maintenance windows

### ✅ Troubleshooting Performance

Identify misconfigurations causing packet drops

## Advanced Examples

### Compare All Switches in Two Clusters

```bash
#!/bin/bash
# compare_all_switches.sh
CLUSTER_A="results/switch_config/cluster_a"
CLUSTER_B="results/switch_config/cluster_b"
OUTPUT_DIR="cluster_comparison_$(date +%Y%m%d)"

mkdir -p $OUTPUT_DIR

for switch_dir in $CLUSTER_A/*/; do
  switch=$(basename $switch_dir)

  if [ -f "$CLUSTER_B/$switch/config_db.latest.json" ]; then
    echo "Comparing $switch..."
    python3 scripts/networking/switch_compare.py \
      -a "$CLUSTER_A/$switch/config_db.latest.json" \
      -b "$CLUSTER_B/$switch/config_db.latest.json" \
      --format html \
      --output "$OUTPUT_DIR/${switch}-comparison.html"
  else
    echo "⚠️  $switch not found in Cluster B"
  fi
done

echo "Reports generated in $OUTPUT_DIR/"
```

### Generate Summary Dashboard

```bash
# Create index of all comparisons
cat > cluster_comparison_$(date +%Y%m%d)/index.html << 'EOF'
<html>
<head><title>Cluster Comparison Dashboard</title></head>
<body>
<h1>Switch Cluster Comparison</h1>
<ul>
EOF

for report in cluster_comparison_*/Rail*.html SSP*.html; do
  switch=$(basename $report .html | cut -d'-' -f1)
  echo "<li><a href='$(basename $report)'>$switch Comparison</a></li>" >> cluster_comparison_$(date +%Y%m%d)/index.html
done

echo "</ul></body></html>" >> cluster_comparison_$(date +%Y%m%d)/index.html
```

## Troubleshooting

### Error: Config file not found

```text
ERROR: Config file not found: results/switch_config/Rail1-L1/config_db.latest.json
```

**Solution**: Run `ansible-playbook switch_config.yaml` first to export configs

### Error: Invalid JSON

```text
ERROR: Invalid JSON in config.json: Expecting ',' delimiter: line 123
```

**Solution**: CONFIG_DB may be corrupted - re-export with `config save -y`

### Empty Differences

If sections show as identical but you expect differences:

1. Check you're comparing the right files (`--list-sections`)
2. Verify timestamps match your expected config state
3. Use `--sections` to focus on specific areas

## Performance

- **Single comparison**: <1 second
- **10-switch cluster**: ~5 seconds
- **HTML generation**: Adds ~0.5s per report
- **Memory**: ~50MB for typical CONFIG_DB files

## See Also

- **switch_debug.yaml**: Health validation (48 checks)
- **switch_config.yaml**: Configuration backup/restore
- **SWITCH_DEBUG.md**: Switch diagnostics documentation

---

**Created**: 2025-12-29
**Version**: 1.0
**Compatibility**: SONiC CONFIG_DB (all versions)
