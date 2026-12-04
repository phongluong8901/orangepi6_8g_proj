# ---
Với cụm phần cứng của Orange Pi 6 (12 nhân CPU, GPU Mali-G720 hỗ trợ Vulkan 1.3, NPU Zhouyi 28.8 TOPS, 8GB RAM) kết hợp con webcam có sẵn mic (/dev/video3 + plughw:2,0), bạn có thể chia rõ việc cho từng khối như sau để không khối nào bị bỏ phí:

1. Từng khối làm được gì với bài toán Camera?
CPU (12 nhân ARMv9):

Đọc luồng V4L2 (/dev/video3), giải mã MJPG 30 FPS.

Tiền xử lý ảnh (resize, chuẩn hóa) và hậu xử lý (NMS, theo dõi đối tượng/tracking như ByteTrack).

Dựng Web Server (FastAPI/WebRTC/MJPEG) để stream hình ảnh + khung nhận diện qua Wi-Fi về trình duyệt máy tính xem trực tiếp.

NPU (28.8 TOPS - /dev/aipu):

Đây là nơi gánh các tác vụ thị giác thời gian thực (real-time) với độ trễ cực thấp (chỉ vài ms/frame) và giữ cho CPU rảnh tay:

Phát hiện vật thể (YOLOv8 / YOLOv11 bản n/s/m).

Nhận diện khung xương, dáng người, cử chỉ tay (YOLO-Pose).

Phân vùng vật thể, tách nền (YOLO-Seg).

Nhận diện khuôn mặt (RetinaFace + MobileFaceNet/ArcFace).

Ước lượng chiều sâu từ 1 camera đơn (Depth Anything).

GPU (Mali-G720-Immortalis - Vulkan 1.3 / OpenCL):

Chạy VLM (Vision-Language Model) cục bộ: Dùng llama.cpp bật Vulkan để chạy các model AI "biết nhìn và hiểu" cỡ nhỏ vừa 8GB RAM (như Qwen2-VL-2B, SmolVLM, Moondream2 bản Q4_K_M). Khác với YOLO chỉ biết tên vật thể, VLM nhìn ảnh từ camera và trả lời câu hỏi tự nhiên, mô tả hành động, hoặc đọc chữ (OCR).

Tăng tốc xử lý ảnh (OpenCL/Vulkan): Resize, lọc nhiễu, ghép lớp đồ họa nếu luồng ảnh độ phân giải cao.

Mic tích hợp trên webcam (plughw:2,0):

Dùng làm kênh ra lệnh bằng giọng nói (kích hoạt bằng từ khóa hoặc Whisper) để hỏi hệ thống camera đang thấy gì.

# ---
2. Lộ trình 4 Project khai thác từ dễ đến "full tải"
Bạn nên làm theo cấu trúc module tách biệt, mỗi project kế thừa lại phần khung của project trước:

Proj 1 — Web Camera Monitor (Khai thác CPU + Mạng Wi-Fi)

Mục tiêu: Viết một server nhẹ đọc /dev/video3 (ép chuẩn MJPG 720p@30fps) và stream ra trình duyệt máy Windows ([http://192.168.1.11:8000](http://192.168.1.11:8000)).

Lợi ích: Dùng luôn giao diện này làm màn hình hiển thị chung cho toàn bộ các project AI phía sau mà không cần cắm màn hình HDMI vào Orange Pi 6.

Proj 2 — Real-time Vision Benchmark (Khai thác NPU 28.8 TOPS)

Mục tiêu: Chạy YOLOv8/YOLOv11 (hoặc YOLO-Pose) trực tiếp trên onnxruntime-zhouyi với luồng từ /dev/video3, vẽ khung nhận diện và stream lên web.

Thử nghiệm: Bật song song chế độ so sánh tốc độ (FPS, độ trễ ms, % CPU) giữa chạy trên CPU thuần và chạy trên NPU. Với 28.8 TOPS, bạn có thể thử chạy đồng thời 2 model cùng lúc (ví dụ: vừa detect người/vật thể vừa nhận diện khuôn mặt).

Proj 3 — Camera biết "nhìn và hiểu" (Khai thác GPU Mali-G720 Vulkan)

Mục tiêu: Build llama.cpp bản Vulkan, tải 1 model VLM nhẹ (~1.5GB - 2.5GB RAM). Trên web có nút "Chụp và hỏi" (hoặc hỏi bằng giọng nói qua mic webcam), hệ thống lấy khung hình hiện tại từ camera đẩy vào GPU để nó mô tả khung cảnh, đếm đồ vật hoặc đọc văn bản trước ống kính.

Proj 4 — Full Combo (NPU + GPU + CPU chạy song song)

Mục tiêu: Ghép Proj 2 và Proj 3 thành hệ thống giám sát thông minh (hoặc bộ não thị giác cho robot):

NPU canh gác liên tục 30 FPS (tốn rất ít tài nguyên).

Khi NPU phát hiện có người xuất hiện hoặc có sự kiện lạ (hoặc bạn gọi bằng giọng nói), CPU tự động cắt khung hình đó đẩy sang GPU (VLM) phân tích xem người đó đang làm gì rồi trả kết quả về log/web.

# --- tao code
