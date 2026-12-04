import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Camera settings
CAMERA_DEVICE_ID = 3
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720
CAMERA_FPS = 30

# Reuse NPU .cix models already deployed in proj2 (or local models/ if present)
_LOCAL_MODELS = os.path.join(BASE_DIR, "models")
_SHARED_NPU_MODELS = "/root/opi6_vision/proj2_npu_yolo/models"


def _resolve_model(filename: str) -> str:
    local = os.path.join(_LOCAL_MODELS, filename)
    if os.path.exists(local):
        return local
    return os.path.join(_SHARED_NPU_MODELS, filename)


CIX_DETECT_MODEL = _resolve_model("yolov8n.cix")
CIX_POSE_MODEL = _resolve_model("yolov8s-pose.cix")

# NPU defaults
DEFAULT_NPU_MODE = "DUAL"  # DUAL | POSE | DETECT | OFF
DEFAULT_CONF_THRES = 0.45
DEFAULT_IOU_THRES = 0.45
INPUT_SIZE = 640
JPEG_QUALITY = 80

# GPU Mali-G720 Vulkan VLM (llama-server-vulkan)
LLAMA_SERVER_BIN = "/usr/share/cix/bin/llama-server-vulkan"
VLM_MODEL_DIR = "/root/opi6_vision/vlm_models"
VLM_MODEL_PATH = os.path.join(VLM_MODEL_DIR, "Qwen2-VL-2B-Instruct-Q4_K_M.gguf")
VLM_MMPROJ_PATH = os.path.join(VLM_MODEL_DIR, "mmproj-Qwen2-VL-2B-Instruct-Q8_0.gguf")
VLM_HOST = "127.0.0.1"
VLM_PORT = 8081
VLM_CTX_SIZE = 1024
VLM_GPU_LAYERS = 99
VLM_IMAGE_MAX_W = 448
VLM_AUTO_COOLDOWN_SEC = 15.0
