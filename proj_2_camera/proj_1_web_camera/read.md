# --- mo quyen root laptop cho .ps1
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force


# --- Cách chạy trên PowerShell (tại thư mục proj1_cam_monitor)
Lần đầu tiên (đẩy code + tự tạo .venv + cài thư viện + chạy server):

PowerShell
.\deploy.ps1 -Setup -Run
Các lần sửa code sau (chỉ đẩy code + chạy lại server):

PowerShell
.\deploy.ps1 -Run