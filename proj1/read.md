# --- camera usb
Được, cắm là chạy (plug & play). Hầu hết webcam USB và module camera USB hiện nay đều dùng chuẩn UVC (USB Video Class), nên nhân Linux trên Orange Pi 6 đã có sẵn driver uvcvideo và tự nhận ngay mà không cần cài thêm driver.

# ---
Kiểm tra bo mạch đã nhận camera và tạo cổng /dev/video* chưa:

Bash
lsusb
ls -la /dev/video*

Xác nhận: Thấy tên camera trong danh sách lsusb và xuất hiện thiết bị /dev/video0 (thường một camera UVC sẽ tạo 2 node như video0 và video1, trong đó video0 là luồng ảnh chính).

- 
Xem các định dạng ảnh và FPS mà camera hỗ trợ:

Bash
sudo apt install -y v4l-utils
v4l2-ctl --list-devices
v4l2-ctl -d /dev/video0 --list-formats-ext

Xác nhận: Hiện bảng độ phân giải (ví dụ 640x480, 1280x720, 1920x1080) kèm định dạng MJPG hoặc YUYV.

- 
Chụp thử 1 ảnh kiểm tra (khi đang dùng SSH không cắm màn hình):

Bash
sudo apt install -y fswebcam
fswebcam -d /dev/video0 -r 640x480 test.jpg
Xác nhận: Tạo thành công file test.jpg mà không báo lỗi quyền truy cập hay timeout.

# --- thong so
Camera USB của bạn (XWF-1080P) đã nhận bình thường, nhưng nó nằm ở /dev/video3 (còn /dev/video0 là cổng ISP nội bộ của chip CIX nên fswebcam mới báo lỗi).

Bạn chạy lại 2 lệnh sau với đúng cổng /dev/video3:

Xem độ phân giải và FPS hỗ trợ:

Bash
v4l2-ctl -d /dev/video3 --list-formats-ext
Chụp thử 1 ảnh kiểm tra:

Bash
fswebcam -d /dev/video3 -r 1280x720 --no-banner test.jpg
ls -lh test.jpg

# 
Điểm quan trọng nhất rút ra từ bảng thông số vừa quét là luôn ép chuẩn MJPG khi code (đặc biệt ở 720p/1080p):

MJPG: Đạt trọn 30 FPS ở cả 1920x1080 và 1280x720.

YUYV: Chỉ còn 10 FPS ở 720p và tụt xuống 5 FPS ở 1080p.

Nếu muốn kéo ảnh test.jpg về máy Windows để xem thử độ nét, chạy lệnh này trên PowerShell (chú ý lúc nãy bạn đang chạy bằng root nên file nằm ở /root/test.jpg):

PowerShell
scp root@orangepi6.local:/root/test.jpg .

Còn sau này khi mở bằng OpenCV trên Python, bạn set sẵn 4 dòng này để giữ 30 FPS ổn định:

Python
cap = cv2.VideoCapture(3, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

Wi-Fi, anten và camera đều đã thông hết rồi. Bước tiếp theo bạn muốn stream thử camera này qua Wi-Fi về máy tính, cài lại môi trường NPU (onnxruntime-zhouyi) để chạy YOLO, hay bắt đầu nối STM32/ESP32?


# --- kiem tra cac thiet bi hien co
aplay -l
arecord -l

Quá ngon, kết quả cho thấy hệ thống âm thanh của bạn đã đủ cả đầu vào lẫn đầu ra mà chưa cần mua thêm gì:

Micro có sẵn trong webcam USB (card 2, device 0 - XWF-1080P): Linux đã nhận chuẩn USB Audio (plughw:2,0). Bạn có thể dùng luôn mic này để chạy Whisper nhận lệnh giọng nói cho robot.

Âm thanh tích hợp trên bo mạch (card 0, device 0 - ALC269VC Analog): Đây là chip âm thanh Realtek tích hợp cho jack 3.5mm và chân loa/mic rời trên bo. (Còn card 1 là âm thanh xuất ra cổng HDMI/DisplayPort).

# --- check camera usb co ca mic ?
Đúng rồi, có tích hợp sẵn micro luôn.

Lúc nãy bạn chạy arecord -l, hệ thống đã báo rõ dòng này:

card 2: XWF1080P [XWF-1080P], device 0: USB Audio

Nghĩa là chỉ cần cắm đúng 1 sợi dây USB của con webcam đó vào Orange Pi 6 là bạn có sẵn cả 2 thứ chạy độc lập:

Camera (hình ảnh): nằm ở /dev/video3

Micro (thu âm): nằm ở plughw:2,0

Nếu bạn muốn thử xem mic trên con webcam này thu có rõ không (trước khi tính làm mấy thứ khác), cứ chạy thử lệnh thu 5 giây này rồi nói gần webcam:

Bash
arecord -D plughw:2,0 -f S16_LE -r 16000 -c 1 -d 5 test_mic.wav
Nếu chưa cắm loa hay tai nghe vào Orange Pi 6, bạn kéo file đó về máy Windows nghe thử bằng lệnh (trên PowerShell):

PowerShell
scp root@orangepi6.local:/root/test_mic.wav .
Cứ làm từng bước nhỏ cho chắc, test xong mic (hoặc bỏ qua nếu chưa cần) thì bảo mình nhé.

# --- setup proj wih camera