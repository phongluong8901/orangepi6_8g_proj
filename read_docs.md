# --- thong so chung
Chuẩn rồi. Con Orange Pi 6 (chip CIX P1 / CD8180) của bạn sở hữu bộ ba xử lý rất mạnh, với tổng sức mạnh AI cộng gộp đạt tới 45 TOPS khi phối hợp cả 3 khối:

NPU (28.8 TOPS): 3 nhân Zhouyi chuyên chạy AI, hỗ trợ đầy đủ định dạng INT4, INT8, INT16, FP16, BF16 và TF32.

GPU (Arm Immortalis-G720 MC10): Hỗ trợ Vulkan 1.3, OpenCL 3.0, OpenGL ES 3.2, Ray Tracing phần cứng và giải mã/mã hóa video tới 8K.

CPU (12 nhân 64-bit ARMv9): Gồm 8 nhân hiệu năng cao Cortex-A720 (4 nhân 2.6GHz + 4 nhân 2.4GHz) và 4 nhân tiết kiệm điện Cortex-A520 (1.8GHz), đi kèm RAM LPDDR5 băng thông cao.

# ---
Chiến lược "vắt kiệt" cả 3 khối song song trên bản 8GB RAM
Vì bản của bạn có 8GB RAM (~7.4GB khả dụng), cách khai thác tối đa mà không bị tràn RAM hay nghẽn cổ chai là chia đúng việc cho từng khối để chạy song song:

Dồn Thị giác & Giọng nói vào NPU (28.8 TOPS): Chạy YOLO (từ camera USB /dev/video3), nhận diện khuôn mặt, hoặc Whisper/VAD qua onnxruntime-zhouyi. NPU xử lý INT8/FP16 cực nhanh và giữ cho CPU rảnh tay.

Dồn Local LLM vào GPU (Vulkan 1.3): Build llama.cpp bật backend Vulkan chạy các model GGUF Q4_K_M cỡ 1.5B - 3B (tốn khoảng 2-3GB RAM) như Qwen2.5-3B hoặc LFM2 để làm não suy luận/gọi lệnh cho robot với tốc độ sinh chữ mượt mà.

Dồn Điều phối & Thời gian thực vào CPU (8 nhân lớn A720): Chạy hệ thống RAG, FastAPI/WebSocket server, quản lý luồng UART/Serial xuống STM32H743 và ESP32-S3. Khi cần ép hiệu năng, ta sẽ ghim (pin) tiến trình nặng vào cụm nhân A720 vì băng thông bộ nhớ của cụm A520 chỉ bằng khoảng một nửa.

# --- 
Bước 1: Quét tình trạng driver NPU, GPU và xung nhịp hiện tại
Trước khi cài môi trường và kéo tải nặng, bạn chạy cụm lệnh này trên Orange Pi 6 để kiểm tra xem bản OS mới đã mở sẵn node phần cứng NPU, GPU Vulkan và chế độ hiệu năng chưa:

Bash
ls -la /dev/mali* /dev/aipu* /dev/dri* 2>/dev/null
vulkaninfo --summary 2>/dev/null | grep -E "deviceName|driverName|apiVersion"
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
cat /sys/class/thermal/thermal_zone*/temp | head -n 5

Lưu ý: Nếu muốn chạy hết công suất khi benchmark hoặc chạy AI liên tục, nhớ đảm bảo quạt tản nhiệt PWM đang quay tốt và nguồn Type-C PD đủ 65W-100W.

Tình trạng phần cứng trên bản OS mới rất đẹp, mọi node tăng tốc đều đã mở sẵn:

NPU (/dev/aipu): Driver nhân Zhouyi đã nạp xong và mở full quyền (rw-rw-rw-).

GPU (Mali-G720-Immortalis): Đã nhận chuẩn Vulkan 1.3.296 — điều kiện lý tưởng để chạy Local LLM bằng GPU.

Nhiệt độ & CPU: Rất mát (43°C – 51°C), xung nhịp đang ở chế độ schedutil (tự tăng giảm theo tải; khi cần benchmark tối đa ta chuyển sang performance sau).

Để không bị tràn 8GB RAM và dễ đo hiệu năng từng khối, ta sẽ triển khai theo thứ tự GPU (LLM) -> NPU (YOLO + Camera /dev/video3) -> Chạy song song cả 3 khối.

# --- shutdown
shutdown -h now