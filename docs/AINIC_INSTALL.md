# Pollara AI-NIC Software and Firmware Installation

This quick start guide describes how to set up a GPU system with AMD MI GPUs and AI-NICs to run **IB** and **RCCL** benchmark tests.
It focuses only on test enablement. For in-depth configuration and performance tuning, refer to the _AMD Pensando POLLARA Series User Guide (UG1717)_.

### Installation Steps Overview

1. [Setup Environment](#1-setup-environment)
2. [AI-NIC Setup (Software & Firmware)](#2-ai-nic-setup-software--firmware)
3. [Install ROCm](#3-install-rocm)
4. [Install UCX](#4-install-ucx)
5. [Install MPI](#5-install-mpi)
6. [Install RCCL](#6-install-rccl)
7. [Install RCCL-Tests](#7-install-rccl-tests)
8. [Install ANP Plugin](#8-install-anp-plugin)
9. [Configuration](#configuration)

**Prerequisites**:

- Root or sudo access to the target machine.
- Internet access for downloading packages (or a local mirror).
- Supported OS (e.g., Ubuntu 22.04).
- **Note:** BKC (Base Kernel Configuration) is vendor dependent. Verify that your platform firmware matches your system’s supported BKC version.

---

## Install Software

---

### 1. Setup Environment

Recommendation for source and build directories to be installed at `/opt` but can be installed at different common locations such as in user directory.

```bash
export ROCM_PATH=/opt/rocm
export WORKDIR=/opt
```

### 2. AI-NIC Setup (Software & Firmware)

The **AI-NIC software package** contains:

1. Pollara software package (`ainic_fw_salina.tar`)
2. Ethernet + RDMA drivers (`ionic` and `ionic_rdma`)
3. Host tools

Repositories are available at: https://repo.radeon.com/amdainic/pensando/

#### 2.1 Install Software and Drivers

Download and unpack the bundle (contains `firmware/` and `host_sw_pkg.tar.gz`):

```bash
export AINIC_FW_PACKAGE="ainic_fw_salina.tar"
export HOST_SW_PACKAGE="host_sw_pkg.tar.gz"

tar -xvf $AINIC_FW_PACKAGE
tar -xzf $HOST_SW_PACKAGE
cd host_sw_pkg
./install.sh
```

**Verify Installation:**

```bash
nicctl show version host-software
```

Expected output should show versions for nicctl, IPC driver, ionic driver, and host tools. Such as the following:

```bash
nicctl : 1.117.1-a-3
IPC driver : 1.117.1.a.3
ionic driver : 25.06.4.001
host tools : 1.110.0-a-104
```

#### 2.2 Upgrade Firmware

Ensure compatible versions of `nicctl` and IPC driver before upgrading firmware.

```bash
# Check current versions
nicctl show version host-software
nicctl show version firmware | grep -i firmware

# Upgrade firmware (replace <card_uuid> or use -all)
# Ensure AINIC_FW_PACKAGE is set
export AINIC_FW_PACKAGE="ainic_fw_salina.tar"
nicctl update firmware -i $AINIC_FW_PACKAGE
```

**Reset Cards to Apply Firmware:**

```bash
nicctl reset card -all

# Wait for cards to re-initialize
```

---

### 3. Install ROCm

Follow the official ROCm installation procedure at https://rocm.docs.amd.com/projects/install-on-linux/en/latest/install/quick-start.html.

After installation, reboot and verify:

```bash
sudo reboot

# After reboot:
amd-smi version
rocminfo | head
```

---

### 4. Install UCX

Ensure that UCX version aligns to your ROCM installation at https://rocm.docs.amd.com/en/develop/compatibility/compatibility-matrix.html

```bash
cd $WORKDIR
export UCX_VERSION="1.19.0"
rm -rf ucx-${UCX_VERSION}
mkdir -p ucx-${UCX_VERSION}
wget -nc https://github.com/openucx/ucx/releases/download/v${UCX_VERSION}/ucx-${UCX_VERSION}.tar.gz
tar -zxf ucx-$UCX_VERSION.tar.gz -C ucx-${UCX_VERSION} --strip-components=1
cd ucx-${UCX_VERSION}
mkdir build
cd build
../configure --prefix=${WORKDIR}/ucx-${UCX_VERSION}/install --with-rocm=${ROCM_PATH}
make -j $(nproc)
make install
export UCX_INSTALL_DIR=${WORKDIR}/ucx-${UCX_VERSION}/install
[ -d "$UCX_INSTALL_DIR" ] || echo "Directory $UCX_INSTALL_DIR not found!"
```

**Verify UCX:**

```bash
${UCX_INSTALL_DIR}/bin/ucx_info -v
```

### 5. Install MPI

If UCX version changes, rebuild MPI.

```bash
cd $WORKDIR

# Choose version
# export OMPI_VERSION="4.1.6"
export OMPI_VERSION="5.0.8"

rm -rf ompi-${OMPI_VERSION}
mkdir -p ompi-${OMPI_VERSION}
wget -nc https://download.open-mpi.org/release/open-mpi/v${OMPI_VERSION%.*}/openmpi-${OMPI_VERSION}.tar.gz
tar -zxf openmpi-${OMPI_VERSION}.tar.gz -C ompi-${OMPI_VERSION} --strip-components=1
cd ompi-${OMPI_VERSION}
mkdir build
cd build
../configure --prefix=${WORKDIR}/ompi-${OMPI_VERSION}/install --with-ucx=${UCX_INSTALL_DIR} --disable-oshmem --disable-mpi-fortran
make -j $(nproc)
make install
export OMPI_INSTALL_DIR=${WORKDIR}/ompi-${OMPI_VERSION}/install
[ -d "$OMPI_INSTALL_DIR" ] || echo "Directory $OMPI_INSTALL_DIR not found!"
```

**Verify MPI:**

```bash
${OMPI_INSTALL_DIR}/bin/mpirun --version
```

---

### 6. Install RCCL

Choose RCCL branch according to ROCm version:

- ROCm 7.0.x → `drop/2025-08`
- ROCm 6.3.x / 6.4.x → `drop/2025-06-J13A-1`

```bash
cd $WORKDIR

# Choose RCCL branch according to ROCm version (e.g., drop/2025-08 for ROCm 7.0.x)
export RCCL_BRANCH="drop/2025-08"

git clone https://github.com/ROCm/rccl.git
cd rccl
git checkout $RCCL_BRANCH
./install.sh -l --prefix build/ --disable-mscclpp --disable-msccl-kernel
export RCCL_INSTALL_DIR=$(pwd)/build
```

**Verify RCCL:**:

- Check for `librccl.so.*` in `build/`
- Check for `hipify/` and `include/` directories

---

### 7. Install RCCL-Tests

Rebuild when OMPI or RCCL versions change.

```bash
cd $WORKDIR
git clone https://github.com/ROCm/rccl-tests
cd rccl-tests
rm -rf build
make MPI=1 MPI_HOME=${OMPI_INSTALL_DIR} NCCL_HOME=${RCCL_INSTALL_DIR} -j $(nproc)
```

**Verify Build:**:

- Check for `all_reduce_perf` and other binaries in `build/`

---

### 8. Install ANP Plugin

Rebuild when OMPI or RCCL versions change.

- ROCm 7.0.x → `tags/v1.1.0-5`
- ROCm 6.3.x/6.4.x → `tags/v1.1.0-4D`

```bash
cd $WORKDIR
export RCCL_HOME=${RCCL_INSTALL_DIR}
export MPI_LIB_PATH=${OMPI_INSTALL_DIR}/lib
export MPI_INCLUDE=${OMPI_INSTALL_DIR}/include

# Choose ANP tag (e.g., tags/v1.1.0-5 for ROCm 7.0.x)
export ANP_TAG="tags/v1.1.0-5"

git clone https://github.com/rocm/amd-anp.git
cd amd-anp
git checkout $ANP_TAG
make RCCL_HOME=$RCCL_HOME MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH

make RCCL_HOME=$RCCL_HOME ROCM_PATH=${ROCM_PATH} install
```

**Verify Build:**:

- Check for `librccl-net.so` in `build/`

---

## Configuration

### 1. Disable NUMA Balancing

NUMA balancing automatically moves memory pages to the node where the CPU thread is running. For RDMA and GPU workloads, this can inadvertently move pinned memory or cause page faults during critical data transfers, leading to unpredictable latency and reduced throughput.

```bash
sysctl kernel.numa_balancing=0
cat /proc/sys/kernel/numa_balancing
```

### 2. Disable ACS (Bare Metal)

Access Control Services (ACS) isolates PCIe devices, forcing peer-to-peer (P2P) traffic between GPUs and NICs to route through the CPU Root Complex. Disabling ACS allows direct P2P communication over the PCIe switch, significantly lowering latency and increasing bandwidth for GPU-Direct RDMA.

```bash
lspci -vvv | grep -i acsctl | grep +
for BDF in `lspci -d "*:*:*" | awk '{print $1}'`; do
  setpci -v -s ${BDF} ECAP_ACS+0x6.w=0000
done
```

Refer to: https://rocm.docs.amd.com/en/docs-6.1.5/how-to/tuning-guides/mi300x/workload.html#disable-acs-for-multi-node-rccl

---

### 3. Ensure CPU Governor is set to performance

Power-saving governors (like `ondemand` or `powersave`) dynamically scale CPU frequency. This frequency switching introduces jitter and latency, which can severely degrade the performance of latency-sensitive RDMA operations and high-speed network interrupts.

```bash
sudo cpufreq-set -g performance
```

### 4. Assign Persistent Network Interface Names

Default interface naming (e.g., `ens1f0`) can change if hardware is added or removed. Assigning persistent names (e.g., `ai0`, `ai1`) ensures that MPI hostfiles, scripts, and configuration files remain valid and consistent across the cluster.

```bash
lshw -c network -businfo
```

Create `/etc/udev/rules.d/61-persistent-net.rules`:

```bash
ACTION=="add", SUBSYSTEM=="net", KERNELS=="0000:06:00.0", NAME="ai0"
ACTION=="add", SUBSYSTEM=="net", KERNELS=="0000:25:00.3", NAME="ai1"
ACTION=="add", SUBSYSTEM=="net", KERNELS=="0000:45:00.3", NAME="ai2"
...
```

Reload udev rules for effect.

---

### 5. Configure IP Connectivity

While RDMA transfers data directly, the RDMA Connection Manager (CM) uses standard TCP/IP for the initial handshake and connection setup. Configuring IPs and ensuring Jumbo Frames (MTU 9000) is essential for establishing connections and maximizing packet efficiency.

Example for **2 nodes**, 8 AI-NIC ports each, Host-A (ai0–ai7 to Host-B)

#### Host-A

```bash
sysctl net.ipv4.conf.all.rp_filter=2
for i in {0..7}; do
  ip link set ai$i mtu 9000
done
ip route add 20.0.4.0/24 via 20.0.3.1
```

#### Host-B

```bash
sysctl net.ipv4.conf.all.rp_filter=2
ip addr add 20.0.4.0/31 dev ai0
for i in {0..7}; do
  ip link set ai$i mtu 9000
done
ip route add 20.0.3.0/24 via 20.0.4.1
```

---

### 5. Congestion Management

RoCEv2 relies on a lossless network fabric. Priority Flow Control (PFC) prevents packet loss by pausing traffic when buffers fill, while Quality of Service (QoS) ensures that RDMA traffic (data and control packets) is prioritized over standard Ethernet traffic.

For **Pollara NICs** using **RoCEv2**, AMD recommends **PFC + DCQCN**.

#### Enable PFC

```bash
for i in $(sudo nicctl show port | grep Port | awk '{print $3}'); do
  sudo nicctl update port -p $i --pause-type pfc --rx-pause enable --tx-pause enable
done
```

#### Enable Auto-Neg

```bash
for i in $(sudo nicctl show port | grep Port | awk '{print $3}'); do
  sudo nicctl update port --port $i --auto-neg enable
done
```

#### Configure QoS

```bash
cts_dscp=48
cts_prio=6
data_dscp=26
data_prio=3
default_prio=0
cnp_dscp=48
cnp_prio=6
sudo nicctl update qos pfc --priority 0 --no-drop disable
sudo nicctl update qos dscp-to-purpose --dscp $cts_dscp --purpose xccl-cts
sudo nicctl update qos dscp-to-purpose $data_dscp --purpose data
sudo nicctl update qos --classification-type pcp
sudo nicctl update qos --classification-type dscp
sudo nicctl update qos dscp-to-priority --dscp 0-63 --priority 0
sudo nicctl update qos dscp-to-priority --dscp 0-23,25-45,47-63 --priority $default_prio
sudo nicctl update qos dscp-to-priority --dscp $cts_dscp --priority $cts_prio
sudo nicctl update qos dscp-to-priority --dscp $data_dscp --priority $data_prio
sudo nicctl update qos dscp-to-priority --dscp $cnp_dscp --priority $cnp_prio
sudo nicctl update qos pfc --priority $data_prio --no-drop enable
sudo nicctl update qos scheduling --priority $data_prio,$default_prio,$cts_prio --dwrr 99,1,0 --rate-limit 0,0,10
```

#### Verify QoS and PFC

```bash
nicctl show port --brief
nicctl show qos
```

---

### 6. Configure DCQCN

Data Center Quantized Congestion Notification (DCQCN) provides end-to-end congestion control for RoCE. It allows the NIC to throttle transmission rates in response to network congestion (ECN marks), preventing buffer overflows and ensuring fair bandwidth allocation across flows.

```bash
TOKEN_BUCKET_SIZE=800000
AI_RATE=160
ALPHA_UPDATE_INTERVAL=1
ALPHA_UPDATE_G=512
INITIAL_ALPHA_VALUE=64
RATE_INCREASE_BYTE_COUNT=431068
HAI_RATE=300
RATE_REDUCE_MONITOR_PERIOD=1
RATE_INCREASE_THRESHOLD=1
RATE_INCREASE_INTERVAL=1
CNP_DSCP=46

ROCE_DEVICES=$(ibv_devices | grep rdma | awk '{print $1}' | paste -sd " ")
for roce_dev in $ROCE_DEVICES; do
  sudo nicctl update dcqcn -r $roce_dev -i 1 \
    --token-bucket-size $TOKEN_BUCKET_SIZE \
    --ai-rate $AI_RATE \
    --alpha-update-interval $ALPHA_UPDATE_INTERVAL \
    --alpha-update-g $ALPHA_UPDATE_G \
    --initial-alpha-value $INITIAL_ALPHA_VALUE \
    --rate-increase-byte-count $RATE_INCREASE_BYTE_COUNT \
    --hai-rate $HAI_RATE \
    --rate-reduce-monitor-period $RATE_REDUCE_MONITOR_PERIOD \
    --rate-increase-threshold $RATE_INCREASE_THRESHOLD \
    --rate-increase-interval $RATE_INCREASE_INTERVAL \
    --cnp-dscp $CNP_DSCP
done
```

#### Verify DCQCN

```bash
sudo nicctl show dcqcn -r rdma0 -i 1
```
