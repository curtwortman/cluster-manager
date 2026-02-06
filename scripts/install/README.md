# Installation Scripts

Scripts for deploying software stacks and basic system configuration.

## Available Scripts

| Script                 | Description                                                   |
| ---------------------- | ------------------------------------------------------------- |
| `ainic_install.sh`     | Install AI-NIC software package and drivers.                  |
| `ainic_upgrade.sh`     | Upgrade AI-NIC software package.                              |
| `amd_anp_install.sh`   | Install AMD ANP (Accelerated Network Plugin) for RCCL.        |
| `anp_install.sh`       | Helper script for ANP installation.                           |
| `metrics_install.sh`   | Install Prometheus node exporters and collectors.             |
| `mpi_ucx_install.sh`   | Install MPI and UCX libraries with ROCm support.              |
| `rccl_install.sh`      | Install RCCL library from source.                             |
| `rccl_test_install.sh` | Install RCCL test suite.                                      |
| `packages_install.sh`  | Install system packages (essential, dev, python, networking). |
| `create_udev_rules.sh` | Create udev rules for persistent network device naming.       |
| `perftest_install.sh`  | Install perftest tools (RDMA bandwidth/latency).              |

## Usage

Refer to the header comments in each script for detailed arguments and environmental requirements.
