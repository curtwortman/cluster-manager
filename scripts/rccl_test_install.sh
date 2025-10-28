#!/bin/bash
ROOT_DIR=${HOME}/ainic_sw
cd ${ROOT_DIR}
git clone https://github.com/ROCm/rccl-tests
cd rccl-tests
rm -rf build
make MPI=1 MPI_HOME=${ROOT_DIR}/ompi-4.1.6/install NCCL_HOME=${ROOT_DIR}/rccl -j
