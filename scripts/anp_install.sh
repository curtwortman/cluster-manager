#!/bin/bash
set -x

echo "--- Build ANP"

WORKDIR=/opt
ANP_TAG="v1.1.0-5"
ROCM_VERSION="7.1.1"
RCCL_VERSION="rocm-7.1.1"
OMPI_VERSION="5.0.8"
ROCM_PATH=/opt/rocm-$ROCM_VERSION
RCCL_HOME=/opt/rccl-$RCCL_VERSION
MPI_LIB_PATH=${WORKDIR}/ompi-${OMPI_VERSION}/build/ompi/.libs/
MPI_INCLUDE=${WORKDIR}/ompi-${OMPI_VERSION}/install/include/

cd $WORKDIR
rm -rf amd-anp-${ANP_TAG}
git clone https://github.com/rocm/amd-anp.git amd-anp-${ANP_TAG}
cd amd-anp-${ANP_TAG}
git checkout tags/${ANP_TAG}
[ -d "$RCCL_HOME" ] || echo "Directory $RCCL_HOME not found!"
[ -d "$ROCM_PATH" ] || echo "Directory $ROCM_PATH not found!"
[ -d "$MPI_LIB_PATH" ] || echo "Directory $MPI_LIB_PATH not found!"
[ -d "$MPI_INCLUDE" ] || echo "Directory $MPI_INCLUDE not found!"
#[[ $ANP_TAG == "v1.1.0-5" ]] && sed -n '65,75p' Makefile #TODO: double check to see if this is required
[[ $ANP_TAG == "v1.1.0-5" ]] && sed -i '70,71d' Makefile
make RCCL_HOME=$RCCL_HOME ROCM_PATH=$ROCM_PATH MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH
#sudo make RCCL_HOME=$RCCL_HOME ROCM_PATH=$ROCM_PATH install
cd $WORKDIR
