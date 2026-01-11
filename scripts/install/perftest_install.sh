#!/bin/bash
AINIC_DIR=${HOME}/ainic_sw
cd ${AINIC_DIR}
git clone https://github.com/ROCm/rdma-perftest.git
export RDMA_PERFTEST=${AINIC_DIR}/rdma-perftest
cd $RDMA_PERFTEST
./autogen.sh
./configure --prefix=${RDMA_PERFTEST}/install -enable-rocm --with-rocm=/opt/rocm --enable-rocm-dmabuf
make
make install
