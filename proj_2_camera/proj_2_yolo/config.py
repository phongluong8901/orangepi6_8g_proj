import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Camera settings
CAMERA_DEVICE_ID = 3
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720
CAMERA_FPS = 30

# Model paths
MODELS_DIR = os.path.join(BASE_DIR, "models")
ONNX_DETECT_MODEL = os.path.join(MODELS_DIR, "yolov8n_int8.onnx")
CIX_DETECT_MODEL = os.path.join(MODELS_DIR, "yolov8n.cix")
CIX_POSE_MODEL = os.path.join(MODELS_DIR, "yolov8s-pose.cix")

# Default inference settings
DEFAULT_MODE = "DUAL"  # DUAL | POSE | NOE | CPU
DEFAULT_CONF_THRES = 0.45
DEFAULT_IOU_THRES = 0.45
INPUT_SIZE = 640
JPEG_QUALITY = 80
