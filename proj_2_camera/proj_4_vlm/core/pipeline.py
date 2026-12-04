import time
import threading
import cv2


class VisionPipeline:
    """Runs NPU sentry on every new camera frame, broadcasts MJPEG, and triggers GPU VLM on Hands Up."""

    def __init__(self, camera, npu_manager, vlm_client, jpeg_quality: int = 80, auto_cooldown: float = 15.0):
        self.camera = camera
        self.npu_manager = npu_manager
        self.vlm_client = vlm_client
        self.jpeg_quality = jpeg_quality
        self.auto_cooldown = auto_cooldown

        self.running = False
        self.thread = None
        self.ai_fps = 0.0
        self.encode_ms = 0.0
        self.total_frames = 0

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._latest_jpeg = None
        self._latest_raw = None
        self._latest_id = 0

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return self

    def get_latest_raw_frame(self):
        with self._lock:
            return None if self._latest_raw is None else self._latest_raw.copy()

    def _maybe_trigger_vlm(self, raw_frame):
        if not self.vlm_client or not self.vlm_client.auto_watch:
            return
        if self.vlm_client.busy or self.vlm_client.status != "ready":
            return
        now = time.time()
        if now - self.vlm_client.last_auto_ts < self.auto_cooldown:
            return

        # Trigger GPU VLM when NPU Pose detects "Hands Up"
        labels = [d["label"] for d in self.npu_manager.detections_summary]
        if any("Hands Up" in lbl for lbl in labels):
            self.vlm_client.last_auto_ts = now
            snap = raw_frame.copy()
            threading.Thread(
                target=self.vlm_client.ask,
                args=(snap, "Mô tả ngắn gọn người trong ảnh đang làm gì và xung quanh có gì bằng tiếng Việt.", "auto-NPU"),
                daemon=True,
            ).start()

    def _loop(self):
        last_cam_id = 0
        frame_count = 0
        start_time = time.time()

        while self.running:
            frame, last_cam_id = self.camera.get_frame_if_new(last_cam_id, timeout=0.5)
            if frame is None:
                continue

            raw_copy = frame.copy()
            annotated = self.npu_manager.process_frame(frame)
            self._maybe_trigger_vlm(raw_copy)

            t_enc = time.perf_counter()
            ret, jpeg = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality])
            self.encode_ms = round((time.perf_counter() - t_enc) * 1000.0, 1)
            if not ret:
                continue

            jpg_bytes = jpeg.tobytes()
            with self._cond:
                self._latest_raw = raw_copy
                self._latest_jpeg = jpg_bytes
                self._latest_id += 1
                self._cond.notify_all()

            frame_count += 1
            self.total_frames += 1
            elapsed = time.time() - start_time
            if elapsed >= 1.0:
                self.ai_fps = round(frame_count / elapsed, 1)
                frame_count = 0
                start_time = time.time()

    def mjpeg_stream(self):
        last_id = 0
        while self.running:
            with self._cond:
                if self._latest_id == last_id:
                    self._cond.wait(timeout=0.5)
                if self._latest_jpeg is None or self._latest_id == last_id:
                    continue
                jpg_bytes = self._latest_jpeg
                last_id = self._latest_id

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + jpg_bytes + b"\r\n"
            )

    def get_stats(self) -> dict:
        return {
            "ai_fps": self.ai_fps,
            "cam_fps": self.camera.actual_fps if self.camera else 0.0,
            "encode_ms": self.encode_ms,
            "total_frames": self.total_frames,
        }

    def stop(self):
        self.running = False
        with self._cond:
            self._cond.notify_all()
        if self.thread:
            self.thread.join(timeout=1.5)
