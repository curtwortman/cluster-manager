#!/bin/bash
set -xe

WORKDIR=/opt
ROCM_PATH=/opt/rocm
AINIC_BUNDLE="ainic_bundle_1.117.5-a-22"
AINIC_ZIP="${AINIC_BUNDLE}.tar.zip"
AINIC_TAR="${AINIC_BUNDLE}.tar.gz"

# Software Versions
UCX_VERSION="1.15.0"
OMPI_VERSION="4.1.6"
OMPI_MAJOR_VERSION="v4.1"

#ROCM_VERSION="7.1.1"; RCCL_TAG="rocm-7.1.1"; ANP_TAG="v1.3.0"
#ROCM_VERSION="7.0.2"; RCCL_TAG="rocm-7.0.2"; ANP_TAG="v1.2.0"
ROCM_VERSION="7.0.1"; RCCL_TAG="drop/2025-08"; ANP_TAG="v1.1.0-5"

install_deps() {
    echo "--- Install Dependencies"
    sudo apt-get update
    sudo apt-get install -y build-essential autoconf automake libtool pkg-config wget git cmake jq dpkg-dev unzip
}

install_ainic_bundle() {
    echo "--- Install AI-NIC Driver & Tools"
    cd $WORKDIR
    if [ -f "${AINIC_ZIP}" ]; then
        unzip -o "${AINIC_ZIP}"
    fi
    if [ -f "${AINIC_TAR}" ]; then
        tar -xvf "${AINIC_TAR}"
    fi
    cd "${AINIC_BUNDLE}"
    tar -xvf host_sw_pkg.tar.gz
    cd host_sw_pkg
    ./install.sh -y
    cd "${WORKDIR}/${AINIC_BUNDLE}/firmware"
    if [ -n "${NIC_ID:-}" ]; then
        nicctl update firmware -i ainic_fw_salina.tar -c "${NIC_ID}"
    else
        nicctl update firmware -i ainic_fw_salina.tar
    fi
    nicctl update card profile -i ainic_fw_salina.tar -p pf1_puec
    nicctl reset card -all
    cd $WORKDIR
}

install_ucx() {
    echo "--- Build UCX"
    cd $WORKDIR
    rm -rf ucx-${UCX_VERSION}
    mkdir -p ucx-${UCX_VERSION}
    wget -nc https://github.com/openucx/ucx/releases/download/v${UCX_VERSION}/ucx-${UCX_VERSION}.tar.gz
    tar -zxf ucx-${UCX_VERSION}.tar.gz -C ucx-${UCX_VERSION} --strip-components=1
    cd ucx-${UCX_VERSION}
    mkdir build
    cd build
    ../configure --prefix=${WORKDIR}/ucx-${UCX_VERSION}/install --with-rocm=${ROCM_PATH}
    make -j 16
    make install
    UCX_INSTALL_DIR=${WORKDIR}/ucx-${UCX_VERSION}/install
    [ -d "$UCX_INSTALL_DIR" ] || { echo "Directory $UCX_INSTALL_DIR not found!"; exit 1; }
    cd $WORKDIR
}

install_ompi() {
    echo "--- Build OMPI"
    cd $WORKDIR
    rm -rf ompi-${OMPI_VERSION}
    mkdir -p ompi-${OMPI_VERSION}
    wget -nc https://download.open-mpi.org/release/open-mpi/${OMPI_MAJOR_VERSION}/openmpi-${OMPI_VERSION}.tar.gz
    tar -zxf openmpi-${OMPI_VERSION}.tar.gz -C ompi-${OMPI_VERSION} --strip-components=1
    cd ompi-${OMPI_VERSION}
    mkdir build
    cd build
    ../configure --prefix=${WORKDIR}/ompi-${OMPI_VERSION}/install --with-ucx=${UCX_INSTALL_DIR} --disable-oshmem --disable-mpi-fortran
    make -j 16
    make install
    OMPI_INSTALL_DIR=${WORKDIR}/ompi-${OMPI_VERSION}/install
    [ -d "$OMPI_INSTALL_DIR" ] || { echo "Directory $OMPI_INSTALL_DIR not found!"; exit 1; }
    cd $WORKDIR
}

install_rccl() {
    echo "--- Build RCCL"
    cd $WORKDIR
    rm -rf rccl-${ROCM_VERSION}
    git clone https://github.com/ROCm/rccl.git rccl-${ROCM_VERSION}
    cd rccl-${ROCM_VERSION}
    git checkout ${RCCL_TAG}
    if [ "$RCCL_TAG" = "rocm-7.1.1" ] ; then
      ./install.sh -l --prefix build/ --disable-msccl-kernel
    else
      ./install.sh -l --prefix build/ --disable-mscclpp --disable-msccl-kernel
    fi
    RCCL_INSTALL_DIR=${WORKDIR}/rccl-${ROCM_VERSION}/build/release
    [ -d "$RCCL_INSTALL_DIR" ] || { echo "Directory $RCCL_INSTALL_DIR not found!"; exit 1; }
    cd $WORKDIR
}

install_rccl_tests() {
    echo "--- Build RCCL-Tests"
    cd $WORKDIR
    rm -rf rccl-tests
    git clone https://github.com/ROCm/rccl-tests
    cd rccl-tests
    rm -rf build
    sudo apt install libboost-all-dev
    [ -d "$OMPI_INSTALL_DIR" ] || { echo "Directory $OMPI_INSTALL_DIR not found!"; exit 1; }
    [ -d "$RCCL_INSTALL_DIR" ] || { echo "Directory $RCCL_INSTALL_DIR not found!"; exit 1; }
    make MPI=1 MPI_HOME=${OMPI_INSTALL_DIR} NCCL_HOME=${RCCL_INSTALL_DIR} -j
    cd $WORKDIR
}

install_anp() {
    echo "--- Build ANP"
    RCCL_HOME=${WORKDIR}/rccl-${ROCM_VERSION}
    ROCM_PATH=${ROCM_PATH}
    MPI_LIB_PATH=${WORKDIR}/ompi-${OMPI_VERSION}/install/lib/
    MPI_INCLUDE=${WORKDIR}/ompi-${OMPI_VERSION}/install/include/
    cd $WORKDIR
    rm -rf amd-anp-${ANP_TAG}
    git clone https://github.com/rocm/amd-anp.git amd-anp-${ANP_TAG}
    cd amd-anp-${ANP_TAG}
    git checkout tags/${ANP_TAG}
    [[ $ANP_TAG == "v1.1.0-5" ]] && sed -i '70,71d' Makefile
    [ -d "$RCCL_HOME" ] || { echo "Directory $RCCL_HOME not found!"; exit 1; }
    [ -d "$ROCM_PATH" ] || { echo "Directory $ROCM_PATH not found!"; exit 1; }
    [ -d "$MPI_LIB_PATH" ] || { echo "Directory $MPI_LIB_PATH not found!"; exit 1; }
    [ -d "$MPI_INCLUDE" ] || { echo "Directory $MPI_INCLUDE not found!"; exit 1; }
    make RCCL_HOME=$RCCL_HOME ROCM_PATH=$ROCM_PATH MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH
    sudo make RCCL_HOME=$RCCL_HOME ROCM_PATH=$ROCM_PATH install
    cd $WORKDIR
}

# Main execution
install_deps
# TODO: Uncomment this when the AINIC bundle is updated
# install_ainic_bundle
install_ucx
install_ompi
install_rccl
install_rccl_tests
install_anp

#export PATH=/home/amd/ompi-${OMPI_VERSION}/install/bin:/opt/rocm/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin
#export LD_LIBRARY_PATH=/home/amd/rccl/build/release:/home/amd-anp/build:/home/amd/ompi-${OMPI_VERSION}/install/lib
#export LD_PRELOAD=/home/amd/amd-anp/build/librccl-net.so:/home/amd/rccl/build/release/librccl.so.1.0

#/home/amd/ompi-${OMPI_VERSION}/install/bin/mpirun -np 16 --allow-run-as-root -H mia1-p01-g01:8,mia1-p01-g02:8 --bind-to numa -x NCCL_IB_GID_INDEX=1 -x NCCL_GDR_FLUSH_DISABLE=1 -x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 -x NCCL_GDRCOPY_ENABLE=0 -x PATH=${PATH} -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} -x NCCL_IB_HCA=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1 --mca btl ^vader,openib --mca btl_tcp_if_include eno0 -x NCCL_TOPO_DUMP_FILE=/tmp/system_run2.txt -x HSA_NO_SCRATCH_RECLAIM=1 -x NCCL_IB_TC=104 -x NCCL_IB_FIFO_TC=192 -x NCCL_IGNORE_CPU_AFFINITY=1 -x NCCL_DEBUG=VERSION -x NET_OPTIONAL_RECV_COMPLETION=1 -x NCCL_IB_USE_INLINE=1 -x NCCL_SOCKET_IFNAME=eno0 -x IONIC_LOCKFREE=all -x NCCL_PXN_DISABLE=0 ${PER_NET_PEER_ARG_OPT_STR} ${EXT_STR} -x LD_PRELOAD="/home/amd/rccl/build/release/librccl.so.1.0 /home/amd/amd-anp/build/librccl-net.so"   /home/amd/rccl-tests/build/all_reduce_perf -b 1K -e 8G -f 2 -g 1 -n 50
