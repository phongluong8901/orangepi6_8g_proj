param(
    [string]$HostName = "orangepi@orangepi6.local",
    [string]$RemoteDir = "~/opi6_vision/proj1_cam_monitor",
    [switch]$Setup,
    [switch]$Run
)

Write-Host "Dang dong bo code sang $HostName`:$RemoteDir ..." -ForegroundColor Cyan

ssh $HostName "mkdir -p $RemoteDir"
tar --exclude=".venv" --exclude="__pycache__" --exclude=".git" --exclude="deploy.ps1" -cf - . | ssh $HostName "tar -xf - -C $RemoteDir"

if ($LASTEXITCODE -ne 0) {
    Write-Host "Deploy loi!" -ForegroundColor Red
    exit 1
}
Write-Host "Deploy thanh cong!" -ForegroundColor Green

if ($Setup) {
    Write-Host "Dang tao .venv va cai thu vien tren Orange Pi 6..." -ForegroundColor Magenta
    ssh -t $HostName "cd $RemoteDir && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Cai thu vien loi!" -ForegroundColor Red
        exit 1
    }
}

if ($Run) {
    Write-Host "Dang khoi dong FastAPI server tai http://orangepi6.local:8000 ..." -ForegroundColor Yellow
    ssh -t $HostName "cd $RemoteDir && source .venv/bin/activate && uvicorn app:app --host 0.0.0.0 --port 8000"
}