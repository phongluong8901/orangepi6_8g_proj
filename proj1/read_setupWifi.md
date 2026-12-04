# --- quet Lan
1..254 | ForEach-Object { $ip = "192.168.1.$_"; Start-Process -NoNewWindow ping -ArgumentList "-n 1 -w 100 $ip" } ; Start-Sleep 2 ; arp -a | findstr "dynamic"

# --- ping
ping orangepi6.local

# --- xoa khoa cu ssh
ssh-keygen -R orangepi6.local

# --- ssh
ssh orangepi@192.168.1.50

ssh orangepi@orangepi6.local

# --- check thong so
- Kiểm tra phần cứng Intel 8265 trên bus PCIe và USB
lspci | grep -i -E "net|intel|wireless"
lsusb | grep -i -E "intel|bluetooth|8087"

- Liệt kê các card mạng và trạng thái quản lý Wi-Fi:
ip -br link
nmcli device status

- Quét và kết nối Wi-Fi qua nmcli
nmcli device wifi rescan
nmcli device wifi list
sudo nmcli device wifi connect "Gosu" password "123456789"

# --- thieu firmware
Phần cứng đã nhận đủ cả Wi-Fi lẫn Bluetooth của Intel 8265 (01:00.0 Network controller: Intel Corporation Wireless 8265 / 8275 và Bus 012 Device 002: ID 8087:0a2b Intel Corp. Bluetooth), nhưng giao diện mạng wlan0 / wlp... chưa hiện ra nên nmcli mới báo Error: No Wi-Fi device found..

Trường hợp này thường do driver iwlwifi chưa tự load hoặc đang thiếu file firmware iwlwifi-8265-*.ucode trên bản OS Noble mới. Bạn kiểm tra nhanh bằng các lệnh sau:

sudo dmesg | grep -i -E "iwl|8265|wifi|rfkill"
sudo modprobe -v iwlwifi
ls -la /lib/firmware/iwlwifi-8265*


# --- check va fix
Tìm đúng nguyên nhân rồi: driver iwlwifi đã nhận card ở 0000:01:00.0, nhưng trên bản OS mới này đang thiếu trọn bộ file firmware iwlwifi-8265-22.ucode đến iwlwifi-8265-36.ucode (Direct firmware load for iwlwifi-8265-...ucode failed with error -2 và no suitable firmware found!).

Vì cáp mạng LAN (enp49s0) của bạn đang kết nối sẵn, cài lại gói firmware và nạp lại driver là lên ngay:

Bash
sudo apt update && sudo apt install -y linux-firmware
sudo modprobe -r iwlmvm iwlwifi && sudo modprobe iwlwifi
ls -la /lib/firmware/iwlwifi-8265*
nmcli device status

---
Bây giờ bạn nạp lại module driver iwlwifi để nó nhận firmware mới rồi kiểm tra xem giao diện Wi-Fi (wlan0 / wlp...) đã hiện lên chưa:

Bash
sudo modprobe -r iwlmvm iwlwifi
sudo modprobe iwlwifi
nmcli device status


Nếu nmcli device status đã hiện dòng wifi ở trạng thái disconnected (hoặc connected), bạn kết nối luôn vào mạng Gosu:

Bash
nmcli device wifi rescan
sudo nmcli device wifi connect "Gosu" password "123456789"
ip -br addr

---
firmware 8265-36:

Bash
sudo apt install -y zstd
sudo zstd -d /lib/firmware/iwlwifi-8265-36.ucode.zst -o /lib/firmware/iwlwifi-8265-36.ucode
Xác nhận: Chạy ls -lh /lib/firmware/iwlwifi-8265-36.ucode thấy file không còn đuôi .zst (dung lượng khoảng ~1MB).

Nạp lại driver iwlwifi và kiểm tra giao diện mạng:

Bash
sudo modprobe -r iwlmvm iwlwifi
sudo modprobe iwlwifi
nmcli device status
Xác nhận: nmcli device status xuất hiện thêm một dòng có TYPE là wifi (ví dụ wlp1s0 hoặc wlan0).

Kết nối vào mạng Wi-Fi Gosu:

Bash
nmcli device wifi rescan
sudo nmcli device wifi connect "Gosu" password "123456789"
ip -br addr
Xác nhận: Dòng giao diện Wi-Fi chuyển sang UP và được cấp địa chỉ IPv4 dạng 192.168.1.x/24.

---
trực tiếp từ file gốc ra /lib/firmware/iwlwifi-8265-36.ucode:

Bash
sudo zstd -d /lib/firmware/intel/iwlwifi/iwlwifi-8265-36.ucode.zst -o /lib/firmware/iwlwifi-8265-36.ucode
ls -lh /lib/firmware/iwlwifi-8265-36.ucode
Xác nhận: Lệnh ls -lh hiển thị file /lib/firmware/iwlwifi-8265-36.ucode có dung lượng khoảng ~1MB và không còn dòng cảnh báo ignoring.

Nạp lại driver iwlwifi và kiểm tra thiết bị mạng:

Bash
sudo modprobe -r iwlmvm iwlwifi
sudo modprobe iwlwifi
nmcli device status
Xác nhận: nmcli device status xuất hiện thêm dòng TYPE là wifi (ví dụ wlp1s0 hoặc wlan0) ở trạng thái disconnected.

Quét và kết nối vào Wi-Fi Gosu:

Bash
nmcli device wifi rescan
sudo nmcli device wifi connect "Gosu" password "123456789"
ip -br addr

# --- check
Xong rồi nhé! Card Wi-Fi Intel 8265 (wlp1s0) đã nhận firmware và kết nối thành công vào mạng Gosu với IP 192.168.1.11.

(Dòng báo lỗi not authorized ở lệnh rescan chỉ là do thiếu sudo, không ảnh hưởng gì vì lệnh sudo nmcli ... connect ngay sau đó đã kích hoạt xong).

Vì file /lib/firmware/iwlwifi-8265-36.ucode đã nằm cố định trong hệ thống, từ sau mỗi lần khởi động lại mạch sẽ tự nhận Wi-Fi luôn. Bạn có thể kiểm tra nhanh 2 bước sau để yên tâm rút dây mạng LAN:

Kiểm tra ra internet qua riêng cổng Wi-Fi (wlp1s0):

Bash
ping -I wlp1s0 -c 3 8.8.8.8
Xác nhận: Thấy 3 gói tin phản hồi (0% packet loss).

Rút dây mạng LAN và SSH lại bằng Wi-Fi (từ PowerShell trên Windows):

PowerShell
ssh orangepi@192.168.1.11

# --- check song no anten
iw dev wlp1s0 link

Mức sóng (signal: -69 dBm): Đang ở ngưỡng trung bình yếu — để gần router thì vẫn chạy được nhưng mang ra xa hoặc qua 1 bức tường là rất dễ rớt gói.

Tốc độ (rx: 52.0 MBit/s / tx: 86.7 MBit/s ở 2.4GHz): Đang bị giới hạn thấp do thiếu anten thu phát.

# --- check + anten
Bây giờ bạn tiến hành tắt máy, gắn cặp anten kia vào rồi đo lại để so sánh:

Chạy sudo shutdown -h now và rút hẳn dây nguồn Type-C khỏi Orange Pi 6.Xác nhận: Toàn bộ đèn trên bo mạch tắt hẳn.

Ướm thử đầu dây vào 2 chân MAIN (2) và AUX (1) trên card Intel 8265NGW; nếu vừa khít cỡ IPEX4 thì đặt thẳng góc từ trên xuống và bấm nhẹ vào khớp.Xác nhận: Đầu dây nằm phẳng sát mặt card, không bị lỏng hay tuột khi xoay nhẹ.

Cắm nguồn bật lại, SSH vào mạch và chạy lại lệnh iw dev wlp1s0 link.Xác nhận: Nếu anten khớp và hoạt động tốt, chỉ số signal sẽ nhảy lên khoảng -40 dBm đến -55 dBm và tx/rx bitrate tăng lên trên 130 MBit/s (ở băng tần 2.4GHz).

- ping lai
ping 192.168.1.11

ping orangepi6.local

- ssh lai ip
ssh orangepi@orangepi6.local

- check lai ip v4
ip -br addr
iw dev wlp1s0 link

---
Độ mạnh sóng (signal): Tăng từ -69 dBm lên -31 dBm (mạnh gấp hàng nghìn lần về công suất thu).

Tốc độ kết nối (rx/tx bitrate): Tăng từ 52 / 86.7 MBit/s lên 144.4 MBit/s (MCS 15) — chạm mức tối đa của chuẩn 2x2 MIMO trên băng tần 2.4GHz (20MHz), chứng tỏ cả 2 chân anten MAIN và AUX đều ăn tiếp xúc rất tốt.

Trạng thái mạng: Đang chạy hoàn toàn không dây (enp49s0 đã DOWN, giữ nguyên IP 192.168.1.11). Lúc nãy ping bị rớt chỉ là do mạch vừa khởi động xong chưa kịp kết nối vào router.

# --- ssh lai ip v4
ssh root@192.168.1.11


