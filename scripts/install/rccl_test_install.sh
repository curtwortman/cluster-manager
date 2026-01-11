#!/bin/bash
AINIC_DIR=${HOME}/ainic_sw
cd ${AINIC_DIR}
git clone https://github.com/ROCm/rccl-tests
cd rccl-tests
rm -rf build
make MPI=1 MPI_HOME=${AINIC_DIR}/ompi-4.1.6/install NCCL_HOME=${AINIC_DIR}/rccl -j
