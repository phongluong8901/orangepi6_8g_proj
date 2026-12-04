import time
import psutil
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from camera import USBCamera

cam = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global cam
    cam = USBCamera(device_id=3, width=1280, height=720, fps=30).start()
    yield
    if cam:
        cam.stop()


app = FastAPI(lifespan=lifespan)


def get_cpu_temp():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
            return round(int(f.read().strip()) / 1000.0, 1)
    except Exception:
        return 0.0


def mjpeg_generator():
    while True:
        jpeg_bytes = cam.get_jpeg(quality=80)
        if jpeg_bytes is None:
            time.sleep(0.01)
            continue
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + jpeg_bytes + b"\r\n"
        )
        time.sleep(0.01)


@app.get("/video_feed")
def video_feed():
    return StreamingResponse(
        mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )


@app.get("/stats")
def stats():
    mem = psutil.virtual_memory()
    return {
        "fps": cam.actual_fps if cam else 0.0,
        "resolution": f"{cam.width}x{cam.height}" if cam else "N/A",
        "cpu_percent": psutil.cpu_percent(interval=None),
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "temp_c": get_cpu_temp()
    }


@app.get("/", response_class=HTMLResponse)
def index():
    return """
    <!DOCTYPE html>
    <html lang="vi">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Orange Pi 6 - Camera Monitor</title>
        <style>
            body { margin: 0; background: #111318; color: #e5e7eb; font-family: system-ui, sans-serif; display: flex; flex-direction: column; align-items: center; padding: 20px; }
            .header { width: 100%; max-width: 1000px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
            h2 { margin: 0; font-size: 1.25rem; font-weight: 600; }
            .stats { display: flex; gap: 16px; font-size: 0.9rem; background: #1c2029; padding: 10px 16px; border-radius: 8px; border: 1px solid #2d3340; }
            .stat-item span { color: #60a5fa; font-weight: 600; }
            .video-box { width: 100%; max-width: 1000px; background: #000; border-radius: 10px; overflow: hidden; border: 1px solid #2d3340; }
            img { width: 100%; display: block; }
        </style>
    </head>
    <body>
        <div class="header">
            <h2>Orange Pi 6 - Live Camera (/dev/video3)</h2>
            <div class="stats">
                <div class="stat-item">FPS: <span id="fps">--</span></div>
                <div class="stat-item">Res: <span id="res">--</span></div>
                <div class="stat-item">CPU: <span id="cpu">--</span>%</div>
                <div class="stat-item">RAM: <span id="ram">--</span> GB</div>
                <div class="stat-item">Temp: <span id="temp">--</span> C</div>
            </div>
        </div>
        <div class="video-box">
            <img src="/video_feed" alt="Live Stream">
        </div>
        <script>
            async function updateStats() {
                try {
                    const res = await fetch('/stats');
                    const d = await res.json();
                    document.getElementById('fps').textContent = d.fps;
                    document.getElementById('res').textContent = d.resolution;
                    document.getElementById('cpu').textContent = d.cpu_percent;
                    document.getElementById('ram').textContent = d.ram_used_gb + '/' + d.ram_total_gb;
                    document.getElementById('temp').textContent = d.temp_c;
                } catch (e) {}
            }
            setInterval(updateStats, 1000);
            updateStats();
        </script>
    </body>
    </html>
    """