import tkinter as tk
from tkinter import ttk, messagebox
import paho.mqtt.client as mqtt
from PIL import Image, ImageTk
import io
import threading

# ==================== Cấu hình MQTT ====================
MQTT_BROKER = "103.252.136.76"
MQTT_PORT   = 1883
MQTT_TOPIC  = "apikey/78aad22403acfc3e2fe4485532b2a0ca7201f3f585eb6c3a99457305b90075ca/camera"
MQTT_USER   = ""
MQTT_PASS   = ""

class CameraViewer:
    def __init__(self, root):
        self.root = root
        self.root.title("ESP32-CAM MQTT Viewer")
        self.root.resizable(True, True)

        self.frame_count = 0
        self.connected   = False
        self.running     = True
        self._pending_image = None  # ảnh chờ hiển thị (bytes)
        self._lock = threading.Lock()

        # ---- UI ----
        top = tk.Frame(root)
        top.pack(fill=tk.X, padx=8, pady=4)

        tk.Label(top, text="Broker:").pack(side=tk.LEFT)
        self.lbl_broker = tk.Label(top, text=f"{MQTT_BROKER}:{MQTT_PORT}", fg="gray")
        self.lbl_broker.pack(side=tk.LEFT, padx=4)

        tk.Label(top, text="  |  Status:").pack(side=tk.LEFT)
        self.lbl_status = tk.Label(top, text="Đang kết nối...", fg="orange")
        self.lbl_status.pack(side=tk.LEFT, padx=4)

        tk.Label(top, text="  |  Frames:").pack(side=tk.LEFT)
        self.lbl_frames = tk.Label(top, text="0")
        self.lbl_frames.pack(side=tk.LEFT, padx=4)

        tk.Label(top, text="  |  Size:").pack(side=tk.LEFT)
        self.lbl_size = tk.Label(top, text="-")
        self.lbl_size.pack(side=tk.LEFT, padx=4)

        self.canvas = tk.Canvas(root, width=640, height=480, bg="black")
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.lbl_topic = tk.Label(root, text=f"Topic: {MQTT_TOPIC}", fg="gray", font=("Courier", 8))
        self.lbl_topic.pack(pady=(0, 4))

        # ---- MQTT client ----
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if MQTT_USER:
            self.client.username_pw_set(MQTT_USER, MQTT_PASS)
        self.client.on_connect    = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message    = self._on_message
        self.client.max_inflight_messages_set(1)

        t = threading.Thread(target=self._mqtt_thread, daemon=True)
        t.start()

        # Poll ảnh mới trên main thread (an toàn với Tkinter)
        self.root.after(30, self._poll_image)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---- MQTT thread ----
    def _mqtt_thread(self):
        try:
            self.client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            self.client.loop_forever()
        except Exception as e:
            self.root.after(0, lambda: self.lbl_status.config(
                text=f"Lỗi kết nối: {e}", fg="red"))

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        self.connected = True
        client.subscribe(MQTT_TOPIC, qos=0)
        self.root.after(0, lambda: self.lbl_status.config(
            text="Đã kết nối ✓", fg="green"))

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties):
        self.connected = False
        self.root.after(0, lambda: self.lbl_status.config(
            text="Mất kết nối — đang thử lại...", fg="orange"))

    def _on_message(self, client, userdata, msg):
        data = msg.payload
        with self._lock:
            self._pending_image = data
        size_kb = len(data) / 1024
        self.frame_count += 1
        self.root.after(0, lambda: (
            self.lbl_frames.config(text=str(self.frame_count)),
            self.lbl_size.config(text=f"{size_kb:.1f} KB")
        ))

    # ---- Poll ảnh trên main thread ----
    def _poll_image(self):
        if not self.running:
            return
        with self._lock:
            data = self._pending_image
            self._pending_image = None

        if data:
            try:
                img = Image.open(io.BytesIO(data))
                # Scale vừa canvas
                cw = self.canvas.winfo_width()
                ch = self.canvas.winfo_height()
                if cw > 1 and ch > 1:
                    img.thumbnail((cw, ch), Image.LANCZOS)
                photo = ImageTk.PhotoImage(img)
                self.canvas.create_image(
                    self.canvas.winfo_width()  // 2,
                    self.canvas.winfo_height() // 2,
                    anchor=tk.CENTER, image=photo
                )
                self.canvas.image = photo  # giữ reference
            except Exception:
                pass  # frame lỗi — bỏ qua

        self.root.after(30, self._poll_image)  # ~33fps max

    def _on_close(self):
        self.running = False
        self.client.disconnect()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = CameraViewer(root)
    root.mainloop()
