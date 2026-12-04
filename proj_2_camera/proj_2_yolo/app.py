import os
import glob
import cv2
import time
import psutil
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from camera import USBCamera
from detector import YOLODetector

cam = None
detector = None
ai_fps = 0.0
encode_ms = 0.0
frame_kb = 0.0
total_frames = 0


@asynccontextmanager
async def lifespan(app: FastAPI):
    global cam, detector
    cam = USBCamera(device_id=3, width=1280, height=720, fps=30).start()
    detector = YOLODetector(model_path="models/yolov8n_int8.onnx", mode="NPU")
    yield
    if cam:
        cam.stop()


app = FastAPI(lifespan=lifespan)


def read_text(path: str):
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except Exception:
        return None


def get_thermals():
    zones = {}
    for z in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        t_raw = read_text(os.path.join(z, "temp"))
        if t_raw is None:
            continue
        try:
            temp_c = round(int(t_raw) / 1000.0, 1)
        except ValueError:
            continue
        ztype = read_text(os.path.join(z, "type")) or os.path.basename(z)
        zones[ztype] = temp_c
    return zones


def get_npu_hw_info():
    info = {}
    pm_status = read_text("/sys/devices/platform/CIXH4000:00/power/runtime_status")
    pm_ctrl = read_text("/sys/devices/platform/CIXH4000:00/power/control")
    if pm_status:
        info["power_status"] = pm_status
    if pm_ctrl:
        info["power_control"] = pm_ctrl

    for d in sorted(glob.glob("/sys/class/devfreq/*")):
        name = os.path.basename(d)
        cur = read_text(os.path.join(d, "cur_freq"))
        if cur and cur.isdigit():
            mhz = round(int(cur) / 1_000_000.0, 0)
            info[name] = f"{int(mhz)} MHz"
    return info


def mjpeg_generator():
    global ai_fps, encode_ms, frame_kb, total_frames
    frame_count = 0
    start_time = time.time()

    while True:
        frame = cam.get_frame()
        if frame is None:
            time.sleep(0.01)
            continue

        annotated = detector.detect_and_draw(frame)
        t_enc = time.perf_counter()
        ret, jpeg = cv2.imencode('.jpg', annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        encode_ms = round((time.perf_counter() - t_enc) * 1000.0, 1)
        if not ret:
            continue

        jpg_bytes = jpeg.tobytes()
        frame_kb = round(len(jpg_bytes) / 1024.0, 1)
        frame_count += 1
        total_frames += 1
        elapsed = time.time() - start_time
        if elapsed >= 1.0:
            ai_fps = round(frame_count / elapsed, 1)
            frame_count = 0
            start_time = time.time()

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + jpg_bytes + b"\r\n"
        )


@app.get("/video_feed")
def video_feed():
    return StreamingResponse(
        mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )


@app.post("/mode/{mode}")
def set_mode(mode: str):
    if mode.upper() not in ("NPU", "CPU"):
        return {"error": "Invalid mode"}
    detector.load_model(mode.upper())
    return {"mode": detector.mode, "providers": detector.active_providers}


@app.post("/conf/{val}")
def set_conf(val: float):
    if detector:
        detector.set_conf(val)
        return {"conf_thres": detector.conf_thres}
    return {"error": "Detector not ready"}


@app.get("/stats")
def stats():
    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()
    per_cpu = psutil.cpu_percent(interval=None, percpu=True)
    cpu_total = round(sum(per_cpu) / len(per_cpu), 1) if per_cpu else psutil.cpu_percent(interval=None)
    freq = psutil.cpu_freq()
    try:
        load1, load5, load15 = [round(x, 2) for x in os.getloadavg()]
    except Exception:
        load1 = load5 = load15 = 0.0

    thermals = get_thermals()
    main_temp = next(iter(thermals.values()), 0.0)
    det_metrics = detector.get_metrics() if detector else {}

    return {
        **det_metrics,
        "ai_fps": ai_fps,
        "cam_fps": cam.actual_fps if cam else 0.0,
        "encode_ms": encode_ms,
        "frame_kb": frame_kb,
        "total_frames": total_frames,
        "cpu_percent": cpu_total,
        "cpu_per_core": [round(c, 0) for c in per_cpu],
        "cpu_freq_mhz": round(freq.current, 0) if freq else 0,
        "load_avg": [load1, load5, load15],
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "ram_percent": mem.percent,
        "swap_used_gb": round(swap.used / (1024**3), 2),
        "temp_c": main_temp,
        "thermals": thermals,
        "npu_hw": get_npu_hw_info(),
    }


@app.get("/", response_class=HTMLResponse)
def index():
    return """
    <!DOCTYPE html>
    <html lang="vi">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Orange Pi 6 - NPU YOLO Benchmark</title>
        <style>
            * { box-sizing: border-box; }
            body { margin: 0; background: #0d1017; color: #e5e7eb; font-family: system-ui, -apple-system, sans-serif; display: flex; flex-direction: column; align-items: center; padding: 16px; }
            .wrap { width: 100%; max-width: 1160px; display: flex; flex-direction: column; gap: 12px; }
            .top-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }
            h2 { margin: 0; font-size: 1.15rem; font-weight: 700; letter-spacing: 0.2px; }
            .controls { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
            button { background: #1a1f2c; color: #cbd5e1; border: 1px solid #334155; padding: 7px 14px; border-radius: 6px; cursor: pointer; font-weight: 600; font-size: 0.85rem; transition: 0.15s; }
            button:hover { border-color: #60a5fa; }
            button.active { background: #2563eb; border-color: #3b82f6; color: #fff; }
            .conf-box { display: flex; align-items: center; gap: 6px; background: #1a1f2c; border: 1px solid #334155; padding: 5px 10px; border-radius: 6px; font-size: 0.82rem; }
            .conf-box input { width: 90px; accent-color: #3b82f6; }
            .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 10px; }
            .card { background: #151923; border: 1px solid #262d3d; border-radius: 8px; padding: 10px 14px; }
            .card-title { font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.8px; color: #94a3b8; margin-bottom: 8px; font-weight: 700; display: flex; justify-content: space-between; }
            .kv-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px 12px; font-size: 0.84rem; }
            .kv { display: flex; justify-content: space-between; border-bottom: 1px dashed #222938; padding-bottom: 3px; }
            .kv label { color: #94a3b8; }
            .kv span { color: #60a5fa; font-weight: 600; font-variant-numeric: tabular-nums; }
            .kv span.good { color: #34d399; }
            .kv span.warn { color: #fbbf24; }
            .cores { display: grid; grid-template-columns: repeat(6, 1fr); gap: 4px; margin-top: 8px; }
            .core { background: #0f131c; border: 1px solid #222938; border-radius: 4px; padding: 3px 4px; font-size: 0.7rem; text-align: center; }
            .core-bar { height: 4px; background: #1e293b; border-radius: 2px; overflow: hidden; margin-top: 2px; }
            .core-fill { height: 100%; background: #3b82f6; }
            .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; min-height: 26px; }
            .chip { background: #1e293b; border: 1px solid #334155; color: #e2e8f0; padding: 3px 8px; border-radius: 999px; font-size: 0.78rem; font-variant-numeric: tabular-nums; }
            .chip b { color: #60a5fa; }
            .chip.det { background: #172554; border-color: #2563eb; }
            .video-box { width: 100%; background: #000; border-radius: 10px; overflow: hidden; border: 1px solid #262d3d; }
            img { width: 100%; display: block; }
        </style>
    </head>
    <body>
        <div class="wrap">
            <div class="top-bar">
                <h2>Orange Pi 6 (CIX P1) — YOLOv8 NPU vs CPU Benchmark</h2>
                <div class="controls">
                    <div class="conf-box">
                        <span>Conf: <b id="conf-val">0.45</b></span>
                        <input id="conf-slider" type="range" min="0.10" max="0.90" step="0.05" value="0.45" oninput="updateConf(this.value)">
                    </div>
                    <button id="btn-npu" class="active" onclick="switchMode('NPU')">NPU (Zhouyi 28.8 TOPS)</button>
                    <button id="btn-cpu" onclick="switchMode('CPU')">CPU (12-Core)</button>
                </div>
            </div>

            <div class="grid">
                <div class="card">
                    <div class="card-title"><span>AI Inference &amp; Pipeline</span><span id="provider-badge">--</span></div>
                    <div class="kv-grid">
                        <div class="kv"><label>Mode</label><span id="mode" class="good">--</span></div>
                        <div class="kv"><label>Model</label><span id="model">--</span></div>
                        <div class="kv"><label>Stream AI FPS</label><span id="aifps" class="good">--</span></div>
                        <div class="kv"><label>Cam FPS</label><span id="camfps">--</span></div>
                        <div class="kv"><label>Max AI FPS (1000/avg)</label><span id="theofps" class="good">--</span></div>
                        <div class="kv"><label>Model Load</label><span id="loadms">--</span></div>
                        <div class="kv"><label>Infer (cur / avg)</label><span id="infer">--</span></div>
                        <div class="kv"><label>Infer (min / max)</label><span id="infer-mm">--</span></div>
                        <div class="kv"><label>Pre / Post ms</label><span id="prepost">--</span></div>
                        <div class="kv"><label>Total AI / JPEG ms</label><span id="totenc">--</span></div>
                        <div class="kv"><label>Input Shape</label><span id="shape">--</span></div>
                        <div class="kv"><label>Frame / Total</label><span id="frameinfo">--</span></div>
                    </div>
                </div>

                <div class="card">
                    <div class="card-title"><span>System, CPU &amp; NPU Hardware</span><span id="loadavg">--</span></div>
                    <div class="kv-grid">
                        <div class="kv"><label>CPU Total</label><span id="cpu">--</span></div>
                        <div class="kv"><label>CPU Freq</label><span id="cpufreq">--</span></div>
                        <div class="kv"><label>RAM</label><span id="ram">--</span></div>
                        <div class="kv"><label>Swap</label><span id="swap">--</span></div>
                    </div>
                    <div class="cores" id="cores"></div>
                    <div class="chips" id="npuhw" style="margin-top:8px;"></div>
                </div>
            </div>

            <div class="grid">
                <div class="card">
                    <div class="card-title"><span>Live Detections (<span id="objs">0</span>)</span><span>Label • Conf • BBox</span></div>
                    <div class="chips" id="det-list"><span class="chip">Chưa phát hiện vật thể</span></div>
                </div>
                <div class="card">
                    <div class="card-title"><span>Thermal Zones (°C)</span><span id="temp-main">--</span></div>
                    <div class="chips" id="thermals"></div>
                </div>
            </div>

            <div class="video-box">
                <img src="/video_feed" alt="YOLO Stream">
            </div>
        </div>

        <script>
            async function switchMode(m) {
                document.getElementById('mode').textContent = 'Loading...';
                await fetch('/mode/' + m, { method: 'POST' });
                updateStats();
            }
            let confTimer = null;
            function updateConf(v) {
                document.getElementById('conf-val').textContent = parseFloat(v).toFixed(2);
                clearTimeout(confTimer);
                confTimer = setTimeout(() => fetch('/conf/' + v, { method: 'POST' }), 120);
            }
            async function updateStats() {
                try {
                    const res = await fetch('/stats');
                    const d = await res.json();
                    document.getElementById('mode').textContent = d.mode;
                    document.getElementById('provider-badge').textContent = (d.providers || []).join(' → ');
                    document.getElementById('model').textContent = `${d.model_name} (${d.model_size_mb} MB)`;
                    document.getElementById('aifps').textContent = d.ai_fps;
                    document.getElementById('camfps').textContent = d.cam_fps;
                    document.getElementById('theofps').textContent = d.theo_fps;
                    document.getElementById('loadms').textContent = `${d.load_ms} ms`;
                    document.getElementById('infer').textContent = `${d.infer_ms} / ${d.infer_avg_ms} ms`;
                    document.getElementById('infer-mm').textContent = `${d.infer_min_ms} / ${d.infer_max_ms} ms`;
                    document.getElementById('prepost').textContent = `${d.pre_ms} / ${d.post_ms} ms`;
                    document.getElementById('totenc').textContent = `${d.total_ai_ms} / ${d.encode_ms} ms`;
                    document.getElementById('shape').textContent = (d.input_shape || []).join('×');
                    document.getElementById('frameinfo').textContent = `${d.frame_kb} KB • #${d.total_frames}`;

                    document.getElementById('cpu').textContent = `${d.cpu_percent}%`;
                    document.getElementById('cpufreq').textContent = d.cpu_freq_mhz ? `${d.cpu_freq_mhz} MHz` : 'N/A';
                    document.getElementById('ram').textContent = `${d.ram_used_gb}/${d.ram_total_gb} GB (${d.ram_percent}%)`;
                    document.getElementById('swap').textContent = `${d.swap_used_gb} GB`;
                    document.getElementById('loadavg').textContent = `Load: ${(d.load_avg || []).join(' / ')}`;
                    document.getElementById('temp-main').textContent = `${d.temp_c} °C`;

                    document.getElementById('btn-npu').className = d.mode === 'NPU' ? 'active' : '';
                    document.getElementById('btn-cpu').className = d.mode === 'CPU' ? 'active' : '';

                    const coresEl = document.getElementById('cores');
                    coresEl.innerHTML = (d.cpu_per_core || []).map((v, i) =>
                        `<div class="core">C${i}: ${v}%<div class="core-bar"><div class="core-fill" style="width:${Math.min(100, v)}%;background:${v > 80 ? '#ef4444' : v > 50 ? '#f59e0b' : '#3b82f6'}"></div></div></div>`
                    ).join('');

                    const npuEl = document.getElementById('npuhw');
                    const npuEntries = Object.entries(d.npu_hw || {});
                    npuEl.innerHTML = npuEntries.map(([k, v]) => `<span class="chip">${k}: <b>${v}</b></span>`).join('');

                    const thEl = document.getElementById('thermals');
                    const thEntries = Object.entries(d.thermals || {});
                    thEl.innerHTML = thEntries.map(([k, v]) => `<span class="chip">${k}: <b>${v}°C</b></span>`).join('');

                    document.getElementById('objs').textContent = d.det_count;
                    const detEl = document.getElementById('det-list');
                    const dets = d.detections || [];
                    detEl.innerHTML = dets.length
                        ? dets.map(o => `<span class="chip det"><b>${o.label}</b> ${o.conf}% [${o.box.join(',')}]</span>`).join('')
                        : '<span class="chip">Chưa phát hiện vật thể</span>';
                } catch (e) {}
            }
            setInterval(updateStats, 800);
            updateStats();
        </script>
    </body>
    </html>
    """
