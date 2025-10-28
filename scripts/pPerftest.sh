#!/usr/bin/bash

set -x

server=smci1
client=smci_2
HOSTLIST=(smci_1 smci_2)
#HOSTLIST=(gpu8e8b gpu8ea9 gpu8f85 gpu908e gpu90b6 gpu910b gpu9151 gpu916a gpu91f6 gpu92c8 gpu935e gpu9412 gpu943a gpu945t gpu9462 gpu9e3a)
#HOSTLIST=(gpu8e8b gpu8ea9 gpu8f85 gpu908e gpu90b6 gpu910b gpu9151 gpu916a gpu91f6 gpu945t)
#HOSTLIST=(gpu8e8b gpu8ea9 gpu8f85 gpu908e gpu90b6 gpu910b gpu9151 gpu916a gpu91f6 gpu945t gpu9462)
num_hosts=${#HOSTLIST[@]}

username=brablack

ITERATIONS=1

perftest_path=/home/brablack/perftest/

# Perftest Runtime Variables == perfVar
#perfVar+="-x 3 "
# -q == number of QP's per connection
perfVar+="-q 2 "
# --report_gbits - reports output in gigabits per second
perfVar+="--report_gbits "
# -b == run 'bidirectional' mode (have this if running bidirectional test, comment out if performing unidirectional test)
perfVar+="-b "
# -a all sizes
perfVar+="-a "
# -s start at 128K
#perfVar+="-s 8124K "
# Duration - 300 seconds = 5 minutes
#perfVar+="-D 300 "

# disable ACS
#ssh ${username}@${server} "sudo /mnt/cluster/disable-acs.sh"
#ssh ${username}@${client} "sudo /mnt/cluster/disable-acs.sh"
#sleep 3

node=(0 0 0 0 1 1 1 1)
#rdmadev=(bnxt_re0 bnxt_re1 bnxt_re2 bnxt_re3 bnxt_re4 bnxt_re5 bnxt_re6 bnxt_re7)
rdmadev=(mlx5_0 mlx5_1 mlx5_2 mlx5_3 mlx5_4 mlx5_5 mlx5_6 mlx5_7)
rocm_dev=(0 1 2 3 4 5 6 7)
num_dev=${#rdmadev[@]}

port=(18501 18502 18503 18504 18505 18506 18507 18518)
startingport=18501

for i in $(seq 1 $ITERATIONS); do

:'
# bandwidth tests unidirectional 
for benchmark in ib_read_bw ib_write_bw ib_send_bw; do
  sleep 30
  ssh ${username}@${server} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
  ssh ${username}@${client} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
    for i in $(seq 0 $((num_dev - 1))); do
  printf "deviceinfo -- rdmadev: %s,\tlocal_ipaddr: %s,\trocm_dev: %s\n port: %s\n" ${rdmadev[i]} ${server} ${rocm_dev[i]} ${remote_ipaddr[i]} ${port[i]} 
  
  tag=${benchmark}-${rdmadev[i]}-${server}-${client}-${rocm_dev[i]}-$(date +%Y%m%d-%H%M%S)-${i} 

        # H2H bandwidth
        ssh ${username}@${server} "${perftest_path}/${benchmark} -d ${rdmadev[i]} -x 3 -q 2 --report_gbits -F -a -p ${port[i]}" &
  sleep 2
  ssh ${username}@${client} "${perftest_path}/${benchmark} -d ${rdmadev[i]} -x 3 -q 2 --report_gbits -F -a ${server} -p ${port[i]}" 2>&1 | tee ${tag}_h2h_unidi.log &
  sleep 2 
    done
  printf "sleeping 30 seconds between tests";    sleep 30
done

'
:'
# bandwidth tests unidirectional D2D
#for benchmark in ib_read_bw ib_write_bw ib_send_bw; do
for benchmark in ib_write_bw; do
  sleep 30
  #ssh ${username}@${server} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
  #ssh ${username}@${client} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
      
  for j in $(seq 0 $((num_hosts /2))); do 
    server=${HOSTLIST[j]}
    client=${HOSTLIST[$((num_hosts - j - 1))]}  
    for i in $(seq 0 $((num_dev - 1))); do

  printf "deviceinfo -- rdmadev: %s,\tlocal_ipaddr: %s,\trocm_dev: %s\n port: %s\n" ${rdmadev[i]} ${server} ${rocm_dev[i]} ${remote_ipaddr[i]} ${port[i]} 
  
  tag=${benchmark}-${rdmadev[i]}-${server}-${client}-${rocm_dev[i]}-$(date +%Y%m%d-%H%M%S)-${i} 

        # D2D bandwidth
        ssh ${username}@${server} "${perftest_path}${benchmark} -d ${rdmadev[i]} -x 3 -q 2 --report_gbits --use_rocm=${rocm_dev[i]} -F -a -p ${startingport}" &
        sleep 1
  ssh ${username}@${client} "${perftest_path}${benchmark} -d ${rdmadev[i]} -x 3 -q 2 --report_gbits --use_rocm=${rocm_dev[i]} -F -a ${server} -p ${startingport}" 2>&1 | tee ${tag}_d2d_unidi.log &
  sleep 1 
  startingport=$(($startingport+1))
    done
done
  printf "sleeping 30 seconds between tests";    sleep 30
done
 '
:'
# bandwidth tests bidirectional H2H
for benchmark in ib_read_bw ib_write_bw ib_send_bw; do
  sleep 30
  ssh ${username}@${server} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
  ssh ${username}@${client} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
    for i in $(seq 0 $((num_dev - 1))); do
        printf "deviceinfo -- rdmadev: %s,\tlocal_ipaddr: %s,\trocm_dev: %s\n" ${rdmadev[i]} ${server} ${rocm_dev[i]}
   
  tag=${benchmark}-${rdmadev[i]}-${server}-${client}-${rocm_dev[i]}-$(date +%Y%m%d-%H%M%S)-${i} 
        # H2H bandwidth
        ssh ${username}@${server} "${perftest_path}${benchmark} -d ${rdmadev[i]} -x 3 -q 2 --report_gbits -F -a -b" &
  sleep 2
  ssh ${username}@${client} "${perftest_path}/${benchmark} -d ${rdmadev[i]} -x 3 -q 2 --report_gbits -F -a -b ${server}" 2>&1 | tee ${tag}_h2h_bidi.log &
        sleep 2
    done
    sleep 30
done
'

# bandwidth tests bidirectional D2D
for benchmark in ib_write_bw; do
#for benchmark in ib_read_bw ib_write_bw ib_send_bw; do
  #sh ${username}@${server} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
  #sh ${username}@${client} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
#        for j in $(seq 0 3); do
  for j in $(seq 0 $(((num_hosts /2)-1))); do
                server=${HOSTLIST[j]}
                client=${HOSTLIST[$((num_hosts - j - 1))]}
      for i in $(seq 0 $((num_dev - 1))); do
            printf "deviceinfo -- rdmadev: %s,\tlocal_ipaddr: %s,\trocm_dev: %s\n" ${rdmadev[i]} ${server} ${rocm_dev[i]}

  tag=${benchmark}-${rdmadev[i]}-${server}-${client}-${rocm_dev[i]}-$(date +%Y%m%d-%H%M%S)-${i}
  echo ${benchmark} ${perfVar} "--use_rocm= "${rocm_dev[i]} " -p "${startingport}  2>&1 | tee -a ${tag}_d2d_bidi.log &
        # D2D bandwidth
        ssh ${username}@${server} "${perftest_path}/${benchmark} -d ${rdmadev[i]} ${perfVar} --use_rocm=${rocm_dev[i]} -p ${startingport}" &
        sleep 1
        ssh ${username}@${client} "${perftest_path}/${benchmark} -d ${rdmadev[i]} ${perfVar} --use_rocm=${rocm_dev[i]} ${server} -p ${startingport}" 2>&1 | tee -a ${tag}_d2d_bidi.log &
#        sleep 1
  startingport=$(($startingport+1))
    done
done
    sleep 30
done

:'
## latency tests H2H
for benchmark in ib_read_lat ib_write_lat ib_send_lat; do
  sleep 30
  ssh ${username}@${server} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
  ssh ${username}@${client} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
    for i in $(seq 0 $((num_dev - 1))); do
        printf "deviceinfo -- rdmadev: %s,\tlocal_ipaddr: %s,\trocm_dev: %s\n" ${rdmadev[i]} ${server} ${rocm_dev[i]}
 
  tag=${benchmark}-${rdmadev[i]}-${server}-${client}-${rocm_dev[i]}-$(date +%Y%m%d-%H%M%S)-${i} 

        # H2H latency
        ssh ${username}@${server} "${perftest_path}/${benchmark} -d ${rdmadev[i]} -x 3 -F -a" &
        sleep 2
  ssh ${username}@${client} "${perftest_path}/${benchmark} -d ${rdmadev[i]} -x 3 -F -a ${server}" 2>&1 | tee ${tag}_h2h.log
  sleep 2
    done
    sleep 30
done
'
:'
## latency tests D2D
for benchmark in ib_write_lat; do
#for benchmark in ib_read_lat ib_write_lat ib_send_lat; do
  sleep 30
  ssh ${username}@${server} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
  ssh ${username}@${client} "killall ib_send_lat ib_read_lat ib_write_lat ib_send_bw ib_read_bw ib_write_bw; sleep 3"
    for i in $(seq 0 $((num_dev - 1))); do
        printf "deviceinfo -- rdmadev: %s,\tlocal_ipaddr: %s,\trocm_dev: %s\n" ${rdmadev[i]} ${server} ${rocm_dev[i]}
 
  tag=${benchmark}-${rdmadev[i]}-${server}-${client}-${rocm_dev[i]}-$(date +%Y%m%d-%H%M%S)-${i} 

        # D2D latency
        ssh ${username}@${server} "${perftest_path}/${benchmark} -d ${rdmadev[i]} -x 3 --use_rocm=${rocm_dev[i]} -F -a" &
  sleep 2
        ssh ${username}@${client} "${perftest_path}/${benchmark} -d ${rdmadev[i]} -x 3 --use_rocm=${rocm_dev[i]} -F -a ${server}" 2>&1 | tee ${tag}_d2d.log
  sleep 2
    done
    sleep 30
done
'
done

