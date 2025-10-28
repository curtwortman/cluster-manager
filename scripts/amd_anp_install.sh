#!/bin/bash
AINIC_DIR=${HOME}/ainic_sw
cd ${AINIC_DIR}
wget https://github.com/ROCm/amd-anp/archive/refs/tags/v1.1.0-5.tar.gz
tar -zxvf v1.1.0-5.tar.gz
mv amd-anp-1.1.0-5 amd-anp
cd amd-anp
export RCCL_HOME=${AINIC_DIR}/rccl
#Set OMPI lib path
export MPI_LIB_PATH=${ROOD_DIR}/ompi-4.1.6/build/ompi/.libs/
#Set OMPI include path
export MPI_INCLUDE=${AINIC_DIR}/ompi-4.1.6/install/include
# build
make RCCL_HOME=$RCCL_HOME MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH
# to build with telmetry support:
#make ANP_TELEMETRY_ENABLED=1 RCCL_HOME=$RCCL_HOME MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH
# after make, make sure the following
# ls build/
# home  librccl-net.so  src
# install
make RCCL_HOME=$RCCL_HOME ROCM_PATH=/opt/rocm
