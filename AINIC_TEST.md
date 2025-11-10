# Pollara AI-NIC Benchmarking Test Reference

## Pre-Checks

- Configure and validate IP connectivity between AI-NIC devices across hosts.
- Ensure PFC is configured on Pollara – also enable it on intermediate switches with matching no-drop queue values.
- Ensure MTU is set to 9K on interfaces and intermediate switches.
- Make sure AI-NIC Host Tools are installed (installs ib-perf tools).
- Match QP, message size, etc., across server and client when running IB test.
- For GPU-to-GPU, build IB with ROCm option.
- If using RDMA CM (“-R”), specify source interface with --bind_source_ip for chosen RoCE device.
- Use TransferBench to determine the nearest NIC to a GPU.
- With kernel v6.8+, run installer with 1.117.1-a-31 or later.

## Running IB Benchmark

IB tests are available at:

`/ainic_bundle-version/host_sw_pkg/rdmadriver/src/drivers-linux/perftest/`

**_IB CLI Options_**

- `ib_write_bw`: RDMA write ops.
- `-d`: RoCE device name.
- `-i`: Port number for RoCE device.
- `-x`: GID index.
- `-s`: message size (bytes).
- `-q`: Number of Queue Pairs.
- `-D`: Duration (seconds).
- `--tclass`: Traffic Class value.
- `-b`: Bidirectional.
- `-F`: New connection per iteration.
- `--report_gbits`: Bandwidth in Gbps.
- `-p`: Port number for connections.

Other relevant commands:

- `numactl --cpunodebind=netdev:<eth_int>`: CPU cores from NUMA node.
- `numactl --localalloc`: Memory from NUMA node.

## Show GID Device Info Example

Server:

```bash
amd@mia1-p01-g01:~$ ip -br a
lo               UNKNOWN        127.0.0.1/8 ::1/128
enp81s0f0np0     DOWN
eno1             UP             10.36.40.109/21 fe80::925a:8ff:fe26:4c10/64
eno0             UP             10.24.16.109/21 fe80::925a:8ff:fe26:4c20/64
tw-eth3          UP             10.101.1.131/31 fe80::690:81ff:fe36:8a30/64
enp81s0f1np1     DOWN
tw-eth0          UP             10.101.1.101/31 fe80::690:81ff:fe36:b0b8/64
tw-eth2          UP             10.101.1.121/31 fe80::690:81ff:fe36:8850/64
tw-eth1          UP             10.101.1.111/31 fe80::690:81ff:fe36:c498/64
tw-eth7          UP             10.101.1.171/31 fe80::690:81ff:fe36:7f38/64
tw-eth4          UP             10.101.1.141/31 fe80::690:81ff:fe36:bb20/64
tw-eth6          UP             10.101.1.161/31 fe80::690:81ff:fe36:89d0/64
tw-eth5          UP             10.101.1.151/31 fe80::690:81ff:fe36:c540/64
enxbe3af2b6059f  DOWN
docker0          DOWN           172.17.0.1/16
amd@mia1-p01-g01:~$ show_gid
DEV     PORT    INDEX   GID                                     IPv4            VER     DEV
---     ----    -----   ---                                     ------------    ---     ---
rdma0   1       0       fe80:0000:0000:0000:0690:81ff:fe36:b0b8                 v2      tw-eth0
rdma0   1       1       0000:0000:0000:0000:0000:ffff:0a65:0165 10.101.1.101    v2      tw-eth0
rdma1   1       0       fe80:0000:0000:0000:0690:81ff:fe36:c498                 v2      tw-eth1
rdma1   1       1       0000:0000:0000:0000:0000:ffff:0a65:016f 10.101.1.111    v2      tw-eth1
rdma2   1       0       fe80:0000:0000:0000:0690:81ff:fe36:8850                 v2      tw-eth2
rdma2   1       1       0000:0000:0000:0000:0000:ffff:0a65:0179 10.101.1.121    v2      tw-eth2
rdma3   1       0       fe80:0000:0000:0000:0690:81ff:fe36:8a30                 v2      tw-eth3
rdma3   1       1       0000:0000:0000:0000:0000:ffff:0a65:0183 10.101.1.131    v2      tw-eth3
rdma4   1       0       fe80:0000:0000:0000:0690:81ff:fe36:bb20                 v2      tw-eth4
rdma4   1       1       0000:0000:0000:0000:0000:ffff:0a65:018d 10.101.1.141    v2      tw-eth4
rdma5   1       0       fe80:0000:0000:0000:0690:81ff:fe36:c540                 v2      tw-eth5
rdma5   1       1       0000:0000:0000:0000:0000:ffff:0a65:0197 10.101.1.151    v2      tw-eth5
rdma6   1       0       fe80:0000:0000:0000:0690:81ff:fe36:89d0                 v2      tw-eth6
rdma6   1       1       0000:0000:0000:0000:0000:ffff:0a65:01a1 10.101.1.161    v2      tw-eth6
rdma7   1       0       fe80:0000:0000:0000:0690:81ff:fe36:7f38                 v2      tw-eth7
rdma7   1       1       0000:0000:0000:0000:0000:ffff:0a65:01ab 10.101.1.171    v2      tw-eth7
n_gids_found=16
```

Client:

```bash
amd@mia1-p01-g02:~$ ip -br a
lo               UNKNOWN        127.0.0.1/8 ::1/128
enp81s0f0np0     DOWN
eno1             UP             10.36.40.110/21 fe80::925a:8ff:fe26:4d10/64
tw-eth3          UP             10.101.2.131/31 fe80::690:81ff:fe38:190/64
eno0             UP             10.24.16.110/21 fe80::925a:8ff:fe26:48a0/64
enp81s0f1np1     DOWN
tw-eth0          UP             10.101.2.101/31 fe80::690:81ff:fe38:53c8/64
tw-eth2          UP             10.101.2.121/31 fe80::690:81ff:fe38:4cf0/64
tw-eth1          UP             10.101.2.111/31 fe80::690:81ff:fe38:1f0/64
tw-eth7          UP             10.101.2.171/31 fe80::690:81ff:fe37:2a98/64
tw-eth4          UP             10.101.2.141/31 fe80::690:81ff:fe38:54e8/64
tw-eth6          UP             10.101.2.161/31 fe80::690:81ff:fe38:5c20/64
tw-eth5          UP             10.101.2.151/31 fe80::690:81ff:fe37:6008/64
enxbe3af2b6059f  DOWN
docker0          DOWN           172.17.0.1/16
amd@mia1-p01-g02:~$ show_gid
DEV     PORT    INDEX   GID                                     IPv4            VER     DEV
---     ----    -----   ---                                     ------------    ---     ---
rdma0   1       0       fe80:0000:0000:0000:0690:81ff:fe38:53c8                 v2      tw-eth0
rdma0   1       1       0000:0000:0000:0000:0000:ffff:0a65:0265 10.101.2.101    v2      tw-eth0
rdma1   1       0       fe80:0000:0000:0000:0690:81ff:fe38:01f0                 v2      tw-eth1
rdma1   1       1       0000:0000:0000:0000:0000:ffff:0a65:026f 10.101.2.111    v2      tw-eth1
rdma2   1       0       fe80:0000:0000:0000:0690:81ff:fe38:4cf0                 v2      tw-eth2
rdma2   1       1       0000:0000:0000:0000:0000:ffff:0a65:0279 10.101.2.121    v2      tw-eth2
rdma3   1       0       fe80:0000:0000:0000:0690:81ff:fe38:0190                 v2      tw-eth3
rdma3   1       1       0000:0000:0000:0000:0000:ffff:0a65:0283 10.101.2.131    v2      tw-eth3
rdma4   1       0       fe80:0000:0000:0000:0690:81ff:fe38:54e8                 v2      tw-eth4
rdma4   1       1       0000:0000:0000:0000:0000:ffff:0a65:028d 10.101.2.141    v2      tw-eth4
rdma5   1       0       fe80:0000:0000:0000:0690:81ff:fe37:6008                 v2      tw-eth5
rdma5   1       1       0000:0000:0000:0000:0000:ffff:0a65:0297 10.101.2.151    v2      tw-eth5
rdma6   1       0       fe80:0000:0000:0000:0690:81ff:fe38:5c20                 v2      tw-eth6
rdma6   1       1       0000:0000:0000:0000:0000:ffff:0a65:02a1 10.101.2.161    v2      tw-eth6
rdma7   1       0       fe80:0000:0000:0000:0690:81ff:fe37:2a98                 v2      tw-eth7
rdma7   1       1       0000:0000:0000:0000:0000:ffff:0a65:02ab 10.101.2.171    v2      tw-eth7
n_gids_found=16
```

## IB CLI – Duration Based

**Start the server:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ib_write_bw -d rdma0 -i 1 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001
```

**Start IB client (server mgmt IP is 10.24.16.109):**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ib_write_bw -d rdma0 -i 1 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 10.24.16.109
```

## IB CLI – Sweep Size

**Start the server:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ib_write_bw -d rdma0 -i 1 -F -x 1 -q 4 -b --tclass 96 -a --report_gbits -p 5001
```

**Start the client:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ib_write_bw -d rdma0 -i 1 -F -x 1 -q 4 -b --tclass 96 -a --report_gbits -p 5001 10.24.16.109
```

### GPU2GPU (Peermem)

**Verify PeerMem:**

```bash
lsmod | grep ib_peer_mem
```

**Check ROCm option:**

```bash
$PERTEST/ib_write_bw -h | grep -i rocm
```

**If not present, build perftest:**

```bash
cd host_sw_pkg/rdmadriver/src/drivers-linux/perftest
./autogen.sh
./configure --prefix=$(pwd) --enable-rocm --with-rocm=/opt/rocm
make
make install
```

## NIC to GPU Affinity (TransferBench Usage)

Sample output:

```bash
NIC  | Device Name | Active | PCIe Bus ID  | NUMA | Closest GPU(s) | GID Index | GID Descriptor
-----+-------------+--------+--------------+------+----------------+-----------+-------------------
0    | rdma0       | Yes    | 0000:0d:00.0 | 0    | 0              | 1         | RoCEv2 IPv4-mapped IPv6
```

_NIC GPU affinity may not be symmetric._

## IB CLI – GPU2GPU Duration Based

**Server:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ./ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 --use_rocm=0
```

**Client:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ./ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 --use_rocm=0 10.24.16.109
```

## DMABuf Support

**Verify kernel:**

```bash
grep -e 'CONFIG_PCI_P2PDMA\|CONFIG_DMABUF_MOVE_NOTIFY\|CONFIG_UDMABUF' /boot/config-$(uname -r)
```

**Build rdma-perftest for DMABuf:**

```bash
export AINIC_DIR=${HOME}/ainic_sw
cd ${AINIC_DIR}
git clone https://github.com/ROCm/rdma-perftest.git
export RDMA_PERFTEST=${AINIC_DIR}/rdma-perftest
cd $RDMA_PERFTEST
./autogen.sh
./configure --prefix=${RDMA_PERFTEST}/install -enable-rocm --with-rocm=/opt/rocm --enable-rocm-dmabuf
make
make install
```

**Check options:**

```bash
cd ${RDMA_PERFTEST}/install/bin
./ib_write_bw --help | grep rocm
```

**Server: Sample DMAbuf run:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ${RDMA_PERFTEST}/ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 --use_rocm=0 --use_rocm_dmabuf
```

**Client:**

```bash
numactl --cpunodebind=netdev:tw-eth0 --localalloc \
    ${RDMA_PERFTEST}/ib_write_bw -d rdma0 -i 1 -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 10.24.16.109 --use_rocm=0 --use_rocm_dmabuf
```

### RCCL Benchmarking

**Pre-checks**

- Ensure UCX, MPI, RCCL, RCC-Tests and AMD-ANP built as documented.
- Run fabric ping test.
- Configure PFC/DCQCN and QoS across NICs and switches.
- Run both CPU2CPU and GPU2GPU IB tests.

**Sample RCCL script:**

```bash
#!/bin/bash
# Copyright(C) Advanced Micro Devices, Inc. All rights reserved.
# COLLECTIVE=${1:-all_reduce}
# START_MSG_SIZE=${2:-16}
# END_MSG_SIZE=${3:-16G}
# NUM_ITER=${4:-20}
# NUM_WARMUP=${5:-5}
NUM_GPUS_PER_NODE=8
NUM_CHANNEL=64
NUM_QP_PER_CHANNEL=${6:-1}
RCCL_OVER_VF=0
# ... Other variables ...
export PATH=${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH}
export LD_LIBRARY_PATH=...
export NUM_PROCESS=$((NUM_GPUS_PER_NODE*${#compute_nodes[@]}))
export HOST_LIST=${host_str}
# ... MPI run statement follows ...
set -x
${OMPI_INSTALL_DIR}/bin/mpirun --np ${NUM_PROCESS} --allow-run-as-root \
    -H ${HOST_LIST} \
    --bind-to numa \
    -x NCCL_IB_GID_INDEX=1 \
    -x NCCL_GDR_FLUSH_DISABLE=1 \
    -x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 \
    -x NCCL_GDRCOPY_ENABLE=0 \
    -x PATH=${PATH} \
    -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
    -x NCCL_IB_HCA=${NCCL_IB_HCA_LIST} \
    --mca btl ^vader,openib \
    -mca btl_tcp_if_include ${OOB_IF} \
    -x NCCL_IB_QPS_PER_CONNECTION=${NUM_QP_PER_CHANNEL} \
    -x NCCL_TOPO_DUMP_FILE=/tmp/system_run2.txt \
    # ... other flags ...
    ${PER_NET_PEER_ARG_OPT_STR} \
    ${EXT_STR} \
    -x LD_PRELOAD=${ANP_HOME_DIR}/build/librccl-net.so:${RCCL_HOME_DIR}/build/release/librccl.so.1.0 \
    ${RCCL_TESTS}/build/${COLLECTIVE}_perf -b ${START_MSG_SIZE} -e ${END_MSG_SIZE} -f 2 -g 1 -n ${NUM_ITER} -c 1 -w ${NUM_WARMUP}
```

### Running RCCL Benchmark Using DMABUF

To enable DMABUF support for RCCL benchmarks, use the environment variable flag in your `mpirun` command:

```bash
-x NCCL_DMABUF_ENABLE=1
```

#### Script Options Flag Usage

- **ROCM_PATH**
  Set this variable to the correct ROCm installation path.
- **HOSTN_IP**
  Set the IP addresses of the hosts used in testing.
  _Usually given as a comma-separated list; script example is for 2 nodes._
- **COLLECTIVE**
  Set to one of the supported collectives:
  `all_reduce`, `all_gather`, `reduce_scatter`, `broadcast`, `alltoall`, or `alltoallv`.
  _Default value: `all_reduce` if not provided as an argument._
- **START_MSG_SIZE**
  Smallest message size to test or minimum payload, in bytes.
  _Default value: `1K` if not provided as an argument._
- **END_MSG_SIZE**
  Upper limit for payload size.
  _Default value: `16G` if not provided as an argument._
- **NUM_ITER**
  Number of measurement iterations to test each size before gathering statistics.
  _Default value: `20` if not provided as an argument._
- **NUM_WARMUP**
  Number of warmup iterations before starting measurements.
  _Default value: `5` if not provided as an argument._
- **/home/amd/ompi-4.1.6/install/bin/mpirun**
  Set this to the correct MPI path for your cluster.
- **np 16**
  Total number of processes to launch.
  _Set this to the number of GPUs in the cluster. Example: 2 nodes × 8 GPUs each = 16._
- **NCCL_IB_HCA**
  Specify RoCEv2 HCAs to use for this test.
  _Example: use 8 RoCEv2 HCAs with identical names across all cluster nodes._
- **UCX_NET_DEVICES**
  Specify NICs to use for UCX.
  _Example: use 8 NICs with identical naming across nodes._
- **mca btl_tcp_if_include mgmt-net0**
  Specify which management interface MPI should use for TCP communication between ranks.
  _Example: configure the management network for control-plane MPI traffic._

---

## Quick Start CLI Summary

### 1. Validate AI-NIC/Network Connectivity

```bash
ping <remote_AINIC_IP>
ethtool <nic_name>
```

### 2. Check NUMA Affinity and RDMA Devices

```bash
rocm-smi --showtoponuma                 # GPU to NUMA map
for iface in $(ls /sys/class/net/ | grep -Ev '^(lo|docker)'); do \
  numa_node=$(cat /sys/class/net/$iface/device/numa_node 2>/dev/null); \
  echo "$iface NUMA: $numa_node"; \
done
show_gid                                # Get RoCE device info
```

### 3. CPU-to-CPU Bandwidth Test

**Server:**

```bash
numactl --cpunodebind=netdev:<server_nic> --localalloc \
  ib_write_bw -d <roce_device> -i <port> -D 60 -F -x 1 -q 4 --tclass 96 -s 1M --report_gbits -b -p 5001
```

**Client:**

```bash
numactl --cpunodebind=netdev:<client_nic> --localalloc \
  ib_write_bw -d <roce_device> -i <port> -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 <server_IP>
```

### 4. GPU-to-GPU Bandwidth Test (ROCm PeerMem/DMABuf)

**Check PeerMem loaded:**

```bash
lsmod | grep ib_peer_mem
```

**Server:**

```bash
PERFTEST_INSTALL_DIR=/opt/rdma-perftest/install/bin
numactl --cpunodebind=netdev:<server_nic> --localalloc \
  $PERFTEST_INSTALL_DIR/ib_write_bw -d <roce_device> -i <port> -D 60 -F -x 1 -q 4 --tclass 96 -s 1M --report_gbits -b -p 5001 --use_rocm=<gpu_id>
```

**Client:**

```bash
PERFTEST_INSTALL_DIR=/opt/rdma-perftest/install/bin
numactl --cpunodebind=netdev:<client_nic> --localalloc \
  $PERFTEST_INSTALL_DIR/ib_write_bw -d <roce_device> -i <port> -D 60 -F -x 1 -q 4 -b --tclass 96 -s 1M --report_gbits -p 5001 --use_rocm=<gpu_id> <server_IP>
```

**Check kernel DMABuf support:**

```bash
grep -e 'CONFIG_PCI_P2PDMA\|CONFIG_DMABUF_MOVE_NOTIFY\|CONFIG_UDMABUF' /boot/config-$(uname -r)
```

### 5. Running RCCL Benchmark with DMABUF

**Include this flag in the mpirun command:**

```bash
-x NCCL_DMABUF_ENABLE=1
```

**Minimal `mpirun` template:**

```bash
${OMPI_INSTALL_DIR}/mpirun --allow-run-as-root -np <num_gpus> \
  --mca pml ucx --mca btl ^openib --mca btl_tcp_if_include=<mgmt_if> \
  -x NCCL_DMABUF_ENABLE=1 \
  -x PATH=${OMPI_INSTALL_DIR}/bin:${ROCM_PATH}/bin:${PATH} \
  -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
  -x NCCL_IB_HCA=<hca_list> \
  -x UCX_NET_DEVICES=<nic_list> \
  <rccl_tests_dir>/<collective>_perf -b <start_size> -e <end_size> -n <num_iter> -w <num_warmup>
```

---

**Parameter Quick Reference**

```
- Variables: `<server_nic>`, `<client_nic>`, `<roce_device>`, `<port>`, `<server_IP>`, `<gpu_id>`, `<num_gpus>`, `<mgmt_if>`, `<hca_list>`, `<nic_list>`, `<rccl_tests_dir>`, `<collective>`, `<start_size>`, `<end_size>`, `<num_iter>`, `<num_warmup>`
```

- Typical Collectives: `all_reduce`, `all_gather`, `reduce_scatter`, `broadcast`, `alltoall`, `alltoallv`
- Use ROCm path: `/opt/rocm` unless customized

---

### Troubleshooting

```bash

# Check to verify numa_balancing is disbled
cat /proc/sys/kernel/numa_balancing # expect 0

# Check to verify ACS has been disabled
sudo lspci -vvv | grep -i "acsctl" | grep + || echo 'DISABLED' # Expect DISABLED

# Verify correct version of host-software
sudo nicctl show version host-software

# Check to verify that the NIC is in a good state
ip link | grep -i "state" # Expect UP
rdma link show

# Check ECNs when active:
sudo nicctl show rdma queue-pair --state active | grep -i ECN
sudo nicctl show rdma queue-pair --raw | grep -i "cnp\|ecn" | grep -v "0x0"

# Check to see if there is no active running tasks
rdma res show qp
ps -as | grep perf # Kill active tasks and re-run shows improvement

# Clear counters and internal states
sudo nicctl clear port statistics
sudo nicctl clear pipeline internal state

# Check internal counters
sudo nicctl show port statistics | grep PAUSE | grep -v " 0"

# Check Default OpenMPI functionality
mpirun --host 10.24.16.109,10.24.16.110 -np 2 hostname
mpirun --host 10.24.16.109,10.24.16.110,10.24.16.111,10.24.16.112,10.24.16.113,10.24.16.114,10.24.16.115,10.24.16.116 -np 8 hostname

# Check Compiled OpenMPI functionality (compiled location exists on all remote servers)
OMPI_INSTALL_DIR=/opt/ompi-4.1.6/install/bin
$OMPI_INSTALL_DIR/mpirun --host 10.24.16.109,10.24.16.110 -np 2 hostname
$OMPI_INSTALL_DIR/mpirun --host 10.24.16.109,10.24.16.110,10.24.16.111,10.24.16.112,10.24.16.113,10.24.16.114,10.24.16.115,10.24.16.116 -np 8 hostname

# Error -> bash: line 1: /opt/ompi/bin/orted: No such file or directory
# Remove the compiled version and run mpirun from default location /usr/bin/mpirun

# Check with libraries are included for rccl
sudo ldconfig
ldconfig -p | grep librccl

# Error -> ionic_poll_recv:956: rq is empty 5
LD_LIBRARY_PATH=/opt/rccl/build/release
# or
source setup_env.sh

# Hangs before execution. Last line Librccl path : /opt/rccl/build/release/librccl.so.1.0
LD_LIBRARY_PATH=/opt/rccl/build/release

# Error -> rc_iface.c:513  UCX  ERROR ibv_create_srq() failed: Operation not supported
# Remove local compiled mpirun from path ie. PATH=/home/amd/ainic_sw/ompi-4.1.6/install/bin:... to PATH=/usr/bin:...
# Rebuild ompi-4.1.6

# RDMA for single card single host
PERFTEST_INSTALL_DIR=/opt/perftest/install/bin
$PERFTEST_INSTALL_DIR/ib_write_bw -d rdma0 -F & SERVER_PID=$!; sleep 1; timeout 60 $PERFTEST_INSTALL_DIR/ib_write_bw -d rdma0 --out_json -F 127.0.0.1; kill $SERVER_PID

# Check performance on all_reduce_perf on single node with 8 GPUs (max 394 GB/s)
all_reduce_perf -b 1M -e 8G -f 2 -g 8 -n 50

# Check the mpirun library dependencies
which mpirun
ldd $(which mpirun)

# Error 8 copies and 0 GB/s -> rebuild rccl-tests to properly use MPI
mpirun -np 8 --bind-to numa all_reduce_perf -b 1M -e 8G -f 2 -g 1 -n 50
/usr/bin/mpirun -np 8 --bind-to numa /opt/rccl-tests/build/all_reduce_perf -b 1M -e 8G -f 2 -g 1
/opt/ompi-4.1.6/install/bin/mpirun -np 8 --bind-to numa /opt/rccl-tests/build/all_reduce_perf -b 1M -e 8G -f 2 -g 1
/home/amd/ompi-4.1.6/install/bin/mpirun -np 8 --bind-to numa /opt/rccl-tests/build/all_reduce_perf -b 1M -e 8G -f 2 -g 1
/tensorwave/ompi-4.1.6/install/bin/mpirun -np 8 --bind-to numa /tensorwave/rccl-tests/build/all_reduce_perf/numa /all_reduce_perf -b 1M -e 8G -f 2 -g 1

# Error: There are not enough slots available in the system to satisfy the...
# Use --hostfile when you want precise, explicit control of hosts and slots. It is robust and recommended in unmanaged or multi-node clusters.
mpirun --host $HOST_LIST -np 64 hostname
mpirun --hostfile myhost.txt -np 64 hostname

#/opt/ompi-4.1.6/install/bin:
#/opt/ompi-4.1.6/install/lib:
export PATH=/opt/ompi-5.0.8/install/bin:/opt/rocm/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin
export LD_LIBRARY_PATH=/opt/ompi-5.0.8/install/lib:/opt/rccl/build/release:/opt/amd-anp/build
export LD_PRELOAD=/opt/amd-anp/build/librccl-net.so:/opt/rccl/build/release/librccl.so.1.0

export PATH=/home/amd/ompi-4.1.6/install/bin:/opt/rocm/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin
export LD_LIBRARY_PATH=/home/amd/amd-anp/build:/home/amd/rccl/build/release:/home/amd/ompi-4.1.6/install/lib
export LD_PRELOAD=/home/amd/amd-anp/build/librccl-net.so:/home/amd/rccl/build/release/librccl.so.1.0

export PATH=/home/amd/ompi-5.0.8/install/bin:/opt/rocm/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin
export LD_LIBRARY_PATH=/home/amd/amd-anp/build:/home/amd/rccl/build/release:/home/amd/ompi-5.0.8/install/lib
export LD_PRELOAD=/home/amd/amd-anp/build/librccl-net.so:/home/amd/rccl/build/release/librccl.so.1.0
mpirun --host 10.24.16.109,10.24.16.110 -np 2 hostname
mpirun --host 10.24.16.109,10.24.16.110,10.24.16.111,10.24.16.112,10.24.16.113,10.24.16.114,10.24.16.115,10.24.16.116 -np 8 hostname
/home/amd/ompi-4.1.6/install/bin/mpirun -np 8 --bind-to numa /opt/rccl-tests/build/all_reduce_perf -b 1M -e 8G -f 2 -g 1

#HOST_LIST="10.24.16.109:8,10.24.16.110:8,10.24.16.111:8,10.24.16.112:8,10.24.16.113:8,10.24.16.114:8,10.24.16.115:8,10.24.16.116:8"
#mpirun -np 64 --allow-run-as-root \
#HOST_LIST="10.24.16.109:8,10.24.16.110:8,10.24.16.111:8,10.24.16.112:8"
#mpirun -np 32 --allow-run-as-root \
#HOST_LIST="10.24.16.109:8,10.24.16.110:8"
#mpirun -np 16 --allow-run-as-root \
HOST_LIST="10.24.16.109:8,10.24.16.110:8,10.24.16.111:8,10.24.16.112:8,10.24.16.113:8,10.24.16.114:8"
mpirun -np 48 --allow-run-as-root \
-H ${HOST_LIST}  \
--bind-to numa \
-x NCCL_IB_GID_INDEX=1 \
-x NCCL_GDR_FLUSH_DISABLE=1 \
-x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 \
-x NCCL_GDRCOPY_ENABLE=0 \
-x PATH=${PATH} \
-x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} \
-x NCCL_IB_HCA=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1 \
--mca btl ^vader,openib \
--mca btl_tcp_if_include eno0 \
-x NCCL_IB_QPS_PER_CONNECTION=1 \
-x NCCL_TOPO_DUMP_FILE=/tmp/system_run2.txt \
-x HSA_NO_SCRATCH_RECLAIM=1 \
-x NCCL_IB_TC=104 \
-x NCCL_IB_FIFO_TC=192 \
-x NCCL_IGNORE_CPU_AFFINITY=1 \
-x NCCL_DEBUG=VERSION \
-x NET_OPTIONAL_RECV_COMPLETION=1 \
-x NCCL_IB_USE_INLINE=1 \
-x NCCL_SOCKET_IFNAME=eno0 \
-x IONIC_LOCKFREE=all \
-x NCCL_PXN_DISABLE=0 \
-x RCCL_LL128_FORCE_ENABLE=1 \
${PER_NET_PEER_ARG_OPT_STR} \
${EXT_STR} \
-x LD_PRELOAD="${LD_PRELOAD}" \
  /home/amd/rccl-tests/build/all_reduce_perf -b 1K -e 8G -f 2 -g 1 -n 50
```
