Khác biệt nằm ở kiến trúc SDK và tài nguyên phần cứng của hai con chip:

1. Khác nhau giữa "Biên dịch trước" (AOT) và "Biên dịch tại chỗ" (JIT)
Luckfox (Rockchip RV1106): RAM rất ít (128MB–256MB) và CPU yếu, không đủ sức tự dịch đồ thị AI trên mạch. Vì vậy Rockchip bắt buộc bạn phải dùng rknn-toolkit2 trên PC/Colab để biên dịch trước (AOT) và lượng tử hóa (quantize) từ .onnx sang file nhị phân .rknn khớp cứng với phần cứng NPU, rồi mới chép xuống mạch chạy.

Orange Pi 6 (CIX P1 / NPU Zhouyi): Có tới 8GB RAM và CPU 12 nhân ARMv9 rất mạnh. Hãng CIX viết sẵn plugin ZhouyiExecutionProvider cắm thẳng vào onnxruntime. Khi bạn nạp file .onnx chuẩn, nó sẽ tự biên dịch tại chỗ (JIT) ngay trên mạch cho NPU chạy (đó là lý do lần đầu nạp model sẽ hơi khựng vài giây), còn lớp nào NPU không hỗ trợ thì tự động đẩy sang CPU gánh tiếp.

2. Dùng thẳng .onnx có nhược điểm gì không?
Chạy thẳng yolov8n.onnx (FP32) rất tiện để test nhanh, nhưng chưa khai thác hết 100% mức 28.8 TOPS (vì con số 28.8 TOPS được hãng đo ở mức lượng tử hóa INT8).

Nếu sau này bạn cần ép tốc độ lên mức tối đa (hoặc chạy nhiều model cùng lúc không cần chờ biên dịch lúc khởi động), CIX cũng có bộ công cụ NOE / Zhouyi Compiler để lượng tử hóa INT8 và đóng gói sẵn thành file nhị phân (tương tự kiểu .rknn bên Rockchip).

Hiện tại với Proj 2, bạn cứ xuất yolov8n.onnx chạy thẳng trước để đo thử thực tế xem NPU chạy trực tiếp đã nhanh hơn CPU bao nhiêu lần nhé.


# ---
Đã cấu trúc lại toàn bộ project gọn gàng theo module và kiểm tra cú pháp (py_compile) sạch lỗi 100%:

text
proj_2_yolo/
├── app.py                     # FastAPI entry point + API routes (~83 dòng)
├── config.py                  # Cấu hình tập trung (camera, model paths, conf/iou, JPEG)
├── core/
│   ├── camera.py              # USBCamera (V4L2 + thread + frame_id condition)
│   ├── metrics.py             # Thông số hệ thống (CPU 12 core, RAM, Thermal, NPU devfreq)
│   └── pipeline.py            # VisionPipeline (1 thread AI dùng chung + phát MJPEG)
├── ai/
│   ├── noe_wrapper.py         # EngineInfer chính chủ CIX (hỗ trợ shared NPU context)
│   ├── preprocess.py          # Tiền xử lý ảnh dùng chung (letterbox RGB / resize BGR)
│   ├── yolo_detect.py         # Hậu xử lý & vẽ box YOLOv8 Detect (.cix & .onnx)
│   ├── yolo_pose.py           # Hậu xử lý 17 khớp xương + phân loại tư thế + vẽ skeleton
│   └── manager.py             # AIManager: quản lý chuyển mode (DUAL / POSE / NOE / CPU)
├── web/
│   └── index.html             # Giao diện Dashboard tách riêng HTML/CSS/JS
├── tools/
│   └── quantize_yolo.py       # Script quantize chạy trên PC (đã exclude khi deploy)
├── models/                    # yolov8n.cix, yolov8s-pose.cix, yolov8n_int8.onnx
└── deploy.ps1                 # Cập nhật exclude tools/, calib_imgs/, *.md

Các file chính bạn sẽ hay đụng tới khi mở rộng:

config.py: chỉnh camera, đường dẫn model, ngưỡng mặc định.
ai/manager.py: sau này muốn cắm thêm model mới (như ai/yolo_seg.py, ai/face_id.py, ai/depth.py, hoặc ai/vlm_gpu.py) chỉ cần viết 1 file riêng trong ai/ rồi đăng ký thêm mode ở đây.
web/index.html: sửa giao diện/nút bấm tách biệt hoàn toàn với code Python.
app.py: vẫn chạy nguyên bằng .\deploy.ps1 -Run như cũ.