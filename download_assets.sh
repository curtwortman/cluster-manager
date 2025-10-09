#!/bin/bash

HF_HUB_ENABLE_HF_TRANSFER=1

echo "Pulling Docker images..."
docker pull rocm/sgl-dev:v0.5.3-rocm700-mi35x-20251008
docker save -o rocm--sgl-dev--v0.5.3-rocm700-mi35x-20251008.tar rocm/sgl-dev:v0.5.3-rocm700-mi35x-20251008     

echo "Downloading Grok-2 model and tokenizer..."
#huggingface-cli download xai-org/grok-2 --local-dir ./grok-2 --local-dir-use-symlinks False
#huggingface-cli download alvarobartt/grok-2-tokenizer --local-dir ./grok-2-tokenizer --local-dir-use-symlinks False

echo "Downloading Grok-1 model and tokenizer..."

#huggingface-cli download lmzheng/grok-1 --local-dir ./grok-1 --local-dir-use-symlinks False
#huggingface-cli download Xenova/grok-1-tokenizer --local-dir ./grok-1-tokenizer --local-dir-use-symlinks False

echo "Downloading Grok-1 model and tokenizer..."

#huggingface-cli download amd/grok-1-W4A8KV8 --local-dir ./grok-1-W4A8KV8 --local-dir-use-symlinks False
#huggingface-cli download Xenova/grok-1-tokenizer --local-dir ./grok-1-tokenizer --local-dir-use-symlinks False

echo "Pulling Docker images..."
docker pull rocm/sgl-dev:v0.5.3-rocm700-mi35x-20251007
docker save -o rocm--sgl-dev--v0.5.3-rocm700-mi35x-20251007.tar rocm/sgl-dev:v0.5.3-rocm700-mi35x-20251007

docker pull rocm/sgl-dev:v0.5.3-rocm700-mi35x-20251007-atten-opt
docker save -o rocm--sgl-dev--v0.5.3-rocm700-mi35x-20251007-atten-opt.tar rocm/sgl-dev:v0.5.3-rocm700-mi35x-20251007-atten-opt

docker pull rocm/sgl-dev:v0.5.3-rocm700-mi35x-20251007-fav3-asm
docker save -o rocm--sgl-dev--v0.5.3-rocm700-mi35x-20251007-fav3-asm.tar rocm/sgl-dev:v0.5.3-rocm700-mi35x-20251007-fav3-asm

echo "Generate checksums"
find . -type f -exec md5sum {} + > md5sums.txt

echo "All Docker images, models, and tokenizers have been downloaded successfully."
