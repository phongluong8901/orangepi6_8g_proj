# --- Lên Proj 2: Chạy YOLO Real-time trên NPU (28.8 TOPS)
Để dựng proj_2_npu_yolo kế thừa thẳng khung web của Proj 1, bạn mở một cửa sổ SSH vào Orange Pi 6 và chạy 2 lệnh này để kiểm tra xem trên bản OS mới đã cài sẵn thư viện NPU (onnxruntime-zhouyi / aipu) ở đâu chưa:

Bash
find /usr /opt /lib -maxdepth 4 \( -iname "*zhouyi*" -o -iname "*aipu*" \) 2>/dev/null
pip list 2>/dev/null | grep -iE "onnx|zhouyi|aipu"

# ---
File cài NPU đã có sẵn ngay trong máy tại /usr/share/cix/pypi/, nhưng có một điểm quan trọng cần xử lý trước khi code Proj 2:

File có sẵn: onnxruntime_zhouyi-1.22.0-cp311-cp311-linux_aarch64.whl -> build riêng cho Python 3.11 (cp311).

Hệ thống hiện tại: Ubuntu 24.04 đang dùng mặc định Python 3.12, nên nếu cài thẳng vào .venv 3.12 sẽ báo lỗi không tương thích.


# ---
Cách tạo môi trường Python 3.11 và mở khóa NPU nhanh nhất
Chạy cụm lệnh sau trên SSH của Orange Pi 6 (dùng uv để kéo sẵn bản Python 3.11 mà không cần tự biên dịch):

Bash
# 1. Cai uv (mat khoang 5 giay)
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env

# 2. Tao thu muc Proj 2 va moi truong ao Python 3.11
mkdir -p ~/opi6_vision/proj2_npu_yolo
cd ~/opi6_vision/proj2_npu_yolo
uv venv --python 3.11 .venv
source .venv/bin/activate

# 3. Cai 2 goi NPU co san tren may + thu vien web/camera
uv pip install /usr/share/cix/pypi/ZhouyiOperators_x2-25.9.19-py3-none-any.whl
uv pip install /usr/share/cix/pypi/onnxruntime_zhouyi-1.22.0-cp311-cp311-linux_aarch64.whl
uv pip install fastapi uvicorn opencv-python-headless psutil numpy

# ---
Lỗi này do thư viện C++ của NPU (libaipu_layerlib.so) nằm trong thư mục riêng của CIX (/usr/share/cix/lib) nên hệ thống chưa tự tìm thấy khi nạp onnxruntime.

Bạn chạy cụm lệnh sau để tìm đúng đường dẫn, đăng ký cố định vào hệ thống (ldconfig) rồi test lại:

Bash
# 1. Tim vi tri file libaipu_layerlib.so
find /usr /opt /lib -name "libaipu_layerlib.so*" 2>/dev/null

# 2. Dang ky thu muc lib cua CIX vao he thong (chi can lam 1 lan)
echo "/usr/share/cix/lib" | sudo tee /etc/ld.so.conf.d/cix.conf
sudo ldconfig

# 3. Test lai NPU
python -c "import onnxruntime as ort; print(ort.get_available_providers())"

# ---
printf "/usr/share/cix/lib\n/usr/share/cix/lib/onnxruntime\n" | sudo tee /etc/ld.so.conf.d/cix.conf
sudo ldconfig
python -c "import onnxruntime as ort; print(ort.get_available_providers())"

# --- keo yolo
mkdir models -Force
uv run --with ultralytics --with onnx yolo export model=yolov8n.pt format=onnx imgsz=640 opset=12
move yolov8n.onnx models\
del yolov8n.pt

# --- deploy
.\deploy.ps1 -Run

# --- cuong buc tat tien tring trong ssh
pkill -9 -f uvicorn

# --- bat tren ssh
Bật nguồn NPU (tắt autosuspend) + thêm 2 thư mục cache bắt buộc của Zhouyi SDK (GRAPH_PATH và INTERMIDIATE_PATH — đúng chính tả INTERMIDIATE theo SDK), rồi test nạp model trực tiếp trên SSH của Orange Pi để xem log:

bash
echo "on" | sudo tee /sys/devices/platform/CIXH4000:00/power/control
cd /root/opi6_vision/proj2_npu_yolo
source .venv/bin/activate
export LD_LIBRARY_PATH=/usr/share/cix/lib:/usr/share/cix/lib/onnxruntime:$LD_LIBRARY_PATH
export AIPULIB_PATH=/usr/share/cix/lib/onnxruntime
export OPERATOR_PATH=/usr/share/cix/lib/onnxruntime/operator
export GRAPH_PATH=/tmp/zhouyi_cache/graph
export INTERMIDIATE_PATH=/tmp/zhouyi_cache/intermediate
mkdir -p "$GRAPH_PATH" "$INTERMIDIATE_PATH"
python -c "import onnxruntime as ort; s = ort.InferenceSession('models/yolov8n.onnx', providers=['ZhouyiExecutionProvider', 'CPUExecutionProvider']); print('OK:', s.get_providers())"