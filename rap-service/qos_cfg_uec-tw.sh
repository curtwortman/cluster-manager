#!/bin/bash
for i in $(sudo nicctl show port | grep Port | awk {'print $3'}); do sudo nicctl update port -p $i --pause-type none --rx-pause disable --tx-pause disable; done
for i in $(sudo nicctl show port | grep Port | awk '{print $3}'); do sudo nicctl update port --port $i --auto-neg disable; done # force disable for 400Gbps
cts_dscp=48
cts_prio=7
data_dscp=26
data_prio=3
default_prio=0
cnp_dscp=48
cnp_prio=7
sudo nicctl update qos --classification-type pcp
sudo nicctl update qos --classification-type dscp
sudo nicctl update qos dscp-to-purpose --dscp $cnp_dscp --purpose rdma-ack
sudo nicctl update qos dscp-to-purpose --dscp $data_dscp --purpose data
sudo nicctl update qos dscp-to-priority --dscp 0-63 --priority 0
sudo nicctl update qos dscp-to-priority --dscp 0-23,25-45,47-63 --priority $default_prio
sudo nicctl update qos dscp-to-priority --dscp $data_dscp --priority $data_prio
sudo nicctl update qos dscp-to-priority --dscp $cnp_dscp --priority $cnp_prio
