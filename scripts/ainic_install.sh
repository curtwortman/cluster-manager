#!/bin/bash
set -xe

export ROCM_PATH=/opt/rocm
export WORKDIR=/home/amd

echo "--- Build UCX"
cd $WORKDIR
rm -rf ucx-1.15.0
mkdir -p ucx-1.15.0
wget -nc https://github.com/openucx/ucx/releases/download/v1.15.0/ucx-1.15.0.tar.gz
tar -zxf ucx-1.15.0.tar.gz -C ucx-1.15.0 --strip-components=1
cd ucx-1.15.0
mkdir build
cd build
../configure --prefix=${WORKDIR}/ucx-1.15.0/install --with-rocm=${ROCM_PATH}
make -j 16
make install
export UCX_INSTALL_DIR=${WORKDIR}/ucx-1.15.0/install
[ -d "$UCX_INSTALL_DIR" ] || echo "Directory $UCX_INSTALL_DIR not found!"
cd


echo "--- Build OMPI"
cd $WORKDIR
rm -rf ompi-4.1.6
mkdir -p ompi-4.1.6
wget -nc https://download.open-mpi.org/release/open-mpi/v4.1/openmpi-4.1.6.tar.gz
tar -zxf openmpi-4.1.6.tar.gz -C ompi-4.1.6 --strip-components=1
cd ompi-4.1.6
mkdir build
cd build
../configure --prefix=${WORKDIR}/ompi-4.1.6/install --with-ucx=${UCX_INSTALL_DIR} --disable-oshmem --disable-mpi-fortran
make -j 16
make install
export OMPI_INSTALL_DIR=${WORKDIR}/ompi-4.1.6/install
[ -d "$OMPI_INSTALL_DIR" ] || echo "Directory $OMPI_INSTALL_DIR not found!"
cd


echo "--- Build RCCL"
cd $WORKDIR
rm -rf rccl
git clone https://github.com/ROCm/rccl.git
cd rccl/
git checkout drop/2025-08
./install.sh -l --prefix build/ --disable-mscclpp --disable-msccl-kernel
export RCCL_INSTALL_DIR=${WORKDIR}/rccl/build/release
[ -d "$RCCL_INSTALL_DIR" ] || echo "Directory $RCCL_INSTALL_DIR not found!"
cd


echo "--- Build RCCL-Tests"
cd $WORKDIR
rm -rf rccl-tests
git clone https://github.com/ROCm/rccl-tests
cd rccl-tests
rm -rf build
sudo apt install libopenmpi-dev libboost-all-dev
sudo apt install libopenmpi-dev
sudo apt install libboost-all-dev
[ -d "$OMPI_INSTALL_DIR" ] || echo "Directory $OMPI_INSTALL_DIR not found!"
[ -d "$RCCL_INSTALL_DIR" ] || echo "Directory $RCCL_INSTALL_DIR not found!"
make MPI=1 MPI_HOME=${OMPI_INSTALL_DIR} NCCL_HOME=${RCCL_INSTALL_DIR} -j
cd


echo "--- Build ANP"
cd $WORKDIR
rm -rf amd-anp
git clone https://github.com/rocm/amd-anp.git
cd amd-anp
git checkout tags/v1.1.0-5
export RCCL_HOME=${WORKDIR}/rccl
export ROCM_PATH=/opt/rocm
export MPI_LIB_PATH=${WORKDIR}/ompi-4.1.6/build/ompi/.libs/
export MPI_INCLUDE=${WORKDIR}/ompi-4.1.6/install/include/
[ -d "$RCCL_HOME" ] || echo "Directory $RCCL_HOME not found!"
[ -d "$ROCM_PATH" ] || echo "Directory $ROCM_PATH not found!"
[ -d "$MPI_LIB_PATH" ] || echo "Directory $MPI_LIB_PATH not found!"
[ -d "$MPI_INCLUDE" ] || echo "Directory $MPI_INCLUDE not found!"
sed -n '65,75p' Makefile
sed -i '70,71d' Makefile
make RCCL_HOME=$RCCL_HOME MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH
sudo make RCCL_HOME=$RCCL_HOME ROCM_PATH=/opt/rocm install
cd

#export PATH=/home/amd/ompi-4.1.6/install/bin:/opt/rocm/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin
#export LD_LIBRARY_PATH=/home/amd/rccl/build/release:/home/amd-anp/build:/home/amd/ompi-4.1.6/install/lib
#export LD_PRELOAD=/home/amd/amd-anp/build/librccl-net.so:/home/amd/rccl/build/release/librccl.so.1.0

#/home/amd/ompi-4.1.6/install/bin/mpirun -np 16 --allow-run-as-root -H mia1-p01-g01:8,mia1-p01-g02:8 --bind-to numa -x NCCL_IB_GID_INDEX=1 -x NCCL_GDR_FLUSH_DISABLE=1 -x RCCL_GDR_FLUSH_GPU_MEM_NO_RELAXED_ORDERING=0 -x NCCL_GDRCOPY_ENABLE=0 -x PATH=${PATH} -x LD_LIBRARY_PATH=${LD_LIBRARY_PATH} -x NCCL_IB_HCA=rdma0:1,rdma1:1,rdma2:1,rdma3:1,rdma4:1,rdma5:1,rdma6:1,rdma7:1 --mca btl ^vader,openib --mca btl_tcp_if_include eno0 -x NCCL_TOPO_DUMP_FILE=/tmp/system_run2.txt -x HSA_NO_SCRATCH_RECLAIM=1 -x NCCL_IB_TC=104 -x NCCL_IB_FIFO_TC=192 -x NCCL_IGNORE_CPU_AFFINITY=1 -x NCCL_DEBUG=VERSION -x NET_OPTIONAL_RECV_COMPLETION=1 -x NCCL_IB_USE_INLINE=1 -x NCCL_SOCKET_IFNAME=eno0 -x IONIC_LOCKFREE=all -x NCCL_PXN_DISABLE=0 ${PER_NET_PEER_ARG_OPT_STR} ${EXT_STR} -x LD_PRELOAD="/home/amd/rccl/build/release/librccl.so.1.0 /home/amd/amd-anp/build/librccl-net.so"   /home/amd/rccl-tests/build/all_reduce_perf -b 1K -e 8G -f 2 -g 1 -n 50
