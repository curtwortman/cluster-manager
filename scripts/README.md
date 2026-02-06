# Scripts Directory - Reference Guide

This directory contains automation scripts for RDMA/RCCL testing, system configuration, and diagnostics for AMD GPU + AI-NIC environments.

## Directory Structure

| Directory                           | Description                                                     |
| ----------------------------------- | --------------------------------------------------------------- |
| **[`install/`](install/README.md)** | Installation and upgrade scripts for AI-NIC, ROCm, and MPI/UCX. |
| **[`network/`](network/README.md)** | Fabric discovery, switch configuration, and network facts.      |
| **[`rap/`](rap/README.md)**         | RDMA Auto-Provisioning and QoS configuration.                   |
| **[`test/`](test/README.md)**       | High-performance benchmarking and functional validation.        |
| **[`monitor/`](monitor/README.md)** | Health status, inventory discovery, and system summaries.       |
| **[`debug/`](debug/README.md)**     | Deep-dive hardware and network diagnostics.                     |

---

## Installation & Setup (`install/`)

Scripts for deploying software stacks and driver configuration.

| Script                                                 | Description                                            |
| ------------------------------------------------------ | ------------------------------------------------------ |
| [`ainic_install.sh`](install/ainic_install.sh)         | Install AI-NIC software package and drivers            |
| [`ainic_upgrade.sh`](install/ainic_upgrade.sh)         | Upgrade AI-NIC software package                        |
| [`amd_anp_install.sh`](install/amd_anp_install.sh)     | Install AMD ANP (Accelerated Network Plugin) for RCCL  |
| [`anp_install.sh`](install/anp_install.sh)             | Helper script for ANP installation                     |
| [`metrics_install.sh`](install/metrics_install.sh)     | Install Prometheus node exporters                      |
| [`mpi_ucx_install.sh`](install/mpi_ucx_install.sh)     | Install MPI and UCX libraries with ROCm support        |
| [`rccl_install.sh`](install/rccl_install.sh)           | Install RCCL library from source                       |
| [`rccl_test_install.sh`](install/rccl_test_install.sh) | Install RCCL test suite                                |
| [`perftest_install.sh`](install/perftest_install.sh)   | Install RDMA perftest tools                            |
| [`create_udev_rules.sh`](install/create_udev_rules.sh) | Create udev rules for persistent network device naming |

---

## Network & Fabric Management (`network/`)

Tools for fabric discovery, switch management, and network troubleshooting.

| Script                                                       | Description                                    |
| ------------------------------------------------------------ | ---------------------------------------------- |
| [`fabric_discovery.py`](network/fabric_discovery.py)         | Main engine for discovering fabric topology    |
| [`fabric_analyzer.py`](network/fabric_analyzer.py)           | Analyzes collected fabric data for faults      |
| [`fabric_check.py`](network/fabric_check.py)                 | Validates fabric consistency                   |
| [`fabric_report.py`](network/fabric_report.py)               | Generates summary reports from fabric analysis |
| [`fabric_dashboard.py`](network/fabric_dashboard.py)         | Visualization dashboard generator              |
| [`nic_summary.py`](network/nic_summary.py)                   | Summarize host network health                  |
| [`check_nic_speed.sh`](network/check_nic_speed.sh)           | Verify NIC link speed and status               |
| [`sonic_parser.py`](network/sonic_parser.py)                 | Parse SONiC switch output                      |
| [`switch_config.py`](network/switch_config.py)               | Generate switch configurations                 |
| [`switch_summary.py`](network/switch_summary.py)             | Aggregate switch health metrics                |
| [`rdma-tune.sh`](network/rdma-tune.sh)                       | Apply kernel tuning for RDMA performance       |
| [`scaleout_net.fact`](network/scaleout_net.fact)             | Ansible custom fact for topology detection     |
| [`connection_breakdown.py`](network/connection_breakdown.py) | Analyze heavy connections and errors           |
| [`count_connections.py`](network/count_connections.py)       | Count active RDMA/TCP connections              |

---

## RDMA Auto-Provisioning (`rap/`)

Scripts for automated QoS and congestion control configuration.

| Script                                       | Description                        |
| -------------------------------------------- | ---------------------------------- |
| [`qos_config_pfc.sh`](rap/qos_config_pfc.sh) | Configure QoS and PFC settings     |
| [`dcqcn_config.sh`](rap/dcqcn_config.sh)     | Configure DCQCN congestion control |
| [`disable_acs.sh`](rap/disable_acs.sh)       | Disable ACS on PCIe devices        |

---

## Benchmarking & Verification (`test/`)

Scripts for running performance tests and cluster healthchecks.

| Script                                  | Description                                     |
| --------------------------------------- | ----------------------------------------------- |
| [`agfhc_test.sh`](test/agfhc_test.sh)   | Run AMD GPU Fabric Health Check functional test |
| [`run-rccl.sh`](test/run-rccl.sh)       | Run RCCL benchmarks                             |
| [`run-ib.sh`](test/run-ib.sh)           | Run InfiniBand bandwidth and latency tests      |
| [`run-rdma.sh`](test/run-rdma.sh)       | Run RDMA performance matrix tests               |
| [`config-perf.sh`](test/config-perf.sh) | Apply runtime performance optimizations         |
| [`plot-rccl.py`](test/plot-rccl.py)     | Generate performance plots from benchmark data  |

---

## Monitoring & Inventory (`monitor/`)

Tools for health status tracking and cluster inventory.

| Script                                                                                         | Description                                                  |
| ---------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| [`bios_settings.sh`](monitor/bios_settings.sh)                                                 | Display or configure BIOS settings                           |
| [`compare_bios.py`](monitor/compare_bios.py)                                                   | Compare BIOS settings across multiple nodes                  |
| [`sys_summary.py`](monitor/sys_summary.py)                                                     | Aggregate system health metrics                              |
| [`smc_busscan.sh`](monitor/smc_busscan.sh)                                                     | Scan SMC bus for device topology                             |
| [`parseAllLogs_NDA.py`](monitor/parseAllLogs_NDA.py)                                           | Parse and analyze installation/diagnostic logs               |
| [`smci_pci_crawler_parser_mi355x_onsite.py`](monitor/smci_pci_crawler_parser_mi355x_onsite.py) | specialized parsing tool for MI355x PCIe topology validation |

---

## Diagnostics (`debug/`)

Deep-dive tools for troubleshooting cluster issues.

| Script                                               | Description                                             |
| ---------------------------------------------------- | ------------------------------------------------------- |
| [`ainic_debug.sh`](debug/ainic_debug.sh)             | Diagnostic tool for local AI-NIC status                 |
| [`rdma_client_debug.sh`](debug/rdma_client_debug.sh) | Debug RDMA client connectivity                          |
| [`rdma_server_debug.sh`](debug/rdma_server_debug.sh) | Debug RDMA server connectivity                          |
| [`rccl_diag.sh`](debug/rccl_diag.sh)                 | Collect deep system diagnostics for workload validation |
| [`rccl_minimal.sh`](debug/rccl_minimal.sh)           | Minimal RCCL validation runner                          |
