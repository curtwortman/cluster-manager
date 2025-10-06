#!/bin/bash

#MODEL="amd/Llama-3.1-8B-Instruct-FP8-KV"
MODEL="amd/Llama-3.1-70B-Instruct-FP8-KV"
#MODEL="deepseek-ai/DeepSeek-R1"

export HIP_VISIBLE_DEVICES=0,1,2,3,4,5,6,7

MODEL_PATH=$1
host_ip=0.0.0.0
export LD_LIBRARY_PATH=/opt/rocm/lib:/usr/local/lib
export SGLANG_USE_AITER=1

# --model-path $MODEL_PATH \
# --port 30025 \
# --host ${host_ip} \
python -m sglang.launch_server \
  --model $MODEL \
  --tp 8 \
  --trust-remote-code \
  --mem-fraction-static 0.8 \
  --attention-backend aiter

