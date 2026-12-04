import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

import config
from core.camera import USBCamera
from core.metrics import get_system_metrics
from core.pipeline import VisionPipeline
from ai.manager import NPUSentryManager
from ai.vlm_gpu import GPUVLMClient

cam = None
npu_manager = None
vlm_client = None
pipeline = None


class AskRequest(BaseModel):
    prompt: str = "Mô tả ngắn gọn những gì bạn thấy trong ảnh bằng tiếng Việt."


@asynccontextmanager
async def lifespan(app: FastAPI):
    global cam, npu_manager, vlm_client, pipeline
    cam = USBCamera(
        device_id=config.CAMERA_DEVICE_ID,
        width=config.CAMERA_WIDTH,
        height=config.CAMERA_HEIGHT,
        fps=config.CAMERA_FPS,
    ).start()
    npu_manager = NPUSentryManager(
        cix_detect_path=config.CIX_DETECT_MODEL,
        cix_pose_path=config.CIX_POSE_MODEL,
        conf_thres=config.DEFAULT_CONF_THRES,
        iou_thres=config.DEFAULT_IOU_THRES,
        input_size=config.INPUT_SIZE,
        mode=config.DEFAULT_NPU_MODE,
    )
    vlm_client = GPUVLMClient(
        server_bin=config.LLAMA_SERVER_BIN,
        model_path=config.VLM_MODEL_PATH,
        mmproj_path=config.VLM_MMPROJ_PATH,
        host=config.VLM_HOST,
        port=config.VLM_PORT,
        ctx_size=config.VLM_CTX_SIZE,
        gpu_layers=config.VLM_GPU_LAYERS,
        image_max_w=config.VLM_IMAGE_MAX_W,
    )
    vlm_client.start_server()
    pipeline = VisionPipeline(
        cam,
        npu_manager,
        vlm_client,
        jpeg_quality=config.JPEG_QUALITY,
        auto_cooldown=config.VLM_AUTO_COOLDOWN_SEC,
    ).start()
    yield
    if pipeline:
        pipeline.stop()
    if cam:
        cam.stop()
    if npu_manager:
        npu_manager.close()
    if vlm_client:
        vlm_client.stop_server()


app = FastAPI(lifespan=lifespan)


@app.get("/")
def index():
    return FileResponse(os.path.join(config.BASE_DIR, "web", "index.html"))


@app.get("/video_feed")
def video_feed():
    return StreamingResponse(
        pipeline.mjpeg_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/mode/{mode}")
def set_mode(mode: str):
    if mode.upper() not in NPUSentryManager.SUPPORTED_MODES:
        return {"error": f"Invalid mode. Supported: {NPUSentryManager.SUPPORTED_MODES}"}
    npu_manager.load_mode(mode.upper())
    return {"mode": npu_manager.mode}


@app.post("/conf/{val}")
def set_conf(val: float):
    if npu_manager:
        npu_manager.set_conf(val)
        return {"conf_thres": npu_manager.conf_thres}
    return {"error": "Not ready"}


@app.post("/vlm/ask")
def vlm_ask(req: AskRequest):
    frame = pipeline.get_latest_raw_frame()
    if frame is None:
        return {"error": "Chua co khung hinh tu camera."}
    return vlm_client.ask(frame, req.prompt.strip(), source="manual")


@app.post("/vlm/auto/{enabled}")
def vlm_auto(enabled: int):
    vlm_client.auto_watch = bool(enabled)
    return {"auto_watch": vlm_client.auto_watch}


@app.get("/vlm/history")
def vlm_history():
    return {"items": list(vlm_client.history)}


@app.get("/stats")
def stats():
    return {
        **(npu_manager.get_metrics() if npu_manager else {}),
        **(vlm_client.get_stats() if vlm_client else {}),
        **(pipeline.get_stats() if pipeline else {}),
        **get_system_metrics(),
    }
