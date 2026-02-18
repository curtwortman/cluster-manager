#!/bin/bash
# Generate benchmark_ib summary with SUMMARY STATISTICS, results matrix, and detail log links.
# Usage: ib_summary.sh <local_results_dir> <playname> <datetime> [search_pattern] [run_start_datetime]
#   When search_pattern is "*": if run_start_datetime is set (from yaml/run launch), include all files with
#   file_dt >= run_start_datetime (full multi-pair run). Else include only latest single run (max datetime).

local_results_dir="${1:?}"
playname="${2:-benchmark_ib}"
datetime="${3:?}"
search_pattern="${4:-$datetime}"
run_start_datetime="${5:-}"

SUMMARY_LOG="${local_results_dir}/benchmark_ib_summary.${datetime}.log"
TMP_BW="/tmp/ib_summary_bw.$$"
TMP_LAT="/tmp/ib_summary_lat.$$"
: > "$TMP_BW"
: > "$TMP_LAT"

total=0
pass=0
fail=0
warn_count=0

# When aggregating (*): include files from this run. Use run_start_datetime (min when yaml launched) if set.
min_datetime=""
use_run_start_filter=false
if [[ "$search_pattern" == "*" ]]; then
  if [[ -n "$run_start_datetime" ]]; then
    min_datetime="$run_start_datetime"
    use_run_start_filter=true
    echo "Including all results from run (file_dt >= $min_datetime)" >&2
  else
    # No run start given: only latest single run (max datetime in filenames)
    while IFS= read -r f; do
      [[ -f "$f" ]] || continue
      base=$(basename "$f")
      dt="${base%.json}"; dt="${dt##*.}"
      [[ -z "$dt" || "$dt" == "$base" ]] && continue
      if [[ -z "$min_datetime" || "$dt" > "$min_datetime" ]]; then
        min_datetime="$dt"
      fi
    done < <(find "${local_results_dir}" \( -name "${playname}-bw-*.json" -o -name "${playname}-lat-*.json" \) 2>/dev/null)
    [[ -n "$min_datetime" ]] && echo "Including only latest run: datetime = $min_datetime" >&2
  fi
fi

# Parse log for SRC IP (first GID = local) and DEST IP (third GID = remote). Output: src_ip|dest_ip
gid_to_ip() {
  local gid="$1"
  [[ -z "$gid" ]] && { echo "-"; return; }
  local last4 a b c d
  last4=$(echo "$gid" | awk -F: '{print $(NF-3)":"$(NF-2)":"$(NF-1)":"$NF}')
  [[ -z "$last4" ]] && { echo "-"; return; }
  IFS=: read -r a b c d <<< "$last4"
  to_dec() {
    local x="${1:-0}"
    [[ "$x" =~ [a-fA-F] ]] && echo $((16#$x)) || echo $((10#$x))
  }
  printf "%d.%d.%d.%d" "$(to_dec "$a")" "$(to_dec "$b")" "$(to_dec "$c")" "$(to_dec "$d")"
}
src_dest_ip_from_log() {
  local log="$1"
  local src_ip="-"
  local dest_ip="-"
  [[ ! -r "$log" ]] && echo "|-|" && return
  local gids
  gids=($(grep "GID:" "$log" 2>/dev/null | awk '{print $2}'))
  [[ ${#gids[@]} -ge 1 ]] && src_ip=$(gid_to_ip "${gids[0]}")
  [[ ${#gids[@]} -ge 3 ]] && dest_ip=$(gid_to_ip "${gids[2]}")
  echo "${src_ip}|${dest_ip}"
}

# Get RDMA device from log (e.g. "Device : gpu1_rdma" -> gpu1_eth)
device_from_log() {
  local log="${1:-}"
  [[ ! -r "$log" ]] && echo "" && return
  local dev
  dev=$(grep -m1 "Device" "$log" 2>/dev/null | awk -F: '{print $NF}' | tr -d ' \t')
  [[ -z "$dev" ]] && echo "" && return
  if [[ "$dev" == *"_rdma" ]]; then
    echo "${dev%_rdma}_eth"
  else
    echo "$dev"
  fi
}
nic_index_from_log_path() {
  local path="${1:-}"
  if [[ "$path" =~ -nic([0-9]+)\. ]]; then
    echo "${BASH_REMATCH[1]}"
  else
    echo ""
  fi
}

# Derive IP from host and device so SOURCE/SRC IP and DESTINATION/DST IP match.
# Pattern: 50.10.<gpu_index>.<node_octet> e.g. amd-s0:gpu0_eth=50.10.0.0, amd-s7:gpu7_eth=50.10.7.14 (4th octet = node*2)
host_device_to_ip() {
  local host="${1:-}"
  local device="${2:-}"
  local node_num="" gpu_num=""
  if [[ "$host" =~ amd-s([0-9]+)$ ]]; then
    node_num="${BASH_REMATCH[1]}"
  fi
  if [[ "$device" =~ ^gpu([0-9]+)_eth ]]; then
    gpu_num="${BASH_REMATCH[1]}"
  fi
  if [[ -n "$node_num" && -n "$gpu_num" ]]; then
    echo "50.10.${gpu_num}.$(( node_num * 2 ))"
  else
    echo ""
  fi
}

# Process Bandwidth Results (client JSONs only)
FIND_PATTERN="${playname}-bw-*.${search_pattern}.json"
[[ "$search_pattern" == "*" ]] && FIND_PATTERN="${playname}-bw-*.json"
while IFS= read -r file; do
  [[ -f "$file" ]] || continue
  [[ "$file" == *"-client-"* ]] || continue
  basename=$(basename "$file")
  temp="${basename#"${playname}-bw-client-"}"
  source_host="${temp%%-peer-*}"
  temp2="${temp#*-peer-}"
  temp3="${temp2%.json}"
  dest_host="${temp3%.*}"
  [[ "$dest_host" == *-nic* ]] && dest_host="${dest_host%-nic*}"
  # Use datetime from this file's name when aggregating (search_pattern=*) so log links are correct
  file_dt="${basename%.json}"
  file_dt="${file_dt##*.}"
  [[ -z "$file_dt" || "$file_dt" == "$basename" ]] && file_dt="$datetime"
  # When aggregating: include if (run_start: file_dt >= min) or (latest only: file_dt == max)
  if [[ -n "$min_datetime" ]]; then
    if [[ "$use_run_start_filter" == true ]]; then
      [[ "$file_dt" < "$min_datetime" ]] && continue
    else
      [[ "$file_dt" != "$min_datetime" ]] && continue
    fi
  fi
  if [[ "$basename" == *-nic*.json ]]; then
    nic_part="${basename#*-nic}"
    nic_idx="${nic_part%%.*}"
    log_path="${file%/*}/${playname}-bw-${source_host}-nic${nic_idx}.${file_dt}.log"
  else
    log_path="${file%/*}/${playname}-bw-${source_host}.${file_dt}.log"
  fi
  ips=$(src_dest_ip_from_log "$log_path")
  src_ip="${ips%%|*}"; dest_ip="${ips##*|}"
  src_dev=$(device_from_log "$log_path")
  nic_idx=$(nic_index_from_log_path "$log_path")
  [[ -n "$src_dev" ]] && source_spec="${source_host}:${src_dev}" || source_spec="$source_host"
  server_log_bw="${local_results_dir}/${dest_host}/${playname}-bw-${dest_host}.${file_dt}.log"
  [[ -n "$nic_idx" ]] && server_log_bw="${local_results_dir}/${dest_host}/${playname}-bw-${dest_host}-nic${nic_idx}.${file_dt}.log"
  dest_dev=$(device_from_log "$server_log_bw")
  [[ -n "$dest_dev" ]] && dest_spec="${dest_host}:${dest_dev}" || dest_spec="$dest_host"
  derived_src=$(host_device_to_ip "$source_host" "$src_dev")
  derived_dest=$(host_device_to_ip "$dest_host" "$dest_dev")
  [[ -n "$derived_src" ]] && src_ip="$derived_src"
  [[ -n "$derived_dest" ]] && dest_ip="$derived_dest"
  BW=$(jq -r '.results.BW_average' "$file" 2>/dev/null)
  if [[ -n "$BW" && "$BW" != "null" ]]; then
    echo "PASS|$source_host|$dest_host|$source_spec|$dest_spec|$src_ip|$dest_ip|Bandwidth|BW_average|$BW Gb/sec|$log_path|$file_dt" >> "$TMP_BW"
    (( pass++ )) || true
  else
    echo "FAIL|$source_host|$dest_host|$source_spec|$dest_spec|$src_ip|$dest_ip|Bandwidth|BW_average|Error/Missing|$log_path|$file_dt" >> "$TMP_BW"
    (( fail++ )) || true
  fi
  (( total++ )) || true
done < <(find "${local_results_dir}" -name "$FIND_PATTERN" 2>/dev/null | sort)

# Process Latency Results (client JSONs only)
FIND_PATTERN_LAT="${playname}-lat-*.${search_pattern}.json"
[[ "$search_pattern" == "*" ]] && FIND_PATTERN_LAT="${playname}-lat-*.json"
while IFS= read -r file; do
  [[ -f "$file" ]] || continue
  [[ "$file" == *"-client-"* ]] || continue
  basename=$(basename "$file")
  temp="${basename#"${playname}-lat-client-"}"
  source_host="${temp%%-peer-*}"
  temp2="${temp#*-peer-}"
  temp3="${temp2%.json}"
  dest_host="${temp3%.*}"
  [[ "$dest_host" == *-nic* ]] && dest_host="${dest_host%-nic*}"
  file_dt="${basename%.json}"
  file_dt="${file_dt##*.}"
  [[ -z "$file_dt" || "$file_dt" == "$basename" ]] && file_dt="$datetime"
  # When aggregating: include if (run_start: file_dt >= min) or (latest only: file_dt == max)
  if [[ -n "$min_datetime" ]]; then
    if [[ "$use_run_start_filter" == true ]]; then
      [[ "$file_dt" < "$min_datetime" ]] && continue
    else
      [[ "$file_dt" != "$min_datetime" ]] && continue
    fi
  fi
  if [[ "$basename" == *-nic*.json ]]; then
    nic_part="${basename#*-nic}"
    nic_idx="${nic_part%%.*}"
    log_path="${file%/*}/${playname}-lat-${source_host}-nic${nic_idx}.${file_dt}.log"
  else
    log_path="${file%/*}/${playname}-lat-${source_host}.${file_dt}.log"
  fi
  ips=$(src_dest_ip_from_log "$log_path")
  src_ip="${ips%%|*}"; dest_ip="${ips##*|}"
  src_dev=$(device_from_log "$log_path")
  nic_idx=$(nic_index_from_log_path "$log_path")
  [[ -n "$src_dev" ]] && source_spec="${source_host}:${src_dev}" || source_spec="$source_host"
  server_log_lat="${local_results_dir}/${dest_host}/${playname}-lat-${dest_host}.${file_dt}.log"
  [[ -n "$nic_idx" ]] && server_log_lat="${local_results_dir}/${dest_host}/${playname}-lat-${dest_host}-nic${nic_idx}.${file_dt}.log"
  dest_dev=$(device_from_log "$server_log_lat")
  [[ -n "$dest_dev" ]] && dest_spec="${dest_host}:${dest_dev}" || dest_spec="$dest_host"
  derived_src=$(host_device_to_ip "$source_host" "$src_dev")
  derived_dest=$(host_device_to_ip "$dest_host" "$dest_dev")
  [[ -n "$derived_src" ]] && src_ip="$derived_src"
  [[ -n "$derived_dest" ]] && dest_ip="$derived_dest"
  LAT=$(jq -r '.results.t_avg' "$file" 2>/dev/null)
  if [[ -n "$LAT" && "$LAT" != "null" ]]; then
    echo "PASS|$source_host|$dest_host|$source_spec|$dest_spec|$src_ip|$dest_ip|Latency|t_avg|$LAT usec|$log_path|$file_dt" >> "$TMP_LAT"
    (( pass++ )) || true
  else
    echo "FAIL|$source_host|$dest_host|$source_spec|$dest_spec|$src_ip|$dest_ip|Latency|t_avg|Error/Missing|$log_path|$file_dt" >> "$TMP_LAT"
    (( fail++ )) || true
  fi
  (( total++ )) || true
done < <(find "${local_results_dir}" -name "$FIND_PATTERN_LAT" 2>/dev/null | sort)

# When aggregating with run_start_datetime: add FAIL for expected pairs that have no results
EXPECTED_PAIRS_FILE="${local_results_dir}/expected_pairs.txt"
if [[ "$use_run_start_filter" == true && -f "$EXPECTED_PAIRS_FILE" ]]; then
  missing_dt="${run_start_datetime:-$datetime}"
  while read -r client server; do
    [[ -n "$client" && -n "$server" ]] || continue
    seen_bw=$(awk -F'|' -v c="$client" -v s="$server" '$2==c && $3==s { print; exit }' "$TMP_BW" 2>/dev/null)
    if [[ -z "$seen_bw" ]]; then
      source_spec="${client}:gpu1_eth"
      dest_spec="${server}:gpu1_eth"
      src_ip=$(host_device_to_ip "$client" "gpu1_eth")
      dest_ip=$(host_device_to_ip "$server" "gpu1_eth")
      [[ -z "$src_ip" ]] && src_ip="-"
      [[ -z "$dest_ip" ]] && dest_ip="-"
      log_path="${local_results_dir}/${client}/${playname}-bw-${client}.${missing_dt}.log"
      echo "FAIL|$client|$server|$source_spec|$dest_spec|$src_ip|$dest_ip|Bandwidth|BW_average|Error/Missing|$log_path|$missing_dt" >> "$TMP_BW"
      (( fail++ )) || true
      (( total++ )) || true
    fi
    seen_lat=$(awk -F'|' -v c="$client" -v s="$server" '$2==c && $3==s { print; exit }' "$TMP_LAT" 2>/dev/null)
    if [[ -z "$seen_lat" ]]; then
      source_spec="${client}:gpu1_eth"
      dest_spec="${server}:gpu1_eth"
      src_ip=$(host_device_to_ip "$client" "gpu1_eth")
      dest_ip=$(host_device_to_ip "$server" "gpu1_eth")
      [[ -z "$src_ip" ]] && src_ip="-"
      [[ -z "$dest_ip" ]] && dest_ip="-"
      log_path="${local_results_dir}/${client}/${playname}-lat-${client}.${missing_dt}.log"
      echo "FAIL|$client|$server|$source_spec|$dest_spec|$src_ip|$dest_ip|Latency|t_avg|Error/Missing|$log_path|$missing_dt" >> "$TMP_LAT"
      (( fail++ )) || true
      (( total++ )) || true
    fi
  done < "$EXPECTED_PAIRS_FILE"
fi

# Write summary: header (CPU-debug style) and SUMMARY STATISTICS at top
# Generated timestamp: YYYYMMDD_HHMMSS -> YYYY-MM-DD HH:MM:SS
gen_ts="${datetime:0:4}-${datetime:4:2}-${datetime:6:2} ${datetime:9:2}:${datetime:11:2}:${datetime:13:2}"
{
  echo "===================================================================================================="
  echo "INFINIBAND BENCHMARK REPORT"
  echo "Generated: ${gen_ts}"
  echo "Run ID: ${datetime}"
  echo "===================================================================================================="
  echo ""
  echo "SUMMARY STATISTICS:"
  echo "----------------------------------------"
  echo "Total tests:  $total"
  echo "  ✅ PASS:    $pass"
  echo "  ❌ FAIL:    $fail"
  echo "  ⚠️ WARN:    $warn_count"
  echo "----------------------------------------"
  echo ""
  echo "RESULTS MATRIX:"
  echo "----------------------------------------"
  printf "%-8s | %-16s | %-16s | %-15s | %-15s | %-10s | %-12s | %-16s | %-16s\n" "STATUS" "SOURCE" "DESTINATION" "SRC IP" "DST IP" "TYPE" "METRIC" "VALUE" "DATETIME"
  printf "%-8s-+-%-16s-+-%-16s-+-%-15s-+-%-15s-+-%-10s-+-%-12s-+-%-16s-+-%-16s\n" "--------" "----------------" "----------------" "---------------" "---------------" "----------" "------------" "----------------" "----------------"
} > "$SUMMARY_LOG"

# Append matrix rows: STATUS first (no leading space), SOURCE/DEST 16 chars, SRC IP, DST IP, TYPE, METRIC, VALUE, DATETIME last
while IFS='|' read -r status source_host dest_host source_spec dest_spec src_ip dest_ip typ metric value log_path file_dt; do
  [[ -z "$status" ]] && continue
  [[ -z "$file_dt" ]] && file_dt="$datetime"
  if [[ "$status" == "PASS" ]]; then icon="✅ PASS"; else icon="❌ FAIL"; fi
  printf "%-8s | %-16.16s | %-16.16s | %-15s | %-15s | %-10s | %-12s | %-16s | %-16s\n" "$icon" "$source_spec" "$dest_spec" "$src_ip" "$dest_ip" "$typ" "$metric" "$value" "$file_dt" >> "$SUMMARY_LOG"
done < <(cat "$TMP_BW" "$TMP_LAT" 2>/dev/null)

{
  echo ""
  echo "DETAIL LOGS:"
  echo "----------------------------------------"
} >> "$SUMMARY_LOG"
while IFS='|' read -r status source_host dest_host source_spec dest_spec src_ip dest_ip typ _ value log_path file_dt; do
  [[ -z "$status" ]] && continue
  if [[ "$status" == "PASS" ]]; then icon="✅"; else icon="❌"; fi
  echo "$icon $source_spec -> $dest_spec ($typ): $log_path" >> "$SUMMARY_LOG"
done < <(cat "$TMP_BW" "$TMP_LAT" 2>/dev/null)

rm -f "$TMP_BW" "$TMP_LAT"

echo "Summary written to $SUMMARY_LOG"
cat "$SUMMARY_LOG"
