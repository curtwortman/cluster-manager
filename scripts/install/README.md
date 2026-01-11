# Installation Scripts

This directory contains scripts for installing and configuring software components, including drivers, libraries, and utilities.

## Scripts

| Script | Description |
|--------|-------------|
| `ainic_install.sh` | Installs the AMD AI-NIC software stack (drivers, firmware, tools). |
| `ainic_upgrade.sh` | Upgrades an existing AI-NIC installation. |
| `amd_anp_install.sh` | Installing AMD ANP (Accelerated Network Plugin). |
| `anp_install.sh` | Helper script for ANP installation. |
| `bios_settings.sh` | Tools for viewing and configuring BIOS settings. |
| `compare_bios.py` | Utility to compare BIOS settings across nodes. |
| `create_udev_rules.sh` | Generates consistent udev rules for network interfaces. |
| `metrics_install.sh` | Installs metrics collection tools (Prometheus exporters, etc.). |
| `mpi_ucx_install.sh` | Installs OpenMPI and UCX with ROCm support. |
| `parseAllLogs_NDA.py` | Helper utility for parsing installation/diagnostic logs. |
| `perftest_install.sh` | Installs standard RDMA performance testing tools (`ib_write_bw`, etc.). |
| `rccl_install.sh` | Installs RCCL library from source. |
| `rccl_test_install.sh` | Installs RCCL test suite. |
| `smc_busscan.sh` | Scans the SMC bus for hardware topology verification. |
| `smci_pci_crawler_parser_mi355x_onsite.py` | specialized parsing tool for MI355x PCIe topology validation. |

## Usage

Most scripts are designed to be run directly on the target node and generally require `sudo` privileges.

### `ainic_install.sh`
Installs the full AI-NIC stack.
```bash
sudo ./ainic_install.sh
```

### `metrics_install.sh`
Installs exporters for Prometheus monitoring.
```bash
sudo ./metrics_install.sh
```

### `create_udev_rules.sh`
Generates persistent naming rules for network interfaces.
```bash
sudo ./create_udev_rules.sh
```

## Documentation

- **Installation Guide**: [`AINIC_INSTALL.md`](../../docs/AINIC_INSTALL.md)
- **Upgrade Guide**: [`AINIC_UPGRADE.md`](../../docs/AINIC_UPGRADE.md)
