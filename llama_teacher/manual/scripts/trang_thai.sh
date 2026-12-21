#!/usr/bin/env bash
# Xem nhanh: việc nào đang chạy, xong hay lỗi.   bash scripts/trang_thai.sh
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
for f in logs/*.status; do [ -e "$f" ] && echo "$(basename "$f" .status): $(cat "$f")"; done
R=trajectory/pool/pool_llama_teacher_raw.jsonl; [ -f "$R" ] && echo "Lời giải đã sinh: $(wc -l < "$R")/5500"
if flock -n logs/.gpu.lock true 2>/dev/null; then echo "Tiến trình: KHÔNG có việc nào đang chạy"; else echo "Tiến trình: ĐANG CHẠY"; fi
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader 2>/dev/null
L=$(ls -t logs/*.log 2>/dev/null | head -1); [ -n "$L" ] && { echo "--- 8 dòng cuối $L"; tail -n 8 "$L"; }
