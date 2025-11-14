# Pollara AI-NIC Software and Firmware Installation

This quick start guide describes how to set up a GPU system with AMD MI GPUs and AI-NICs to run **IB** and **RCCL** benchmark tests.
It focuses only on test enablement. For in-depth configuration and performance tuning, refer to the _AMD Pensando POLLARA Series User Guide (UG1717)_.

**_Installation Steps Overview_**

- Setup Environment
- Install AMD GPU Driver (ROCm)
- Install AI-NIC Software and Host Package
- Install MPI and UCX
- Install RCCL and RCCL-Tools
- Install AMD ANP
- Configuration of the AI-NICs

**Note:**
BKC (Base Kernel Configuration) is vendor dependent. Verify that your platform firmware matches your system’s supported BKC version.

---

## Install Software

---

### 1. Setup Environment

Recommendation for source and build directories to be installed at `/opt` but can be installed at different common locations such as in user directory.

```bash
export ROCM_PATH=/opt/rocm
export WORKDIR=/opt
```

### 2. Install AI-NIC Software and Driver

The **AI-NIC software package** contains:

1. Pollara software package (`ainic_fw_salina.tar`)
2. Ethernet + RDMA drivers (`ionic` and `ionic_rdma`)
3. Host tools
Repositories are available at: https://repo.radeon.com/amdainic/pensando/

### Download and Unpack Bundle

- `firmware/` – software image for AI-NIC cards
- `host_sw_pkg.tar.gz` – host tools and drivers

```bash
tar -xvf ainic_fw_salina.tar
tar -xzf host_sw_pkg.tar.gz
cd host_sw_pkg
./install.sh
```

This installs the IONIC driver and associated tools (like `nicctl`).

---

### 3. Install or Upgrade AI-NIC Firmware

Before upgrading Pollara software, ensure compatible versions of **nicctl** and **IPC driver** with the firmware on the cards.

```bash
nicctl show version host-software

nicctl : 1.117.1-a-3
IPC driver : 1.117.1.a.3
ionic driver : 25.06.4.001
host tools : 1.110.0-a-104

nicctl show version firmware | grep -i firmware
```

Then upgrade firmware to a newer version:

```bash
nicctl update firmware -i ainic_fw_salina.tar -c <card_uuid>
# or upgrade all cards
nicctl update firmware -i ainic_fw_salina.tar
```

After upgrade:

```bash
nicctl reset card -c <card_uuid>
# or reset all
nicctl reset card -all
```

---

### 4. Install ROCm

Follow the official ROCm installation procedure at https://rocm.docs.amd.com/projects/install-on-linux/en/latest/install/quick-start.html. After completing ROCm software installation, perform a reboot and then verify the ROCm installation:

```bash
reboot
amd-smi version
```

---

### 5. Install UCX

Ensure that UCX version aligns to your ROCM installation at https://rocm.docs.amd.com/en/develop/compatibility/compatibility-matrix.html

```bash
cd $WORKDIR
UCX_VERSION="1.19.0"
rm -rf ucx-${UCX_VERSION}
mkdir -p ucx-${UCX_VERSION}
wget -nc https://github.com/openucx/ucx/releases/download/v${UCX_VERSION}/ucx-${UCX_VERSION}.tar.gz
tar -zxf ucx-$UCX_VERSION.tar.gz -C ucx-${UCX_VERSION} --strip-components=1
cd ucx-${UCX_VERSION}
mkdir build
cd build
../configure --prefix=${WORKDIR}/ucx-${UCX_VERSION}/install --with-rocm=${ROCM_PATH}
make -j 16
make install
export UCX_INSTALL_DIR=${WORKDIR}/ucx-${UCX_VERSION}/install
[ -d "$UCX_INSTALL_DIR" ] || echo "Directory $UCX_INSTALL_DIR not found!"
cd

```

### 6. Install MPI

If UCX version changes, rebuild MPI. Refer to appendix scripts in your package for installation steps:

```bash
cd $WORKDIR
#OMPI_VERSION="4.1.6"
OMPI_VERSION="5.0.8"
rm -rf ompi-${OMPI_VERSION}
mkdir -p ompi-${OMPI_VERSION}
wget -nc https://download.open-mpi.org/release/open-mpi/v${OMPI_VERSION%.*}/openmpi-${OMPI_VERSION}.tar.gz
tar -zxf openmpi-${OMPI_VERSION}.tar.gz -C ompi-${OMPI_VERSION} --strip-components=1
cd ompi-${OMPI_VERSION}
mkdir build
cd build
../configure --prefix=${WORKDIR}/ompi-${OMPI_VERSION}/install --with-ucx=${UCX_INSTALL_DIR} --disable-oshmem --disable-mpi-fortran
make -j 16
make install
export OMPI_INSTALL_DIR=${WORKDIR}/ompi-${OMPI_VERSION}/install
[ -d "$OMPI_INSTALL_DIR" ] || echo "Directory $OMPI_INSTALL_DIR not found!"

```

---

### 6. Install RCCL

Choose RCCL branch according to ROCm version:

- ROCm 7.0.x → `drop/2025-08`
- ROCm 6.3.x / 6.4.x → `drop/2025-06-J13A-1`

```bash
git clone https://github.com/ROCm/rccl.git
cd rccl
git checkout drop/2025-08
./install.sh -l --prefix build/ --disable-mscclpp --disable-msccl-kernel
```

After build, verify:

- `librccl.so.*` in `build/`
- `hipify/` and `include/` directories

---

### 7. Build RCCL-Tests

Rebuild when OMPI or RCCL versions change.

```bash
git clone https://github.com/ROCm/rccl-tests
cd rccl-tests
rm -rf build
make MPI=1 MPI_HOME=${OMPI_INSTALL_DIR} NCCL_HOME=${RCCL_INSTALL_DIR} -j
```

After build, verify:

- `librccl-net.so.*` in `build/`

---

### 8. Install ANP Plugin

Rebuild when OMPI or RCCL versions change.

- ROCm 7.0.x → `tags/v1.1.0-5`
- ROCm 6.3.x/6.4.x → `tags/v1.1.0-4D`

```bash
export RCCL_HOME=<path_to_rccl>
export MPI_LIB_PATH=<ompi_install_directory>/build/ompi/.libs/
export MPI_INCLUDE=<ompi_install_directory>/install/include

git clone https://github.com/rocm/amd-anp.git
cd amd-anp
git checkout tags/v1.1.0-5
make RCCL_HOME=$RCCL_HOME MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH

ls build/
# should show librccl-net.so

make RCCL_HOME=$RCCL_HOME ROCM_PATH=/path/to/rocm install
```

---

## Configuration

### 1. Disable NUMA Balancing

```bash
sysctl kernel.numa_balancing=0
cat /proc/sys/kernel/numa_balancing
```

### 2. Disable ACS (Bare Metal)

```bash
lspci -vvv | grep -i acsctl
setpci -v -s ${BDF} ECAP_ACS+0x6.w=0000
```

Refer to: https://rocm.docs.amd.com/en/docs-6.1.5/how-to/tuning-guides/mi300x/workload.html#disable-acs-for-multi-node-rccl

---

### 3. Assign Persistent Network Interface Names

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

### 4. Configure IP Connectivity

Example for **2 nodes**, 8 AI-NIC ports each.

**_Host-A_**

```bash
sysctl net.ipv4.conf.all.rp_filter=2
ip addr add 20.0.3.0/31 dev ai0
...
ip link set ai0 mtu 9000
...
ip route add 20.0.4.0/24 via 20.0.3.1
```

**_Host-B_**

```bash
sysctl net.ipv4.conf.all.rp_filter=2
ip addr add 20.0.4.0/31 dev ai0
...
ip link set ai0 mtu 9000
...
ip route add 20.0.3.0/24 via 20.0.4.1
```

---

### 5. Congestion Management

For **Pollara NICs** using **RoCEv2**, AMD recommends **PFC + DCQCN**.

#### Enable PFC

```bash
for i in $(sudo nicctl show port | grep Port | awk '{print $3}'); do
  sudo nicctl update port -p $i --pause-type pfc --rx-pause enable --tx-pause enable
done
```

#### Configure QoS

```bash
cts_dscp=46; cts_prio=6
data_dscp=24; data_prio=0
default_prio=3
cnp_dscp=46; cnp_prio=6

sudo nicctl update qos pfc --priority 0 --no-drop disable
sudo nicctl update qos dscp-to-purpose --dscp $cts_dscp --purpose xccl-cts
sudo nicctl update qos dscp-to-purpose --dscp $data_dscp --purpose data
sudo nicctl update qos --classification-type dscp
sudo nicctl update qos dscp-to-priority --dscp $data_dscp --priority $data_prio
sudo nicctl update qos pfc --priority $data_prio --no-drop enable
```

#### Verify PFC

```bash
nicctl show port -c <cardID> --brief
```

---

### 6. Configure DCQCN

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

---

## 🧭 Quick Start CLI Summary

### AI-NIC Installation and Firmware Update

```bash
# Unpack and install
tar -xzf host_sw_pkg.tar.gz
cd host_sw_pkg
./install.sh

# Update firmware (all cards)
nicctl update firmware -i ainic_fw_salina.tar

# Reset all cards
nicctl reset card -all
```

### ROCm and GPU Verification

```bash
# Follow official ROCm install procedure
reboot
rocm-smi
```

### Build RCCL and RCCL-Tests

```bash
# RCCL
git clone https://github.com/ROCm/rccl.git
cd rccl && git checkout drop/2025-08
./install.sh -l --prefix build/ --disable-mscclpp --disable-msccl-kernel

# RCCL-Tests
git clone https://github.com/ROCm/rccl-tests
cd rccl-tests && make MPI=1 MPI_HOME=$OMPI_INSTALL_DIR NCCL_HOME=$RCCL_INSTALL_DIR -j
```

### Build and Install ANP Plugin

```bash
export RCCL_HOME=<path_to_rccl>
export MPI_LIB_PATH=<ompi_install_dir>/build/ompi/.libs/
export MPI_INCLUDE=<ompi_install_dir>/install/include

git clone https://github.com/rocm/amd-anp.git
cd amd-anp && git checkout tags/v1.1.0-5
make RCCL_HOME=$RCCL_HOME MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH
make RCCL_HOME=$RCCL_HOME ROCM_PATH=/path/to/rocm install
```

### Host Configuration

```bash
# Disable NUMA balancing
sysctl kernel.numa_balancing=0

# Disable ACS
setpci -v -s ${BDF} ECAP_ACS+0x6.w=0000

# Create persistent udev net rules
cat /etc/udev/rules.d/61-persistent-net.rules
ACTION=="add", SUBSYSTEM=="net", KERNELS=="0000:06:00.0", NAME="ai0"
...
```

### Configure Network Connectivity

```bash
# Example Host-A (ai0–ai7 to Host-B)
sysctl net.ipv4.conf.all.rp_filter=2
for i in {0..7}; do ip link set ai$i mtu 9000; done
ip route add 20.0.4.0/24 via 20.0.3.1
```

### Configure PFC and QoS

```bash
for i in $(nicctl show port | grep Port | awk '{print $3}'); do
  nicctl update port -p $i --pause-type pfc --rx-pause enable --tx-pause enable
done
```

### Apply DCQCN Parameters

```bash
for r in $(ibv_devices | grep rdma | awk '{print $1}'); do
  nicctl update dcqcn -r $r -i 1 --token-bucket-size 800000 \
  --ai-rate 160 --alpha-update-interval 1 --alpha-update-g 512 \
  --initial-alpha-value 64 --rate-increase-byte-count 431068 \
  --hai-rate 300 --rate-reduce-monitor-period 1 --rate-increase-threshold 1 \
  --rate-increase-interval 1 --cnp-dscp 46
done
```

### Verify

```bash
rocm-smi
nicctl show port -c <cardID> --brief
nicctl show qos -c <cardID>
nicctl show dcqcn -r rdma0 -i 1
```
