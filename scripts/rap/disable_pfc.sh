#!/bin/bash
ports=$(nicctl show port --brief | grep eth | awk '{print $1}')
echo $ports
for port in $ports
do
echo "configure pfc on $port"
echo "nicctl update port --port $port --pause-type none --tx-pause disable --rx-pause disable"
nicctl update port --port $port --pause-type none --tx-pause disable --rx-pause disable
done
nicctl update qos pfc --priority 3 --no-drop disable
