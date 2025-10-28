#!/bin/bash
ROOT_DIR=${HOME}/ainic_sw
cd ${ROOT_DIR}
git clone https://github.com/ROCm/rdma-perftest.git
export RDMA_PERF_TEST=${ROOT_DIR}/rdma-perftest
cd $RDMA_PERF_TEST
./autogen.sh
./configure --prefix=${RDMA_PERF_TEST}/install -enable-rocm --with-rocm=/opt/rocm --enable-rocm-dmabuf
make
make install
