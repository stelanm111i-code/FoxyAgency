import os
import sys
import json
import time
import threading
import tkinter as tk
from tkinter import filedialog
import cv2
import webview
from flask import Flask, render_template, jsonify, request, Response, send_from_directory

from camera_streamer import CameraStreamer

# Resolve absolute path for resources (bundled files in PyInstaller)
def get_resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath(os.path.dirname(__file__)), relative_path)

# Flask configuration pointing to bundled folders
template_dir = get_resource_path("templates")
static_dir = get_resource_path("static")
app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)

# Save user config and thumbnails in the writable directory of the executable/script
if getattr(sys, 'frozen', False):
    USER_DATA_DIR = os.path.dirname(sys.executable)
else:
    USER_DATA_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG_PATH = os.path.join(USER_DATA_DIR, "config.json")
THUMBNAIL_DIR = os.path.join(USER_DATA_DIR, "static", "thumbnails")

# Ensure writable thumbnails directory exists
os.makedirs(THUMBNAIL_DIR, exist_ok=True)

# Global dictionary to track active camera streamers
streamers = {}
streamers_lock = threading.Lock()

def load_config():
    if not os.path.exists(CONFIG_PATH):
        # Create default config with one camera
        default_config = {
            "cameras": [
                {
                    "id": 1,
                    "name": "новая",
                    "playlist": [],
                    "active_video_index": -1
                }
            ]
        }
        save_config(default_config)
        return default_config
    
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading config.json: {e}")
        return {"cameras": []}

def save_config(config):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving config.json: {e}")

def get_video_thumbnail(video_path, camera_id, video_index):
    filename = f"cam_{camera_id}_vid_{video_index}_{int(time.time())}.jpg"
    filepath = os.path.join(THUMBNAIL_DIR, filename)
    
    try:
        cap = cv2.VideoCapture(video_path)
        ret, frame = cap.read()
        if ret:
            # Scale down to 160x90 (16:9 ratio)
            thumb = cv2.resize(frame, (160, 90))
            cv2.imwrite(filepath, thumb)
            cap.release()
            return f"/static/thumbnails/{filename}"
        cap.release()
    except Exception as e:
        print(f"Error generating thumbnail for {video_path}: {e}")
    
    # Fallback placeholder if frame cannot be decoded
    return "/static/placeholder_thumb.jpg"

def start_camera_streamer(camera_id, name, active_video_path):
    with streamers_lock:
        if camera_id in streamers:
            # Stop existing streamer if any
            streamers[camera_id].stop_streaming()
            streamers[camera_id].join(timeout=1)
            
        streamer = CameraStreamer(camera_id, name)
        if active_video_path:
            streamer.set_video(active_video_path)
        streamer.start()
        streamers[camera_id] = streamer
        print(f"[Backend] Started streamer for Camera {camera_id} ('{name}')")

def stop_camera_streamer(camera_id):
    with streamers_lock:
        if camera_id in streamers:
            streamers[camera_id].stop_streaming()
            print(f"[Backend] Stopped streamer for Camera {camera_id}")
            streamers.pop(camera_id)

# Initialize streamers from saved config on startup
def init_streamers():
    config = load_config()
    for cam in config.get("cameras", []):
        cam_id = cam["id"]
        name = cam["name"]
        active_idx = cam.get("active_video_index", -1)
        video_path = None
        
        if 0 <= active_idx < len(cam.get("playlist", [])):
            video_path = cam["playlist"][active_idx]["path"]
            
        start_camera_streamer(cam_id, name, video_path)

@app.route("/")
def index():
    return render_template("index.html")

# Route to serve thumbnails from the writable local directory rather than read-only package static folder
@app.route("/static/thumbnails/<path:filename>")
def serve_thumbnail(filename):
    return send_from_directory(THUMBNAIL_DIR, filename)

@app.route("/api/config")
def get_config():
    return jsonify(load_config())

@app.route("/api/camera/add", methods=["POST"])
def add_camera():
    config = load_config()
    cameras = config.get("cameras", [])
    
    if len(cameras) >= 9:
        return jsonify({"success": False, "message": "Достигнут лимит в 9 камер!"}), 400
        
    # Find the first free ID from 1 to 9
    used_ids = {c["id"] for c in cameras}
    new_id = None
    for i in range(1, 10):
        if i not in used_ids:
            new_id = i
            break
            
    if new_id is None:
        return jsonify({"success": False, "message": "Не удалось определить ID для новой камеры."}), 500

    # Format name: "новая" for ID 1, "новая ID" for others
    new_name = "новая" if new_id == 1 else f"новая {new_id}"
    
    new_camera = {
        "id": new_id,
        "name": new_name,
        "playlist": [],
        "active_video_index": -1
    }
    
    cameras.append(new_camera)
    # Sort cameras by ID for rendering tabs consistently
    config["cameras"] = sorted(cameras, key=lambda x: x["id"])
    save_config(config)
    
    # Start streamer thread for the new camera
    start_camera_streamer(new_id, new_name, None)
    
    return jsonify({"success": True, "camera": new_camera, "config": config})

@app.route("/api/camera/rename", methods=["POST"])
def rename_camera():
    data = request.json
    camera_id = int(data.get("camera_id"))
    new_name = data.get("name", "").strip()
    
    if not new_name:
        return jsonify({"success": False, "message": "Имя не может быть пустым."}), 400
        
    config = load_config()
    for cam in config.get("cameras", []):
        if cam["id"] == camera_id:
            cam["name"] = new_name
            save_config(config)
            
            # Update running streamer info
            with streamers_lock:
                if camera_id in streamers:
                    streamers[camera_id].camera_name = new_name
                    
            return jsonify({"success": True, "config": config})
            
    return jsonify({"success": False, "message": "Камера не найдена."}), 404

@app.route("/api/camera/delete", methods=["POST"])
def delete_camera():
    data = request.json
    camera_id = int(data.get("camera_id"))
    
    config = load_config()
    cameras = config.get("cameras", [])
    
    for idx, cam in enumerate(cameras):
        if cam["id"] == camera_id:
            # Stop the camera thread
            stop_camera_streamer(camera_id)
            
            # Remove from config
            cameras.pop(idx)
            save_config(config)
            return jsonify({"success": True, "config": config})
            
    return jsonify({"success": False, "message": "Камера не найдена."}), 404

@app.route("/api/video/add", methods=["POST"])
def add_video():
    data = request.json
    camera_id = int(data.get("camera_id"))
    
    config = load_config()
    target_cam = None
    for cam in config.get("cameras", []):
        if cam["id"] == camera_id:
            target_cam = cam
            break
            
    if not target_cam:
        return jsonify({"success": False, "message": "Камера не найдена."}), 404

    # Run native file selection dialog using tkinter
    file_paths = []
    
    def open_dialog():
        nonlocal file_paths
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        files = filedialog.askopenfilenames(
            title="Выберите видеофайлы для foxyagency",
            filetypes=[("Video Files", "*.mp4 *.avi *.mkv *.mov *.webm *.mjpeg")]
        )
        file_paths = list(files)
        root.destroy()
        
    dialog_thread = threading.Thread(target=open_dialog)
    dialog_thread.start()
    dialog_thread.join()

    if not file_paths:
        return jsonify({"success": False, "message": "Файлы не выбраны.", "playlist": target_cam["playlist"]})

    updated_videos = []
    for path in file_paths:
        path = path.replace("\\", "/")
        name = os.path.basename(path)
        
        # Calculate new video index
        video_index = len(target_cam["playlist"])
        
        # Generate thumbnail
        thumb_url = get_video_thumbnail(path, camera_id, video_index)
        
        video_item = {
            "name": name,
            "path": path,
            "thumbnail": thumb_url
        }
        target_cam["playlist"].append(video_item)
        updated_videos.append(video_item)

    save_config(config)
    return jsonify({"success": True, "playlist": target_cam["playlist"], "added": updated_videos})

@app.route("/api/video/play", methods=["POST"])
def play_video():
    data = request.json
    camera_id = int(data.get("camera_id"))
    video_index = int(data.get("video_index"))
    
    config = load_config()
    target_cam = None
    for cam in config.get("cameras", []):
        if cam["id"] == camera_id:
            target_cam = cam
            break
            
    if not target_cam:
        return jsonify({"success": False, "message": "Камера не найдена."}), 404
        
    playlist = target_cam.get("playlist", [])
    if 0 <= video_index < len(playlist):
        target_cam["active_video_index"] = video_index
        save_config(config)
        
        video_path = playlist[video_index]["path"]
        
        # Update running streamer
        with streamers_lock:
            if camera_id in streamers:
                streamers[camera_id].set_video(video_path)
            else:
                # Start if not running
                start_camera_streamer(camera_id, target_cam["name"], video_path)
                
        return jsonify({"success": True, "active_video_index": video_index})
        
    return jsonify({"success": False, "message": "Некорректный индекс видео."}), 400

@app.route("/api/video/stop", methods=["POST"])
def stop_video():
    data = request.json
    camera_id = int(data.get("camera_id"))
    
    config = load_config()
    for cam in config.get("cameras", []):
        if cam["id"] == camera_id:
            cam["active_video_index"] = -1
            save_config(config)
            
            with streamers_lock:
                if camera_id in streamers:
                    streamers[camera_id].set_video(None)
            return jsonify({"success": True})
            
    return jsonify({"success": False, "message": "Камера не найдена."}), 404

def generate_mjpeg_stream(camera_id):
    while True:
        streamer = None
        with streamers_lock:
            streamer = streamers.get(camera_id)
            
        if not streamer:
            time.sleep(0.1)
            continue
            
        frame = streamer.get_preview_frame()
        if frame is None:
            time.sleep(0.04)
            continue
            
        ret, jpeg = cv2.imencode('.jpg', frame)
        if not ret:
            time.sleep(0.04)
            continue
            
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
        
        time.sleep(0.04)

@app.route("/video_feed/<int:camera_id>")
def video_feed(camera_id):
    return Response(
        generate_mjpeg_stream(camera_id),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )

def start_server():
    # Run server locally on port 5000
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)

if __name__ == "__main__":
    # Create static placeholder thumbnail if it doesn't exist
    placeholder_path = get_resource_path(os.path.join("static", "placeholder_thumb.jpg"))
    if not os.path.exists(placeholder_path):
        img = np.zeros((90, 160, 3), dtype=np.uint8)
        img[:, :] = [40, 40, 40]
        cv2.putText(img, "VIDEO", (45, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.imwrite(placeholder_path, img)

    # Initialize streamers from saved config
    init_streamers()
    
    # Start Flask server in background thread
    server_thread = threading.Thread(target=start_server)
    server_thread.daemon = True
    server_thread.start()
    
    print("[Backend] Server started. Opening WebView window...")
    time.sleep(1.0)
    
    # Open desktop window using native OS engine
    webview.create_window(
        title="foxyagency", 
        url="http://127.0.0.1:5000",
        width=1150,
        height=820,
        resizable=True,
        min_size=(960, 700)
    )
    webview.start()
    
    # WebView window closed, cleanup streamers
    print("[Backend] WebView window closed. Stopping streamers...")
    with streamers_lock:
        for streamer in streamers.values():
            streamer.stop_streaming()
    print("[Backend] Exited.")
