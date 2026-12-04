Tắt chế độ tiết kiệm pin Wi-Fi (chống vọt ping) và bật tự kết nối:
Lúc nãy ping có lúc nhảy lên 121–137ms là do tính năng power_save của card Intel tự đưa Wi-Fi vào trạng thái ngủ. Tắt nó đi để SSH và điều khiển robot mượt hơn:

Bash
sudo nmcli connection modify "Gosu" connection.autoconnect yes
sudo nmcli connection modify "Gosu" 802-11-wireless.powersave 2
sudo nmcli connection up "Gosu"

Xác nhận: Chạy iw dev wlp1s0 get power_save trả về Power save: off.

# ---
Cấp quyền cổng Serial/UART và Camera cho user orangepi:
Giúp code Python/Rust/C++ sau này đọc trực tiếp /dev/ttyUSB*, /dev/ttyACM* (nối STM32, ESP32) và camera USB mà không cần chạy bằng sudo:

Bash
sudo usermod -aG dialout,video,plugdev $USER
Xác nhận: Đăng xuất rồi SSH lại, gõ groups thấy có tên dialout và video trong danh sách.

# ---

Kiểm tra nhanh Bluetooth của card Intel 8265:
Kiểm tra sẵn xem Bluetooth đã lên chưa (phòng khi sau này bạn nối tay cầm điều khiển xe robot):

Bash
systemctl is-active bluetooth
hciconfig -a | head -n 5
Xác nhận: Hiện active và thấy thiết bị hci0 ở trạng thái UP RUNNING.