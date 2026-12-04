import os
import json
import time
import base64
import threading
import subprocess
import urllib.request
import urllib.error
from collections import deque
import cv2


class GPUVLMClient:
    """Manages local llama-server-vulkan on Mali-G720 GPU and serves Vision-Language queries."""

    def __init__(
        self,
        server_bin: str,
        model_path: str,
        mmproj_path: str,
        host: str = "127.0.0.1",
        port: int = 8081,
        ctx_size: int = 2048,
        gpu_layers: int = 99,
        image_max_w: int = 640,
    ):
        self.server_bin = server_bin
        self.model_path = model_path
        self.mmproj_path = mmproj_path
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        self.ctx_size = ctx_size
        self.gpu_layers = gpu_layers
        self.image_max_w = image_max_w

        self.proc = None
        self.lock = threading.Lock()
        self.busy = False
        self.status = "stopped"
        self.last_error = ""
        self.last_latency_ms = 0.0
        self.last_tps = 0.0
        self.last_tokens = 0
        self.history = deque(maxlen=15)

        self.auto_watch = False
        self.last_auto_ts = 0.0

    def model_files_ready(self) -> bool:
        return os.path.exists(self.model_path) and os.path.exists(self.mmproj_path)

    def start_server(self):
        if self._check_health(timeout=0.6):
            self.status = "ready"
            print(f"[VLM-GPU] Da ket noi llama-server-vulkan san co tai {self.base_url}")
            return

        if not os.path.exists(self.server_bin):
            self.status = "missing_bin"
            self.last_error = f"Khong tim thay {self.server_bin}"
            print(f"[VLM-GPU] {self.last_error}")
            return

        if not self.model_files_ready():
            self.status = "missing_model"
            self.last_error = "Chua tai model Qwen2-VL-2B GGUF. Chay bash download_vlm.sh tren Orange Pi."
            print(f"[VLM-GPU] {self.last_error}")
            return

        cmd = [
            self.server_bin,
            "-m", self.model_path,
            "--mmproj", self.mmproj_path,
            "--no-mmproj-offload",
            "-ngl", str(self.gpu_layers),
            "-c", str(self.ctx_size),
            "-t", "6",
            "--host", self.host,
            "--port", str(self.port),
        ]
        env = os.environ.copy()
        cix_lib = "/usr/share/cix/lib"
        env["LD_LIBRARY_PATH"] = f"{cix_lib}:{env.get('LD_LIBRARY_PATH', '')}"
        # Mali-G720 Vulkan FP16/coopmat shaders can overflow to NaN (gibberish '????')
        env["GGML_VK_DISABLE_F16"] = "1"
        env["GGML_VK_DISABLE_COOPMAT"] = "1"

        print(f"[VLM-GPU] Dang khoi dong Mali-G720 Vulkan VLM server tren cong {self.port} (log: /tmp/vlm_gpu.log)...")
        self.status = "starting"
        self._log_file = open("/tmp/vlm_gpu.log", "wb")
        self.proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=self._log_file,
            stderr=subprocess.STDOUT,
        )
        threading.Thread(target=self._wait_ready_bg, daemon=True).start()

    def _wait_ready_bg(self):
        for _ in range(90):
            if self.proc and self.proc.poll() is not None:
                self.status = "error"
                self.last_error = f"llama-server-vulkan thoat som (code={self.proc.returncode})"
                print(f"[VLM-GPU] {self.last_error}")
                return
            if self._check_health(timeout=1.0):
                self.status = "ready"
                self.last_error = ""
                print("[VLM-GPU] Mali-G720 Vulkan VLM server SAN SANG!")
                return
            time.sleep(1.0)
        self.status = "error"
        self.last_error = "Timeout cho llama-server-vulkan khoi dong."

    def _check_health(self, timeout: float = 0.8) -> bool:
        try:
            with urllib.request.urlopen(f"{self.base_url}/health", timeout=timeout) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    return data.get("status") == "ok"
        except Exception:
            return False
        return False

    def stop_server(self):
        if self.proc is not None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=3.0)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            self.proc = None
        self.status = "stopped"

    def _encode_frame_b64(self, frame) -> tuple:
        h, w = frame.shape[:2]
        if w > self.image_max_w:
            scale = self.image_max_w / w
            img_vlm = cv2.resize(frame, (self.image_max_w, int(h * scale)))
        else:
            img_vlm = frame
        _, buf = cv2.imencode(".jpg", img_vlm, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
        b64_full = base64.b64encode(buf.tobytes()).decode("ascii")

        thumb = cv2.resize(frame, (240, int(240 * h / w)))
        _, tbuf = cv2.imencode(".jpg", thumb, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
        b64_thumb = base64.b64encode(tbuf.tobytes()).decode("ascii")
        return b64_full, b64_thumb

    def ask(self, frame, prompt: str, source: str = "manual", max_tokens: int = 160) -> dict:
        if self.status != "ready":
            if self._check_health(timeout=0.5):
                self.status = "ready"
            else:
                return {"error": self.last_error or f"VLM server chua san sang (status={self.status})"}

        if not self.lock.acquire(blocking=False):
            return {"error": "GPU VLM dang xu ly cau hoi truoc do, vui long cho vai giay..."}

        self.busy = True
        try:
            b64_img, b64_thumb = self._encode_frame_b64(frame)
            payload = {
                "model": "qwen2-vl-2b",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"}},
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
                "max_tokens": max_tokens,
                "temperature": 0.2,
            }
            req = urllib.request.Request(
                f"{self.base_url}/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            t0 = time.perf_counter()
            with urllib.request.urlopen(req, timeout=60.0) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

            answer = body["choices"][0]["message"]["content"].strip()
            timings = body.get("timings", {})
            tps = round(float(timings.get("predicted_per_second", 0.0)), 1)
            pred_n = int(timings.get("predicted_n", 0))
            if tps == 0.0 and pred_n > 0 and elapsed_ms > 0:
                tps = round(pred_n / (elapsed_ms / 1000.0), 1)

            self.last_latency_ms = elapsed_ms
            self.last_tps = tps
            self.last_tokens = pred_n

            entry = {
                "time": time.strftime("%H:%M:%S"),
                "source": source,
                "prompt": prompt,
                "answer": answer,
                "latency_ms": elapsed_ms,
                "tps": tps,
                "tokens": pred_n,
                "thumb": f"data:image/jpeg;base64,{b64_thumb}",
            }
            self.history.appendleft(entry)
            return entry
        except Exception as e:
            tail = ""
            if self.proc is not None and self.proc.poll() is not None:
                self.status = "error"
                try:
                    with open("/tmp/vlm_gpu.log", "r", errors="ignore") as f:
                        tail = " | " + " ".join(f.read().splitlines()[-3:])
                except Exception:
                    pass
            self.last_error = f"{e}{tail}"
            return {"error": f"Loi goi GPU VLM: {self.last_error}"}
        finally:
            self.busy = False
            self.lock.release()

    def get_stats(self) -> dict:
        return {
            "vlm_status": self.status,
            "vlm_busy": self.busy,
            "vlm_error": self.last_error,
            "vlm_model": os.path.basename(self.model_path),
            "vlm_latency_ms": self.last_latency_ms,
            "vlm_tps": self.last_tps,
            "vlm_tokens": self.last_tokens,
            "vlm_auto_watch": self.auto_watch,
        }
