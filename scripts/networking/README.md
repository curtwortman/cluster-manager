# Networking Scripts

This directory contains diagnostic, configuration, and analysis tools for the high-performance network fabric.

## Subdirectories

- **[rap](rap/README.md)**: (RDMA Auto-Provisioning) Service scripts for automatic QoS and DCQCN configuration.

## Scripts

### Fabric Analysis
| Script | Description |
|--------|-------------|
| `fabric_discovery.py` | Main discovery engine. Connects to switches and collects state. |
| `fabric_check.py` | Validates fabric topology and connectivity consistency. |
| `fabric_analyzer.py` | Analyzes collected data for faults and performance issues. |
| `fabric_report.py` | Generates human-readable reports from analysis logic. |
| `fabric_dashboard.py` | Generates visual dashboards (Markdown/HTML) of fabric health. |

### Diagnostic Tools
| Script | Description |
|--------|-------------|
| `ainic_debug.sh` | Rapid diagnostic tool for local AI-NIC status. |
| `check_nic_speed.sh` | fast check for link speed/status on all interfaces. |
| `rdma_client_debug.sh` / `rdma_server_debug.sh` | Pair of scripts for debugging point-to-point RDMA connectivity issues. |
| `connection_breakdown.py` | Analyzes active connection state and errors. |
| `count_connections.py` | Statistics on active RDMA/TCP connections. |
| `net_summary.py` | summarized network health view for a node. |

### Configuration & Parsers
| Script | Description |
|--------|-------------|
| `rdma-tune.sh` | Applies detailed kernel tuning for RDMA performance. |
| `scaleout_net.fact` | Ansible custom fact script for network topology detection. |
| `sonic_parser.py` | Library for parsing SONiC switch output (show commands) into JSON. |
| `switch_config.py` | Generates switch configurations based on design specs. |
| `switch_compare.py` | Compares running switch config against intended golden config. |
| `switch_port_info.py` | Extracts detailed port metrics and errors. |
| `switch_summary.py` | Aggregates switch health metrics. |
| [`topology_parser.py`](topology_parser.py) | Parser for graph-based topology definitions |

## Documentation

For detailed guides on using these tools, refer to:

- **Fabric Discovery**:
  - [`FABRIC_DISCOVERY.md`](../../docs/FABRIC_DISCOVERY.md)
  - [`FABRIC_ANALYZER.md`](../../docs/FABRIC_ANALYZER.md)
- **Host Networking**:
  - [`NET_DEBUG.md`](../../docs/NET_DEBUG.md)
  - [`AINIC_DEBUG.md`](../../docs/AINIC_DEBUG.md)
- **Switch Management**:
  - [`SWITCH_GUIDE.md`](../../docs/SWITCH_GUIDE.md)
  - [`SWITCH_DEBUG.md`](../../docs/SWITCH_DEBUG.md)
  - [`SWITCH_CONFIG.md`](../../docs/SWITCH_CONFIG.md)
  - [`SWITCH_COMPARE.md`](../../docs/SWITCH_COMPARE.md)
  - [`SONIC_COMMANDS.md`](../../docs/SONIC_COMMANDS.md)
