#!/bin/bash
ROOT_DIR=${HOME}/ainic_sw
cd ${ROOT_DIR}
wget https://github.com/ROCm/rccl/archive/refs/tags/drop/2025-08.tar.gz
tar -zxvf 2025-08.tar.gz
mv rccl-drop-2025-08 rccl
cd rccl
./install.sh -l --prefix build/ --disable-mscclpp --disable-msccl-kernel
