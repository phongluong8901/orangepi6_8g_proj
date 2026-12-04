Trên Orange Pi 6 của bạn đã có sẵn bộ llama.cpp biên dịch riêng cho GPU Mali-G720 Vulkan trong /usr/share/cix/bin/ (llama-server-vulkan, llama-mtmd-cli-vulkan, llama-qwen2vl-cli).

Trước khi mình dựng code proj_4_vlm (Full Combo NPU canh gác real-time + GPU Mali-G720 chạy VLM "Chụp & Hỏi AI"), bạn chạy nhanh 2 lệnh này trên SSH để mình xem đúng cờ chạy Vulkan mà hãng CIX cấu hình sẵn trên board:

bash
cat /usr/share/cix/bin/npu/llamacpp_sanity.sh
echo "=== VULKAN DEVICES ==="
LD_LIBRARY_PATH=/usr/share/cix/lib:$LD_LIBRARY_PATH /usr/share/cix/bin/llama-server-vulkan --list-devices
echo "=== MMPROJ CHECK ==="
LD_LIBRARY_PATH=/usr/share/cix/lib:$LD_LIBRARY_PATH /usr/share/cix/bin/llama-server-vulkan --help | grep -iE "mmproj|n-gpu-layers" | head -n 10

# ---
Đã xác nhận GPU Mali-G720-Immortalis (7574 MiB UMA, FP16) và --mmproj hoạt động sẵn trên /usr/share/cix/bin/llama-server-vulkan. Mình chọn Qwen2-VL-2B-Instruct (Q4_K_M + mmproj-Q8_0, tổng ~1.7 GB) để chạy song song mượt với NPU trên 8 GB RAM, và bắt đầu dựng cấu trúc proj_4_vlm.

# ---
Cách chạy (chỉ 1 lệnh lần đầu)

Mở PowerShell tại proj_4_vlm (nhớ Ctrl+C tắt server Proj 3 cũ nếu còn chạy):

powershell
cd D:\All_proj\Embeded\OrangePi\proj_2_camera\proj_4_vlm
# Lần đầu: đồng bộ code + tải model Qwen2-VL-2B (~1.7 GB) trên board + chạy luôn
.\deploy.ps1 -DownloadVLM -Run
# Các lần sau (đã có model):
.\deploy.ps1 -Run

Mở http://192.168.1.11:8000, chờ góc phải hiện Vulkan Ready (mất ~10–20 giây để nạp model vào GPU Mali-G720) rồi bấm "Chụp & Hỏi GPU" hoặc bật Auto-Watch và giơ 2 tay thử nhé!