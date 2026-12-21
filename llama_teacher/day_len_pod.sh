#!/usr/bin/env bash
# Chạy trên máy mình: gửi llama_teacher/manual lên pod (không gửi kho Qwen).
# Cần chạy runpod_ops/local/01_ssh.sh <IP> <PORT> trước.
set -euo pipefail
cd "$(dirname "$0")"
rsync -rt --exclude=__pycache__ --exclude=/logs --exclude=/runs --exclude='/trajectory/pool/pool_llama_*' \
  manual/ runpod-p1p2:/workspace/llama_manual/
ssh runpod-p1p2 'command -v tmux >/dev/null || { apt-get update -qq && apt-get install -y -qq tmux; }; ls /workspace/llama_manual'
echo "PUSH DONE"
