#!/bin/bash
set -euo pipefail
set -x

#MODEL="amd/Llama-3.1-8B-Instruct-FP8-KV"
MODEL="amd/Llama-3.1-70B-Instruct-FP8-KV"
#MODEL="deepseek-ai/DeepSeek-R1"

echo "running bench"
num_prompt=64
input_sizes=(4000 8000)
output_sizes=(600 800 1000)
output_sizes=(1000)
request_rates=(8 1 2 4 8)

#       --host 0.0.0.0 \
#       --port 30025 \
for input_size in "${input_sizes[@]}" ; do
  for output_size in "${output_sizes[@]}" ; do
    for request_rate in "${request_rates[@]}" ; do
      echo "num_prompt=${num_prompt}, input_size=${input_size}, output_size=${output_size}, request_rate=${request_rate}"
      python3 -m sglang.bench_serving \
        --model $MODEL  \
        --num-prompts "${num_prompt}" \
        --random-input-len "${input_size}" \
        --random-output-len "${output_size}" \
        --random-range-ratio 1 \
        --request-rate "${request_rate}" \
        --extra-request-body '{"chat_template_kwargs":{"enable_thinking":false}}'
    done
  done
done
