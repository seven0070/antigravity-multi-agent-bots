#!/usr/bin/env bash
set -euo pipefail

pip install --quiet llama-cpp-python huggingface_hub
mkdir -p /home/antigravity/models
python3 -c "
from huggingface_hub import hf_hub_download
path = hf_hub_download(
    repo_id='mradermacher/Josiefied-Llama-3.2-1B-Instruct-abliterated-v1-GGUF',
    filename='Josiefied-Llama-3.2-1B-Instruct-abliterated-v1.Q4_K_M.gguf',
    local_dir='/home/antigravity/models'
)
print('Model ready:', path)
"
