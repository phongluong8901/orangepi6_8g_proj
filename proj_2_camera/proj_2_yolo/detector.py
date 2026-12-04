import os
import cv2
import time
import threading
from collections import deque
import numpy as np
import onnxruntime as ort

try:
    from ZhouyiOperators import operators  # noqa: F401
except ImportError:
    pass

COCO_CLASSES = [
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "traffic light",
    "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
    "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove", "skateboard", "surfboard",
    "tennis racket", "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
    "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone",
    "microwave", "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase", "scissors", "teddy bear",
    "hair drier", "toothbrush"
]


class YOLODetector:
    def __init__(self, model_path="models/yolov8n_int8.onnx", conf_thres=0.45, iou_thres=0.45, mode="NPU"):
        self.model_path = model_path
        self.conf_thres = conf_thres
        self.iou_thres = iou_thres
        self.input_size = 640
        self.lock = threading.Lock()

        self.mode = mode
        self.session = None
        self.input_name = None
        self.input_shape = []
        self.active_providers = []
        self.model_size_mb = round(os.path.getsize(model_path) / (1024 * 1024), 2) if os.path.exists(model_path) else 0.0
        self.load_ms = 0.0
        self.pre_ms = 0.0
        self.infer_ms = 0.0
        self.post_ms = 0.0
        self.total_ai_ms = 0.0
        self.infer_history = deque(maxlen=60)
        self.det_count = 0
        self.detections_summary = []

        self.load_model(mode)

    def set_conf(self, val: float):
        self.conf_thres = max(0.05, min(0.95, float(val)))

    def get_metrics(self):
        hist = list(self.infer_history)
        if hist:
            avg_ms = round(sum(hist) / len(hist), 1)
            min_ms = round(min(hist), 1)
            max_ms = round(max(hist), 1)
            theo_fps = round(1000.0 / avg_ms, 1) if avg_ms > 0 else 0.0
        else:
            avg_ms = min_ms = max_ms = theo_fps = 0.0
        return {
            "mode": self.mode,
            "providers": self.active_providers,
            "model_name": os.path.basename(self.model_path),
            "model_size_mb": self.model_size_mb,
            "input_shape": self.input_shape,
            "load_ms": self.load_ms,
            "conf_thres": round(self.conf_thres, 2),
            "pre_ms": self.pre_ms,
            "infer_ms": self.infer_ms,
            "infer_avg_ms": avg_ms,
            "infer_min_ms": min_ms,
            "infer_max_ms": max_ms,
            "post_ms": self.post_ms,
            "total_ai_ms": self.total_ai_ms,
            "theo_fps": theo_fps,
            "det_count": self.det_count,
            "detections": self.detections_summary,
        }

    def load_model(self, mode="NPU"):
        with self.lock:
            mode = mode.upper()
            if mode == "NPU":
                providers = ["ZhouyiExecutionProvider", "CPUExecutionProvider"]
            else:
                providers = ["CPUExecutionProvider"]

            sess_options = ort.SessionOptions()
            sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

            print(f"[YOLO] Dang nap model ({self.model_path}) che do {mode}...")
            t_load = time.perf_counter()
            try:
                self.session = ort.InferenceSession(self.model_path, sess_options=sess_options, providers=providers)
            except Exception as e:
                if mode == "NPU":
                    print(f"[YOLO] NPU khoi tao loi ({e}), tu dong chuyen ve CPU...")
                    mode = "CPU"
                    self.session = ort.InferenceSession(self.model_path, sess_options=sess_options, providers=["CPUExecutionProvider"])
                else:
                    raise
            self.load_ms = round((time.perf_counter() - t_load) * 1000.0, 1)
            inp0 = self.session.get_inputs()[0]
            self.input_name = inp0.name
            self.input_shape = list(inp0.shape)
            self.active_providers = self.session.get_providers()
            self.mode = mode
            self.infer_history.clear()
            print(f"[YOLO] Active providers: {self.active_providers} ({self.load_ms} ms)")

    def _preprocess(self, frame):
        h, w = frame.shape[:2]
        scale = min(self.input_size / w, self.input_size / h)
        nw, nh = int(w * scale), int(h * scale)

        resized = cv2.resize(frame, (nw, nh))
        canvas = np.full((self.input_size, self.input_size, 3), 114, dtype=np.uint8)
        dw, dh = (self.input_size - nw) // 2, (self.input_size - nh) // 2
        canvas[dh:dh + nh, dw:dw + nw] = resized

        blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))[np.newaxis, ...]
        return blob, scale, dw, dh

    def _postprocess(self, outputs, scale, dw, dh, orig_w, orig_h):
        if len(outputs) == 2:
            # Split outputs: boxes [1, 4, 8400], scores [1, 80, 8400]
            raw_boxes = np.squeeze(outputs[0]).T   # [8400, 4]
            raw_scores = np.squeeze(outputs[1]).T  # [8400, 80]
            preds = np.concatenate([raw_boxes, raw_scores], axis=1)
        else:
            preds = np.squeeze(outputs[0]).T  # [8400, 84]
        scores = np.max(preds[:, 4:], axis=1)
        mask = scores > self.conf_thres
        preds = preds[mask]
        scores = scores[mask]

        if len(preds) == 0:
            return []

        class_ids = np.argmax(preds[:, 4:], axis=1)
        boxes = preds[:, :4].copy()

        # cx, cy, w, h -> x1, y1, w, h (cho NMSBoxes)
        boxes[:, 0] = (boxes[:, 0] - boxes[:, 2] / 2 - dw) / scale
        boxes[:, 1] = (boxes[:, 1] - boxes[:, 3] / 2 - dh) / scale
        boxes[:, 2] = boxes[:, 2] / scale
        boxes[:, 3] = boxes[:, 3] / scale

        indices = cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), self.conf_thres, self.iou_thres)
        results = []
        if len(indices) > 0:
            for i in indices.flatten():
                x, y, w, h = boxes[i]
                x1 = max(0, int(x))
                y1 = max(0, int(y))
                x2 = min(orig_w, int(x + w))
                y2 = min(orig_h, int(y + h))
                results.append((x1, y1, x2, y2, float(scores[i]), int(class_ids[i])))
        return results

    def detect_and_draw(self, frame):
        t_start = time.perf_counter()
        orig_h, orig_w = frame.shape[:2]
        blob, scale, dw, dh = self._preprocess(frame)
        t_pre = time.perf_counter()
        self.pre_ms = round((t_pre - t_start) * 1000.0, 1)

        with self.lock:
            t0 = time.perf_counter()
            outputs = self.session.run(None, {self.input_name: blob})
            infer_val = (time.perf_counter() - t0) * 1000.0
            self.infer_ms = round(infer_val, 1)
            self.infer_history.append(infer_val)

        t_post0 = time.perf_counter()
        detections = self._postprocess(outputs, scale, dw, dh, orig_w, orig_h)
        self.det_count = len(detections)

        summary = []
        for x1, y1, x2, y2, conf, cls_id in detections:
            label = COCO_CLASSES[cls_id] if cls_id < len(COCO_CLASSES) else str(cls_id)
            summary.append({"label": label, "conf": round(conf * 100.0, 1), "box": [x1, y1, x2, y2]})
            text = f"{label} {conf:.2f}"
            cv2.rectangle(frame, (x1, y1), (x2, y2), (59, 130, 246), 2)
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
            cv2.rectangle(frame, (x1, max(0, y1 - th - 8)), (x1 + tw + 6, y1), (59, 130, 246), -1)
            cv2.putText(frame, text, (x1 + 3, max(th, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)

        self.detections_summary = summary
        self.post_ms = round((time.perf_counter() - t_post0) * 1000.0, 1)
        self.total_ai_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
        return frame