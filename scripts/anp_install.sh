#!/bin/bash
set -x
WORKDIR=/opt

ANP_TAG="v1.3.0"

# Install build dependencies:
sudo apt install build-essential cmake gcc libudev-dev libnl-3-dev libnl-route-3-dev pkg-config pandoc

rmda_install() {
	cd $HOME/workspace
	rm -rf rdma-core
	# Clone the latest source code from the official repo:
	git clone https://github.com/linux-rdma/rdma-core.git
	cd rdma-core
	# Build and install:
	mkdir build && cd build
	cmake ..
	make
	cmake --install
	sudo make install
}

cd $WORKDIR
rm -rf amd-anp
git clone https://github.com/rocm/amd-anp.git -b $ANP_TAG
cd amd-anp
git checkout tags/$ANP_TAG
export RCCL_HOME=${WORKDIR}/rccl
export ROCM_PATH=/opt/rocm
export MPI_LIB_PATH=${WORKDIR}/ompi-5.0.8/build/ompi/.libs/
export MPI_INCLUDE=${WORKDIR}/ompi-5.0.8/install/include/
[ -d "$RCCL_HOME" ] || echo "Directory $RCCL_HOME not found!"
[ -d "$ROCM_PATH" ] || echo "Directory $ROCM_PATH not found!"
[ -d "$MPI_LIB_PATH" ] || echo "Directory $MPI_LIB_PATH not found!"
[ -d "$MPI_INCLUDE" ] || echo "Directory $MPI_INCLUDE not found!"
make RCCL_HOME=$RCCL_HOME MPI_INCLUDE=$MPI_INCLUDE MPI_LIB_PATH=$MPI_LIB_PATH
make RCCL_HOME=$RCCL_HOME ROCM_PATH=/opt/rocm install
cd
