import os
import time
import threading
from collections import deque

from ai.preprocess import preprocess_letterbox, preprocess_resize_bgr
from ai.yolo_detect import YOLODetectPostprocessor
from ai.yolo_pose import YOLOPosePostprocessor


class NPUSentryManager:
    """Lightweight NPU (.cix via libnoe) sentry running alongside Mali-G720 GPU VLM."""

    SUPPORTED_MODES = ("DUAL", "POSE", "DETECT", "OFF")

    def __init__(
        self,
        cix_detect_path: str,
        cix_pose_path: str,
        conf_thres: float = 0.45,
        iou_thres: float = 0.45,
        input_size: int = 640,
        mode: str = "DUAL",
    ):
        self.cix_detect_path = cix_detect_path
        self.cix_pose_path = cix_pose_path
        self.conf_thres = conf_thres
        self.iou_thres = iou_thres
        self.input_size = input_size

        self.lock = threading.Lock()
        self.det_post = YOLODetectPostprocessor(input_size=input_size)
        self.pose_post = YOLOPosePostprocessor()

        self.mode = mode
        self.det_engine = None
        self.pose_engine = None
        self.active_providers = []
        self.model_name = "OFF"
        self.model_size_mb = 0.0
        self.load_ms = 0.0
        self.infer_ms = 0.0
        self.infer_history = deque(maxlen=60)
        self.det_count = 0
        self.detections_summary = []

        self.load_mode(mode)

    def _release_engines(self):
        for attr in ("pose_engine", "det_engine"):
            eng = getattr(self, attr, None)
            if eng is not None and not eng._owns_context:
                try:
                    eng.clean()
                except Exception:
                    pass
                setattr(self, attr, None)
        for attr in ("pose_engine", "det_engine"):
            eng = getattr(self, attr, None)
            if eng is not None:
                try:
                    eng.clean()
                except Exception:
                    pass
                setattr(self, attr, None)

    def close(self):
        with self.lock:
            self._release_engines()

    def set_conf(self, val: float):
        self.conf_thres = max(0.05, min(0.95, float(val)))

    def load_mode(self, mode: str = "DUAL"):
        with self.lock:
            mode = mode.upper()
            self._release_engines()
            self.infer_history.clear()

            if mode == "OFF":
                self.mode = "OFF"
                self.model_name = "NPU OFF (Camera Only)"
                self.model_size_mb = 0.0
                self.active_providers = ["None"]
                self.load_ms = 0.0
                return

            t_load = time.perf_counter()
            try:
                from ai.noe_wrapper import EngineInfer

                if mode == "DUAL" and os.path.exists(self.cix_detect_path) and os.path.exists(self.cix_pose_path):
                    self.det_engine = EngineInfer(os.path.abspath(self.cix_detect_path))
                    self.pose_engine = EngineInfer(os.path.abspath(self.cix_pose_path), shared_npu=self.det_engine.npu)
                    self.model_name = "yolov8n + yolov8s-pose (.cix)"
                    self.model_size_mb = round(
                        (os.path.getsize(self.cix_detect_path) + os.path.getsize(self.cix_pose_path)) / (1024 * 1024), 2
                    )
                    self.active_providers = ["CIX_NOE Dual-AI NPU"]
                elif mode == "POSE" and os.path.exists(self.cix_pose_path):
                    self.pose_engine = EngineInfer(os.path.abspath(self.cix_pose_path))
                    self.model_name = os.path.basename(self.cix_pose_path)
                    self.model_size_mb = round(os.path.getsize(self.cix_pose_path) / (1024 * 1024), 2)
                    self.active_providers = ["CIX_NOE NPU (Pose)"]
                elif os.path.exists(self.cix_detect_path):
                    mode = "DETECT"
                    self.det_engine = EngineInfer(os.path.abspath(self.cix_detect_path))
                    self.model_name = os.path.basename(self.cix_detect_path)
                    self.model_size_mb = round(os.path.getsize(self.cix_detect_path) / (1024 * 1024), 2)
                    self.active_providers = ["CIX_NOE NPU (Detect)"]
                else:
                    raise FileNotFoundError("Khong tim thay file .cix")

                self.load_ms = round((time.perf_counter() - t_load) * 1000.0, 1)
                self.mode = mode
                print(f"[NPU] Active: {self.active_providers} ({self.load_ms} ms)")
            except Exception as e:
                print(f"[NPU] Loi nap NPU ({e}), chuyen sang OFF...")
                self._release_engines()
                self.mode = "OFF"
                self.model_name = "OFF (NPU error)"
                self.active_providers = ["None"]

    def process_frame(self, frame):
        det_raw = None
        pose_raw = None
        scale = dw = dh = 0
        orig_h, orig_w = frame.shape[:2]

        with self.lock:
            mode = self.mode
            if mode == "OFF":
                self.det_count = 0
                self.detections_summary = []
                self.infer_ms = 0.0
                return frame
            if mode == "DUAL" and self.det_engine and self.pose_engine:
                blob_det = preprocess_resize_bgr(frame, self.input_size)
                blob_pose, scale, dw, dh = preprocess_letterbox(frame, self.input_size)
                det_raw = self.det_engine.forward(blob_det)[0]
                pose_raw = self.pose_engine.forward(blob_pose)[0]
                infer_val = (self.det_engine._dur_time + self.pose_engine._dur_time) * 1000.0
            elif mode == "POSE" and self.pose_engine:
                blob_pose, scale, dw, dh = preprocess_letterbox(frame, self.input_size)
                pose_raw = self.pose_engine.forward(blob_pose)[0]
                infer_val = self.pose_engine._dur_time * 1000.0
            elif mode == "DETECT" and self.det_engine:
                blob_det = preprocess_resize_bgr(frame, self.input_size)
                det_raw = self.det_engine.forward(blob_det)[0]
                infer_val = self.det_engine._dur_time * 1000.0
            else:
                return frame

            self.infer_ms = round(infer_val, 1)
            self.infer_history.append(infer_val)

        summary = []
        if det_raw is not None:
            dets = self.det_post.decode_noe(det_raw, orig_w, orig_h, self.conf_thres, self.iou_thres)
            summary.extend(self.det_post.draw(frame, dets))
        if pose_raw is not None:
            poses = self.pose_post.decode_noe(pose_raw, scale, dw, dh, orig_w, orig_h, self.conf_thres, self.iou_thres)
            summary.extend(self.pose_post.draw(frame, poses, draw_box=(mode == "POSE")))

        self.det_count = len(summary)
        self.detections_summary = summary
        return frame

    def get_metrics(self) -> dict:
        hist = list(self.infer_history)
        avg_ms = round(sum(hist) / len(hist), 1) if hist else 0.0
        return {
            "mode": self.mode,
            "providers": self.active_providers,
            "model_name": self.model_name,
            "model_size_mb": self.model_size_mb,
            "load_ms": self.load_ms,
            "conf_thres": round(self.conf_thres, 2),
            "infer_ms": self.infer_ms,
            "infer_avg_ms": avg_ms,
            "det_count": self.det_count,
            "detections": self.detections_summary,
        }
