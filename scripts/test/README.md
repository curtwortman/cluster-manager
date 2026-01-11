# Test & Benchmark Scripts

This directory contains scripts for benchmarking RDMA network performance, RCCL collective performance, and general InfiniBand verification.

## Scripts

### Benchmark Orchestration
| Script | Description |
|--------|-------------|
| `run-rccl.sh` | Primary wrapper for running RCCL collective benchmarks (all_reduce, etc.). |
| `test-rccl.sh` | Comprehensive suite runner for multiple RCCL tests. |
| `run-ib.sh` | Wrapper for running InfiniBand/RDMA bandwidth/latency tests. |
| `test-ib.sh` | Suite runner for IB verification tests. |
| `run_rccl_test.sh` | Alternative wrapper for RCCL testing. |

### Configuration & Setup
| Script | Description |
|--------|-------------|
| `setup_env.sh` | Exports necessary environment variables (MPI, ROCm, RCCL paths). Source this script before running tests manually. |
| `config-perf.sh` | Applies system-level performance tunings (CPU governor, memory settings). |

### Diagnostics & Validation
| Script | Description |
|--------|-------------|
| `rccl_diag.sh` | Collects deep system diagnostics (PCIe, NUMA, GPU state) relevant to RCCL performance. |
| [`rccl_minimal.sh`](rccl_minimal.sh) | Minimal RCCL validation runner |
| [`plot-rccl.py`](plot-rccl.py) | Generates plots from RCCL benchmark JSON output. |

## Documentation

- **Testing Guide**: [`AINIC_TEST.md`](../../docs/AINIC_TEST.md)
