import os
import time
import threading
import cv2
import numpy as np
import pyvirtualcam
import datetime

class CameraStreamer(threading.Thread):
    def __init__(self, camera_id, name, width=1280, height=720, fps=30):
        super().__init__()
        self.camera_id = camera_id
        self.camera_name = name
        self.width = width
        self.height = height
        self.fps = fps
        self.daemon = True
        
        # Stream controls
        self.video_path = None
        self.is_running = True
        self.active = False
        self.current_frame = None
        self.error_message = None
        self.lock = threading.Lock()
        
        # Map camera_id to UnityCapture device name
        if self.camera_id == 1:
            self.device_name = "Unity Video Capture"
        else:
            self.device_name = f"Unity Video Capture #{self.camera_id}"

    def set_video(self, path):
        with self.lock:
            if path and os.path.exists(path):
                self.video_path = path
                self.active = True
                self.error_message = None
            else:
                self.video_path = None
                self.active = False

    def stop_streaming(self):
        self.is_running = False

    def get_preview_frame(self):
        with self.lock:
            if self.current_frame is not None:
                # Return a copy to avoid race conditions
                return self.current_frame.copy()
            return None

    def run(self):
        print(f"[Cam {self.camera_id}] Starting thread for device '{self.device_name}'")
        
        cam = None
        retry_count = 0
        max_retries = 3
        
        # We try to initialize pyvirtualcam
        while self.is_running and cam is None:
            try:
                cam = pyvirtualcam.Camera(
                    width=self.width,
                    height=self.height,
                    fps=self.fps,
                    backend="unitycapture",
                    device=self.device_name
                )
                print(f"[Cam {self.camera_id}] Connected to virtual camera '{self.device_name}'")
                self.error_message = None
            except Exception as e:
                self.error_message = f"Ошибка подключения к {self.device_name}. Убедитесь, что драйвер установлен и камера не занята."
                print(f"[Cam {self.camera_id}] Connection error: {e}")
                # Wait before retrying
                time.sleep(3)
                
        if not self.is_running:
            if cam:
                cam.close()
            return

        current_video = None
        cap = None

        while self.is_running:
            try:
                # Check if video path changed
                with self.lock:
                    target_video = self.video_path
                    is_active = self.active

                # If we need to open a new video
                if is_active and target_video != current_video:
                    if cap:
                        cap.release()
                    cap = cv2.VideoCapture(target_video)
                    if cap.isOpened():
                        current_video = target_video
                        print(f"[Cam {self.camera_id}] Opened video: {current_video}")
                    else:
                        cap = None
                        current_video = None
                        self.error_message = f"Не удалось открыть видеофайл."
                        print(f"[Cam {self.camera_id}] Error opening video: {target_video}")

                # If streaming a video
                if is_active and cap is not None:
                    ret, frame = cap.read()
                    if not ret:
                        # Video ended, loop back to start
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue

                    # Process frame for preview
                    preview_h, preview_w = 360, 640
                    preview_frame = cv2.resize(frame, (preview_w, preview_h))
                    
                    # Add overlay info for realism (time, REC indicator)
                    time_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    cv2.putText(preview_frame, f"CAM {self.camera_id:02d} - {self.camera_name}", (15, 30), 
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
                    cv2.putText(preview_frame, time_str, (15, preview_h - 20), 
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
                    
                    # Flashing REC dot (every 1 second)
                    if int(time.time()) % 2 == 0:
                        cv2.circle(preview_frame, (preview_w - 30, 25), 8, (0, 0, 255), -1)
                        cv2.putText(preview_frame, "REC", (preview_w - 70, 30), 
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1, cv2.LINE_AA)
                    
                    with self.lock:
                        self.current_frame = preview_frame

                    # Convert to RGB for pyvirtualcam
                    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    rgb_frame = cv2.resize(rgb_frame, (self.width, self.height))
                    
                    # Send frame
                    cam.send(rgb_frame)
                    cam.sleep_until_next_frame()

                else:
                    # No active video, stream a placeholder frame
                    placeholder = self.create_placeholder()
                    
                    with self.lock:
                        self.current_frame = placeholder.copy()
                        
                    # Convert placeholder to RGB
                    rgb_placeholder = cv2.cvtColor(placeholder, cv2.COLOR_BGR2RGB)
                    cam.send(rgb_placeholder)
                    cam.sleep_until_next_frame()

            except Exception as e:
                print(f"[Cam {self.camera_id}] Runtime error in loop: {e}")
                time.sleep(1)

        # Cleanup
        if cap:
            cap.release()
        if cam:
            cam.close()
        print(f"[Cam {self.camera_id}] Stopped thread")

    def create_placeholder(self):
        # Create a black/dark gray frame with styling
        img = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        # Background mesh/dots or gradient
        img[:, :] = [20, 20, 22] # Deep dark gray background
        
        # Center logo text
        font = cv2.FONT_HERSHEY_SIMPLEX
        title_text = "foxyagency"
        status_text = f"CAM {self.camera_id:02d} : {self.camera_name}"
        action_text = "STANDBY - CHOOSE VIDEO TO START"
        
        # Draw some foxy themed lines
        cv2.line(img, (100, 150), (self.width - 100, 150), (255, 128, 0), 2)
        cv2.line(img, (100, self.height - 150), (self.width - 100, self.height - 150), (255, 128, 0), 2)
        
        # Text positioning
        cv2.putText(img, title_text, (100, 250), font, 2.5, (255, 128, 0), 4, cv2.LINE_AA) # Orange foxy logo
        cv2.putText(img, status_text, (100, 340), font, 1.2, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(img, action_text, (100, 410), font, 0.8, (120, 120, 120), 2, cv2.LINE_AA)
        
        # Draw timestamp
        time_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(img, time_str, (100, self.height - 200), font, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
        
        # If there's an error message, print it on screen in red
        if self.error_message:
            cv2.putText(img, self.error_message, (100, 520), font, 0.7, (0, 0, 255), 2, cv2.LINE_AA)

        # Scale down for self.current_frame (preview is 640x360)
        return cv2.resize(img, (640, 360))
