#!/bin/bash

wget http://dcgpuval-storage.amd.com/mi300/ras/SCELNX_64
chmod +x SCELNX_64
sudo ./SCELNX_64 /o /s dump_bios.txt
