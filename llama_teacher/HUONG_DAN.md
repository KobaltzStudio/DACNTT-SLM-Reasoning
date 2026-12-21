# Hướng dẫn chạy Teacher Llama-3.2-3B trên RunPod

Mỗi khối lệnh có ghi chạy ở đâu: **[MÁY BẠN]** là terminal trên laptop, ở thư mục gốc dự án; **[POD]** là terminal sau khi đã `ssh` vào RunPod.

Chỉ đổi Teacher từ Qwen sang Llama. Student, ngân sách token, LoRA, 3 vòng và cách chọn B2–B5 giữ nguyên. Chỉ đánh giá trên D_dev.

Không cần tài khoản hay đăng nhập Hugging Face: script dùng bản `unsloth/Llama-3.2-3B-Instruct`, tải tự do.

## Phần A. Tạo pod trên web RunPod

1. Vào **Settings > SSH Public Keys**. Nếu chưa có khóa, in khóa ra rồi dán vào:

   **[MÁY BẠN]**
   ```bash
   cat ~/.ssh/runpod_ed25519.pub
   ```
2. Vào **Storage**, tạo Network Volume **50 GB**. Chọn khu vực có GPU L4.
3. Vào **Pods > Deploy**, chọn volume vừa tạo, rồi chọn:
   - GPU: **L4**, số lượng 1.
   - Lọc CUDA Version: **13.0 trở lên**.
   - Template: **RunPod PyTorch**.
   - Container disk: **30 GB**. Volume mount path: `/workspace`.
   - Bật SSH.
4. Đợi pod chạy, bấm **Connect**, tìm mục **SSH over exposed TCP**. Dòng đó có dạng:
   ```
   ssh root@194.68.1.2 -p 22011 -i ...
   ```
   Ở ví dụ này IP là `194.68.1.2`, PORT là `22011`.

Từ lúc này pod bắt đầu tính tiền.

## Phần B. Gửi code lên pod

**[MÁY BẠN]** (thay IP và PORT của bạn)
```bash
cd ~/Desktop/Code/DACNTT-SLM-Reasoning
bash runpod_ops/local/01_ssh.sh 194.68.1.2 22011
bash llama_teacher/day_len_pod.sh
```

- Lần đầu SSH hỏi `Are you sure you want to continue connecting`, gõ `yes`.
- Lệnh thứ hai phải in tên GPU (NVIDIA L4) và dung lượng `/workspace`.
- Lệnh thứ ba phải kết thúc bằng `PUSH DONE`.

Kho lời giải Qwen không được gửi lên pod.

## Phần C. Cài môi trường

**[MÁY BẠN]**
```bash
ssh runpod-p1p2
```

**[POD]**
```bash
cd /workspace/llama_manual
tmux new -s llama
source scripts/setup_pod.sh
```

- `tmux` giữ việc chạy khi laptop mất mạng hoặc tắt máy.
- Lần đầu `setup_pod.sh` cài vLLM nên lâu; các lần sau nhanh.
- Xong phải thấy một dòng có `gpu NVIDIA L4 | bf16 True | vllm 0.32.0`.
- Nếu thấy `bf16 False` hoặc `gpu None`: dừng lại, đổi pod khác.

## Phần D. Sinh lời giải

**D1. Chạy thử 100 bài (500 lời giải). [POD]**
```bash
bash scripts/sinh_loi_giai.sh thu
```

Cuối log có dạng (số của bạn sẽ khác):
```
RAW       500/5500
VALID     ...  (...%)      | Qwen: 4353 (79.1%)
PROBLEMS  ...  (need >= 1000)  | Qwen: 1032
MEAN LEN  ... tokens       | Qwen: 245.8
EXCLUDED  {...}
=== DONE
```

- `VALID`: tỷ lệ lời giải đúng mẫu và đúng đáp số.
- `PROBLEMS`: số bài có ít nhất một lời giải đúng. Chạy thử chỉ có 100 bài nên số này chưa đạt 1.000 là bình thường.
- `EXCLUDED`: lý do bị loại. `invalid_format` là sai mẫu, `invalid_answer` là sai đáp số.

Từ khoảng 91/100 bài trở lên là hợp lý để chạy đủ, vì 1.100 bài cần ít nhất 1.000 bài dùng được. Nếu thấp hơn thì dừng, xem lại `EXCLUDED`.

**D2. Chạy đủ 1.100 bài (5.500 lời giải). [POD]**
```bash
bash scripts/sinh_loi_giai.sh full
```

100 bài đã chạy thử được giữ lại, không sinh lại. Chỉ có một seed gốc là 20261009, giống lần sinh bằng Qwen.

## Phần E. Theo dõi và biết đã xong chưa

Rời tmux mà việc vẫn chạy: bấm `Ctrl+B`, thả ra, bấm `D`. Vào lại: `tmux attach -t llama`.

**[POD]**
```bash
cd /workspace/llama_manual
bash scripts/trang_thai.sh          # xem nhanh
tail -f logs/sinh_loi_giai.log      # xem liên tục, Ctrl+C để thoát
```

**[MÁY BẠN]**, không cần vào pod:
```bash
ssh runpod-p1p2 bash /workspace/llama_manual/scripts/trang_thai.sh
```

Đọc kết quả:

- `RUNNING` + `ĐANG CHẠY`: đang làm, cứ đợi.
- `DONE full` + `5500/5500`: **đã xong**.
- `FAILED`: có lỗi. Đọc cuối log, sửa, chạy lại đúng lệnh cũ.
- `RUNNING` + `KHÔNG có việc nào đang chạy`: pod bị ngắt. Chạy lại đúng lệnh cũ.

Chạy lại không làm mất phần đã sinh.

## Phần F. Lưu lời giải về dự án

**[MÁY BẠN]**
```bash
cd ~/Desktop/Code/DACNTT-SLM-Reasoning
bash llama_teacher/keo_ve.sh
```

Phải thấy `SHA OK | 5500/5500 ...` và `PULL DONE`. File nằm trong `llama_teacher/manual/trajectory/pool/`:

- `pool_llama_teacher_raw.jsonl`: 5.500 lời giải thô.
- `pool_llama_verified.jsonl`: lời giải đúng, **dùng để train**.
- `pool_llama_excluded.jsonl`: lời giải bị loại và lý do.
- `pool_llama_tokens.jsonl`: số token mỗi lời giải.
- `pool_llama_manifest.json`: số lượng và mã kiểm tra.

Lời giải Qwen cũ vẫn nằm trong `llama_teacher/luu_tru_qwen/` và không được dùng khi train.

## Phần G. Áp dụng: huấn luyện Student bằng lời giải Llama

Chỉ làm khi `PROBLEMS` từ 1.000 trở lên. Nếu thấp hơn, script tự dừng.

**G1. Đo S0 và NLL trước. [POD, trong tmux]**
```bash
cd /workspace/llama_manual
bash scripts/huan_luyen.sh 13 B0
```

Xem hai số `within-problem share` và `within-problem SD`, tức mức khác nhau giữa các lời giải của cùng một bài. Kho Qwen là **31,6%** và **0,0438**.

- Cả hai cao hơn rõ: nên chạy tiếp.
- Gần bằng hoặc thấp hơn: các phương pháp nhiều khả năng vẫn gần nhau. Nên cân nhắc trước khi tốn thêm giờ GPU.

**G2. Huấn luyện B5, B4, B2, B3 với seed 13. [POD, trong tmux]**
```bash
bash scripts/huan_luyen.sh 13
```

Mỗi phương pháp chạy 3 vòng: chọn lời giải, train, đánh giá 500 câu D_dev. Theo dõi:
```bash
bash scripts/trang_thai.sh
tail -f logs/huan_luyen_seed13.log
```

Bị ngắt thì chạy lại đúng lệnh cũ, các bước đã xong được bỏ qua.

**G3. Xem bảng điểm. [POD]**
```bash
source scripts/setup_pod.sh
python scripts/bang_ket_qua.py runs/llama
```

Mỗi ô là điểm chấm chặt / chấm lỏng. Mốc cũ với Teacher Qwen (D_dev, seed 13, S3, chấm chặt): B2 82,2; B3 80,6; B4 81,4; B5 82,8. Không so với bảng D_test trong báo cáo.

**G4. Kéo kết quả về. [MÁY BẠN]**
```bash
bash llama_teacher/keo_ve.sh            # điểm, log, danh sách lời giải được chọn
bash llama_teacher/keo_ve.sh adapter    # thêm cả adapter LoRA
```

Kết quả nằm trong `llama_teacher/manual/runs/llama/`.

**G5. Seed khác.** Một seed chưa đủ để kết luận. Nếu seed 13 ổn, chạy `bash scripts/huan_luyen.sh 42` rồi `2026`.

## Phần H. Tắt pod

Chỉ tắt sau khi đã thấy `SHA OK` và `PULL DONE`.

- **Stop/Terminate pod:** ngừng tính tiền GPU. Dữ liệu trên network volume vẫn còn.
- **Xóa network volume:** ngừng tính tiền lưu trữ, nhưng mất môi trường, mô hình và mọi thứ chưa kéo về.

Lần sau mở lại pod, IP và PORT thay đổi: chạy lại `01_ssh.sh` với số mới, vào pod, mở tmux và chạy tiếp.

## Thời gian trên L4 (0,59 USD/giờ lúc nhóm thuê trước đây)

- Sinh 5.500 lời giải: khoảng 10 phút nếu Llama nhanh như Qwen, chưa tính cài đặt và tải mô hình.
- Huấn luyện 4 phương pháp, seed 13: khoảng 3–4 giờ, khoảng 2 USD.

## Lỗi thường gặp

- **`Permission denied (publickey)`**: khóa SSH chưa được thêm ở Phần A, hoặc thêm sau khi pod đã tạo. Thêm khóa rồi tạo lại pod.
- **`Connection refused` hoặc treo**: IP/PORT cũ. Chạy lại `01_ssh.sh`.
- **`tmux: command not found`**: `apt-get update && apt-get install -y tmux`.
- **`duplicate session: llama`**: tmux đã mở sẵn, dùng `tmux attach -t llama`.
- **`Đang có việc khác chạy trên pod`**: đúng như vậy, xem `trang_thai.sh` và đợi.
- **`CUDA out of memory`**: có tiến trình cũ giữ GPU. Xem `nvidia-smi`, rồi Restart pod và chạy lại.
- **`No space left on device`**: kiểm tra `df -h /workspace /`, tăng dung lượng volume.
- **`Kho Llama chưa dùng được`**: chưa sinh đủ 5.500 lời giải hoặc dưới 1.000 bài dùng được.

## Ghi vào báo cáo

- Teacher: Llama-3.2-3B-Instruct, tải từ `unsloth/Llama-3.2-3B-Instruct`, revision `006f5dcd1393c3add266de40994ba96225e9689d`. Giấy phép Llama của Meta vẫn áp dụng. Chưa xác nhận trọng số giống hệt bản của Meta.
- Tham số sinh: nhiệt độ 0,7; top_p 0,9; không top_k; không repetition penalty; tối đa 512 token; 5 lời giải/bài. Qwen trước đây dùng top_p 0,8, top_k 20, repetition penalty 1,05.
- So sánh B2–B5 trong cùng kho Llama. Chưa có P1-DEFICIT và P1P2, vì bộ trích kỹ năng cần kiểm tra lại trên lời giải Llama.
