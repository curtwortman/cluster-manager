# Test & Benchmarking Scripts

Scripts for running performance tests and validating cluster health.

## Available Scripts

### Benchmarks

| Script             | Description                                       |
| ------------------ | ------------------------------------------------- |
| `run-rccl.sh`      | Run RCCL benchmarks (all_reduce, etc.).           |
| `test-rccl.sh`     | Orchestrate comprehensive RCCL benchmark suites.  |
| `run-ib.sh`        | Run InfiniBand bandwidth and latency tests.       |
| `test-ib.sh`       | Orchestrate multiple IB verification tests.       |
| `run-rdma.sh`      | Run RDMA performance matrix tests.                |
| `run-mpi.sh`       | Generic wrapper for MPI jobs.                     |
| `run_rccl_test.sh` | Alternative RCCL test wrapper.                    |
| `pPerftest.sh`     | Performance test wrapper with structured logging. |
| `arp-rccl-test.sh` | ARP-specific RCCL test configuration.             |

### Functional Validation

| Script          | Description                                              |
| --------------- | -------------------------------------------------------- |
| `agfhc_test.sh` | Run AMD GPU Fabric Health Check (AGFHC) functional test. |
| `client.sh`     | Simple RDMA client test script.                          |
| `server.sh`     | Simple RDMA server test script.                          |

### Utilities

| Script           | Description                                      |
| ---------------- | ------------------------------------------------ |
| `setup_env.sh`   | Set environment variables for benchmarks.        |
| `config-perf.sh` | Apply runtime performance optimizations.         |
| `plot-rccl.py`   | Generate performance plots from benchmark data.  |
| `rccl_exec.sh`   | Execute RCCL tests with environment preparation. |
