#!/bin/bash
set -x
sudo nicctl show qos # < verify QoS
#Clear statistics
sudo nicctl clear port statistics
sudo nicctl clear pipeline internal state
sudo nicctl clear rdma internal queue-pair
#Run RCCL and check for drops
sudo nicctl show port statistics
./rccl_n2.sh
./rccl_n4.sh
./rccl_n6.sh
sudo nicctl show port
sudo nicctl show version host-software
sudo nicctl show version firmware
sudo nicctl show port statistics
