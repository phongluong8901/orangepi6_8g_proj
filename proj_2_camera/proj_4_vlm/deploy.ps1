param(
    [string]$HostName = "root@192.168.1.11",
    [string]$RemoteDir = "/root/opi6_vision/proj4_vlm",
    [string]$VenvPath = "/root/opi6_vision/proj2_npu_yolo/.venv",
    [switch]$DownloadVLM,
    [switch]$Run
)

Write-Host "Dang dong bo Proj 4 (Full Combo NPU + GPU Mali-G720 VLM) sang $HostName`:$RemoteDir ..." -ForegroundColor Cyan

ssh $HostName "mkdir -p $RemoteDir"
$tmpTar = "$env:TEMP\proj4_deploy.tar.gz"
tar --exclude=".venv" --exclude="__pycache__" --exclude=".git" --exclude="deploy.ps1" --exclude="*.md" -czf $tmpTar .
if ($LASTEXITCODE -eq 0) {
    scp $tmpTar "${HostName}:${RemoteDir}/proj4_deploy.tar.gz"
}
if ($LASTEXITCODE -eq 0) {
    ssh $HostName "cd $RemoteDir && tar -xzf proj4_deploy.tar.gz && rm -f proj4_deploy.tar.gz && sed -i 's/\r$//' download_vlm.sh && chmod +x download_vlm.sh"
}
$deployExit = $LASTEXITCODE
Remove-Item $tmpTar -ErrorAction SilentlyContinue

if ($deployExit -ne 0) {
    Write-Host "Deploy loi!" -ForegroundColor Red
    exit 1
}
Write-Host "Deploy thanh cong!" -ForegroundColor Green

if ($DownloadVLM) {
    Write-Host "Dang tai model Qwen2-VL-2B-Instruct GGUF truc tiep tren Orange Pi 6 (~1.7 GB)..." -ForegroundColor Magenta
    ssh -t $HostName "bash $RemoteDir/download_vlm.sh"
}

if ($Run) {
    Write-Host "Dang khoi dong Proj 4 (NPU + GPU Mali-G720 VLM) tai http://192.168.1.11:8000 ..." -ForegroundColor Yellow
    ssh -t $HostName "cd $RemoteDir && export LD_LIBRARY_PATH=/usr/share/cix/lib:`$LD_LIBRARY_PATH && source $VenvPath/bin/activate && uvicorn app:app --host 0.0.0.0 --port 8000"
}
