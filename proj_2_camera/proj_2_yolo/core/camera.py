import cv2
import time
import threading


class USBCamera:
    def __init__(self, device_id=3, width=1280, height=720, fps=30):
        self.device_id = device_id
        self.width = width
        self.height = height
        self.target_fps = fps

        self.cap = cv2.VideoCapture(self.device_id, cv2.CAP_V4L2)
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_FPS, self.target_fps)

        if not self.cap.isOpened():
            raise RuntimeError(f"Khong the mo camera tai /dev/video{self.device_id}")

        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.frame = None
        self.frame_id = 0
        self.running = False
        self.actual_fps = 0.0
        self.thread = None

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._update, daemon=True)
        self.thread.start()
        return self

    def _update(self):
        frame_count = 0
        start_time = time.time()
        while self.running:
            ret, frame = self.cap.read()
            if not ret:
                time.sleep(0.01)
                continue

            with self.cond:
                self.frame = frame
                self.frame_id += 1
                self.cond.notify_all()

            frame_count += 1
            elapsed = time.time() - start_time
            if elapsed >= 1.0:
                self.actual_fps = round(frame_count / elapsed, 1)
                frame_count = 0
                start_time = time.time()

    def get_frame(self):
        with self.lock:
            return None if self.frame is None else self.frame.copy()

    def get_frame_if_new(self, last_id: int, timeout: float = 0.5):
        with self.cond:
            if self.frame_id == last_id:
                self.cond.wait(timeout=timeout)
            if self.frame is None or self.frame_id == last_id:
                return None, last_id
            return self.frame.copy(), self.frame_id

    def stop(self):
        self.running = False
        with self.cond:
            self.cond.notify_all()
        if self.thread:
            self.thread.join(timeout=1.0)
        self.cap.release()
