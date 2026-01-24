#!/bin/bash

ROCE_DEVICES=$(ls /sys/class/infiniband/)
for profile in $(seq 1 1) ; do
  for roce_dev in $ROCE_DEVICES ; do
    sudo nicctl update dcqcn -r $roce_dev -i $profile --disable
  done
done
