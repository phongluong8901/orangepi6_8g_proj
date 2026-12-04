Đây là lỗi thiếu gói python3.12-venv trên Orange Pi 6 (hệ điều hành Ubuntu/Debian).

Nguyên nhân

Trong deploy.ps1, bước -Setup chạy lệnh:

bash
python3 -m venv .venv

Trên Debian/Ubuntu, bản cài đặt python3 mặc định không kèm sẵn module ensurepip (dùng để cài pip bên trong môi trường ảo .venv). Vì vậy quá trình tạo .venv bị thất bại ngay từ bước này và không thể chạy tiếp pip install -r requirements.txt.

Cách khắc phục
SSH vào Orange Pi 6 và cài đặt gói python3.12-venv:
bash
ssh orangepi@orangepi6.local
sudo apt update
sudo apt install -y python3.12-venv
Xóa thư mục .venv bị tạo dở trên Orange Pi 6 (nếu không xóa, lần sau tạo lại có thể vẫn thiếu pip):
bash
rm -rf ~/opi6_vision/proj1_cam_monitor/.venv
exit
Chạy lại lệnh deploy trên máy Windows của bạn:
powershell
.\deploy.ps1 -Setup -Run