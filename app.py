"""
Smart House Security System - Web Dashboard & Management Server
Flask application providing a live video stream, family member enrollment,
intruder photo gallery, and security settings.
"""
import os
import sys
import cv2
import time
import json
import logging
import threading
from pathlib import Path
from datetime import datetime

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass
from flask import Flask, render_template, Response, request, jsonify, redirect, url_for, send_from_directory, flash
from werkzeug.utils import secure_filename
import numpy as np

import config
from face_engine import face_engine
from emailer import emailer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024  # 32MB payload limit for multi-photo enrollment

# Global Alert Stats
alert_stats = {
    "intruders_today": 0,
    "last_intruder_time": None,
    "system_started": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
}

def generate_standby_frame(message="CAMERA INITIALIZING..."):
    """Generate a clean dark-theme standby frame when camera is not yet ready."""
    w, h = config.FRAME_WIDTH, config.FRAME_HEIGHT
    img = np.zeros((h, w, 3), dtype=np.uint8)
    img[:] = (24, 28, 38)
    cv2.rectangle(img, (2, 2), (w-3, h-3), (45, 55, 72), 2)
    cv2.rectangle(img, (0, 0), (w, 35), (15, 18, 25), -1)
    cv2.putText(img, "SMART HOUSE SECURITY - SURVEILLANCE FEED", (12, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160, 174, 192), 1)
    cv2.putText(img, message, (max(20, int(w*0.1)), int(h*0.48)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 160, 40), 2)
    time_str = datetime.now().strftime("%Y-%m-%d %I:%M:%S %p")
    cv2.putText(img, time_str, (max(20, int(w*0.1)), int(h*0.56)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (113, 128, 150), 1)
    ret, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return buf.tobytes() if ret else b''


class CameraReader(threading.Thread):
    """
    Dedicated Camera Grabber:
    Runs in a tight loop reading frames from hardware at maximum speed.
    Drains the Windows DirectShow buffer continuously to guarantee 0ms latency.
    """
    def __init__(self, camera_index=config.CAMERA_INDEX):
        super().__init__(daemon=True)
        self.running = True
        self.camera_index = camera_index
        self.cap = None
        self.latest_frame = None
        self.lock = threading.Lock()
        self.is_connected = False
        self.failed_reads = 0

    def _open_camera(self):
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

        backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY] if (sys.platform == "win32") else [cv2.CAP_ANY]
        candidate_indices = [self.camera_index]
        for alt_idx in [0, 1, 2]:
            if alt_idx not in candidate_indices:
                candidate_indices.append(alt_idx)

        for idx in candidate_indices:
            for backend in backends:
                try:
                    cap = cv2.VideoCapture(idx, backend)
                    if cap and cap.isOpened():
                        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
                        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
                        ret, test_frame = cap.read()
                        if ret and test_frame is not None and test_frame.size > 0:
                            self.cap = cap
                            self.camera_index = idx
                            with self.lock:
                                self.latest_frame = test_frame.copy()
                                self.is_connected = True
                            self.failed_reads = 0
                            logger.info("✅ Camera connected successfully (Index: %d, Backend: %s)", idx, str(backend))
                            return True
                        else:
                            cap.release()
                except Exception as e:
                    logger.debug("Camera probe error on idx %d: %s", idx, str(e))
        return False

    def run(self):
        logger.info("🎥 CameraReader thread started. Hardware index: %d", self.camera_index)
        while self.running:
            if self.cap is None or not self.cap.isOpened():
                success = self._open_camera()
                if not success:
                    time.sleep(1.0)
                    continue

            try:
                ret, frame = self.cap.read()
                if ret and frame is not None:
                    with self.lock:
                        self.latest_frame = frame
                        self.is_connected = True
                    self.failed_reads = 0
                    time.sleep(0.005)
                else:
                    self.failed_reads += 1
                    if self.failed_reads > 60:
                        logger.warning("Camera hardware stalled. Reconnecting...")
                        self.is_connected = False
                        if self.cap is not None:
                            try:
                                self.cap.release()
                            except Exception:
                                pass
                            self.cap = None
                        self.failed_reads = 0
                    time.sleep(0.03)
            except Exception as e:
                logger.warning("Camera read exception: %s", str(e))
                time.sleep(0.1)


enrollment_mode_until = 0.0
enrollment_mode_lock = threading.Lock()


class FaceProcessor(threading.Thread):
    """
    Ultra-High-Speed AI Surveillance Pipeline:
    Continuously grabs newest camera frames, performs sub-10ms spatial detection & tracking,
    renders cyber HUD overlays directly onto the analyzed frame (0ms desync lag),
    and dispatches security alerts.
    """
    def __init__(self, camera_reader: CameraReader):
        super().__init__(daemon=True)
        self.reader = camera_reader
        self.running = True
        self.lock = threading.Lock()
        self.active_detections = []
        self.has_intruder = False
        self.primary_intruder_box = None
        self.latest_jpeg_bytes = b''

    def run(self):
        logger.info("🤖 FaceProcessor high-speed pipeline started (0ms Lag).")
        while self.running:
            frame = None
            with self.reader.lock:
                if self.reader.latest_frame is not None:
                    frame = self.reader.latest_frame.copy()

            if frame is None:
                time.sleep(0.01)
                continue

            try:
                with enrollment_mode_lock:
                    in_enrollment = (time.time() < enrollment_mode_until)

                # Process detection & tracking in < 10ms
                detections = face_engine.process_frame(frame)
                has_unknown_intruder = False
                primary_box = None

                if not in_enrollment and detections:
                    for det in detections:
                        if not det["is_family"]:
                            if det.get("hits", 1) >= config.UNKNOWN_CONFIRMATION_FRAMES and det.get("status_ready", False):
                                has_unknown_intruder = True
                                if primary_box is None:
                                    primary_box = det["box"]

                # Directly render HUD on this exact frame (0ms tracking lag)
                display_frame = frame.copy()
                h, w = display_frame.shape[:2]

                if detections:
                    for det in detections:
                        x, y, bw, bh = det["box"]
                        name = det["name"]
                        conf = det["confidence"]
                        is_family = det["is_family"]
                        status_ready = det.get("status_ready", False)

                        if is_family:
                            box_color = (46, 204, 113)  # Emerald green
                            title = f"FAMILY: {name.upper()} ({int(conf*100)}%)"
                            sub = "ACCESS GRANTED • AUTHORIZED"
                            draw_hud_box(display_frame, (x, y, bw, bh), box_color, title, sub, is_alert=False)
                        elif in_enrollment:
                            box_color = (255, 180, 50)  # Amber Cyan
                            title = "ENROLLMENT SCAN"
                            sub = "FACE DETECTED • READY"
                            draw_hud_box(display_frame, (x, y, bw, bh), box_color, title, sub, is_alert=False)
                        elif not status_ready:
                            box_color = (220, 220, 220)  # White/gray
                            title = "SCANNING..."
                            sub = "BIOMETRIC VERIFICATION"
                            draw_hud_box(display_frame, (x, y, bw, bh), box_color, title, sub, is_alert=False)
                        else:
                            box_color = (52, 73, 235)  # Crimson Red
                            title = f"UNAUTHORIZED PERSON ({int(conf*100)}%)"
                            sub = "INTRUSION ALERT • EMAIL ARMED"
                            draw_hud_box(display_frame, (x, y, bw, bh), box_color, title, sub, is_alert=True)

                # Top HUD Bar
                cv2.rectangle(display_frame, (0, 0), (w, 35), (16, 20, 28), -1)
                time_str = datetime.now().strftime("%Y-%m-%d %I:%M:%S %p")
                if in_enrollment:
                    status_text = "● ENROLLMENT SETUP IN PROGRESS"
                    status_col = (255, 180, 50)
                elif has_unknown_intruder:
                    status_text = "⚠ INTRUSION ALERT DETECTED"
                    status_col = (52, 73, 235)
                else:
                    status_text = "● SURVEILLANCE ARMED & MONITORING"
                    status_col = (46, 204, 113)

                cv2.putText(display_frame, status_text, (12, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.48, status_col, 2, cv2.LINE_AA)
                cv2.putText(display_frame, time_str, (w - 230, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (180, 190, 205), 1, cv2.LINE_AA)

                if has_unknown_intruder and not in_enrollment:
                    cv2.rectangle(display_frame, (0, 0), (w-1, h-1), (52, 73, 235), 4)

                ret, jpeg_buf = cv2.imencode('.jpg', display_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                jpeg_bytes = jpeg_buf.tobytes() if ret else b''

                with self.lock:
                    self.active_detections = detections
                    self.has_intruder = has_unknown_intruder
                    self.primary_intruder_box = primary_box
                    self.latest_jpeg_bytes = jpeg_bytes

                # Live Email Dispatch
                if has_unknown_intruder and emailer.can_send_alert():
                    snapshot_path = face_engine.save_intruder_snapshot(frame, primary_box)
                    dispatched = emailer.send_intruder_alert([snapshot_path])
                    if dispatched:
                        alert_stats["intruders_today"] += 1
                        alert_stats["last_intruder_time"] = datetime.now().strftime("%I:%M:%S %p")
                        logger.info("🚨 [LIVE ALERT DISPATCHED] Unauthorized person photo emailed to %s!", config.ADMIN_EMAIL)

            except Exception as e:
                logger.error("Error in FaceProcessor: %s", str(e))

            time.sleep(0.002)


# Initialize and start global background worker threads
camera_reader = CameraReader()
camera_reader.start()

face_processor = FaceProcessor(camera_reader)
face_processor.start()

# Pre-warm SMTP connection in background for lightning-fast sub-second alert dispatch
threading.Thread(target=emailer._get_or_create_smtp, daemon=True).start()


def draw_hud_box(frame, box, color, title, subtitle=None, is_alert=False):
    """Draw clean, high-precision security camera HUD bounding box with corner brackets and status badges."""
    x, y, w, h = box
    fh, fw = frame.shape[:2]

    # 1. Subtle glow overlay inside bounding box
    overlay = frame.copy()
    cv2.rectangle(overlay, (x, y), (x + w, y + h), color, -1)
    alpha = 0.08 if is_alert else 0.04
    cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)

    # 2. Main clean bounding rectangle
    cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2, cv2.LINE_AA)

    # 3. Corner targeting brackets
    corner_len = max(10, int(min(w, h) * 0.20))
    corner_thick = 3
    # Top-Left
    cv2.line(frame, (x, y), (x + corner_len, y), color, corner_thick, cv2.LINE_AA)
    cv2.line(frame, (x, y), (x, y + corner_len), color, corner_thick, cv2.LINE_AA)
    # Top-Right
    cv2.line(frame, (x + w, y), (x + w - corner_len, y), color, corner_thick, cv2.LINE_AA)
    cv2.line(frame, (x + w, y), (x + w, y + corner_len), color, corner_thick, cv2.LINE_AA)
    # Bottom-Left
    cv2.line(frame, (x, y + h), (x + corner_len, y + h), color, corner_thick, cv2.LINE_AA)
    cv2.line(frame, (x, y + h), (x, y + h - corner_len), color, corner_thick, cv2.LINE_AA)
    # Bottom-Right
    cv2.line(frame, (x + w, y + h), (x + w - corner_len, y + h), color, corner_thick, cv2.LINE_AA)
    cv2.line(frame, (x + w, y + h), (x + w, y + h - corner_len), color, corner_thick, cv2.LINE_AA)

    # 4. Top Name/Title Banner Pill
    banner_h = 24
    banner_y = max(banner_h + 4, y)
    title_size = cv2.getTextSize(title, cv2.FONT_HERSHEY_DUPLEX, 0.44, 1)[0]
    badge_w = max(w, title_size[0] + 16)
    
    cv2.rectangle(frame, (x, banner_y - banner_h), (x + badge_w, banner_y), (16, 20, 28), -1)
    cv2.rectangle(frame, (x, banner_y - banner_h), (x + badge_w, banner_y), color, 1, cv2.LINE_AA)
    cv2.putText(frame, title, (x + 8, banner_y - 7), cv2.FONT_HERSHEY_DUPLEX, 0.44, color, 1, cv2.LINE_AA)

    # 5. Bottom Subtitle Badge
    if subtitle:
        sub_h = 20
        sub_y = min(fh - 4, y + h + sub_h)
        sub_size = cv2.getTextSize(subtitle, cv2.FONT_HERSHEY_SIMPLEX, 0.38, 1)[0]
        sub_w = max(w, sub_size[0] + 16)
        cv2.rectangle(frame, (x, y + h), (x + sub_w, sub_y), (16, 20, 28), -1)
        cv2.rectangle(frame, (x, y + h), (x + sub_w, sub_y), color, 1, cv2.LINE_AA)
        cv2.putText(frame, subtitle, (x + 8, sub_y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.38, color, 1, cv2.LINE_AA)


def render_current_frame(mode="normal") -> bytes:
    """Render single snapshot frame."""
    with face_processor.lock:
        if face_processor.latest_jpeg_bytes:
            return face_processor.latest_jpeg_bytes
    return generate_standby_frame("CAMERA INITIALIZING...")


def generate_video_frames(mode="normal"):
    """Ultra-responsive zero-latency MJPEG video streaming generator."""
    while True:
        with face_processor.lock:
            frame_bytes = face_processor.latest_jpeg_bytes
        if frame_bytes:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        else:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + generate_standby_frame("CAMERA INITIALIZING...") + b'\r\n')
        time.sleep(0.015)


@app.route('/')
def index():
    """Dashboard homepage."""
    members = face_engine.get_all_members()
    intruders = get_intruders_list()[:6]
    return render_template(
        'index.html',
        members=members,
        members_count=len(members),
        intruders=intruders,
        intruders_count=len(get_intruders_list()),
        stats=alert_stats,
        config=config
    )


@app.route('/video_feed')
def video_feed():
    """Route for live video feed MJPEG stream."""
    mode = request.args.get('mode', 'normal')
    response = Response(
        generate_video_frames(mode=mode),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


@app.route('/api/camera_snapshot')
def camera_snapshot():
    """Return single current live camera frame with bounding boxes."""
    mode = request.args.get('mode', 'normal')
    frame_bytes = render_current_frame(mode=mode)
    return Response(
        frame_bytes,
        mimetype='image/jpeg',
        headers={
            'Cache-Control': 'no-cache, no-store, must-revalidate, max-age=0',
            'Pragma': 'no-cache',
            'Expires': '0'
        }
    )


@app.route('/api/enroll_mode', methods=['GET', 'POST'])
def api_enroll_mode():
    """Toggle or check enrollment mode (suppresses unauthorized alarms during enrollment)."""
    global enrollment_mode_until
    active = request.args.get('active', 'true').lower() in ('true', '1', 'yes')
    with enrollment_mode_lock:
        if active:
            enrollment_mode_until = time.time() + 180  # Keep active for 3 minutes
        else:
            enrollment_mode_until = 0.0
    return jsonify({"success": True, "enrollment_mode": (time.time() < enrollment_mode_until)})


@app.route('/enroll')
@app.route('/members')
def members():
    """Family members management and face enrollment page."""
    members_list = face_engine.get_all_members()
    return render_template('members.html', members=members_list)


@app.route('/intruders')
def intruders():
    """Intruder detection logs and snapshots gallery."""
    intruder_files = get_intruders_list()
    return render_template('intruders.html', intruders=intruder_files)


@app.route('/settings', methods=['GET', 'POST'])
def settings():
    """Settings page for configuring email, thresholds, and camera."""
    if request.method == 'POST':
        try:
            config.ADMIN_EMAIL = request.form.get('admin_email', config.ADMIN_EMAIL).strip()
            config.SENDER_EMAIL = request.form.get('sender_email', config.SENDER_EMAIL).strip()
            config.SENDER_PASSWORD = request.form.get('sender_password', config.SENDER_PASSWORD).strip()
            config.SMTP_SERVER = request.form.get('smtp_server', config.SMTP_SERVER).strip()
            config.SMTP_PORT = int(request.form.get('smtp_port', config.SMTP_PORT))
            config.MATCH_THRESHOLD = float(request.form.get('match_threshold', config.MATCH_THRESHOLD))
            config.ALERT_COOLDOWN_SECONDS = int(request.form.get('alert_cooldown', config.ALERT_COOLDOWN_SECONDS))
            config.SIMULATION_MODE = 'simulation_mode' in request.form

            # Persist to .env file
            env_path = config.BASE_DIR / ".env"
            with open(env_path, "w", encoding="utf-8") as f:
                f.write(f"ADMIN_EMAIL={config.ADMIN_EMAIL}\n")
                f.write(f"SENDER_EMAIL={config.SENDER_EMAIL}\n")
                f.write(f"SENDER_PASSWORD={config.SENDER_PASSWORD}\n")
                f.write(f"SMTP_SERVER={config.SMTP_SERVER}\n")
                f.write(f"SMTP_PORT={config.SMTP_PORT}\n")
                f.write(f"MATCH_THRESHOLD={config.MATCH_THRESHOLD}\n")
                f.write(f"ALERT_COOLDOWN_SECONDS={config.ALERT_COOLDOWN_SECONDS}\n")
                f.write(f"SIMULATION_MODE={'True' if config.SIMULATION_MODE else 'False'}\n")
                f.write(f"CAMERA_INDEX={config.CAMERA_INDEX}\n")

            flash("Settings saved successfully!", "success")
        except Exception as e:
            flash(f"Error saving settings: {str(e)}", "danger")

        return redirect(url_for('settings'))

    return render_template('settings.html', config=config)


# API Endpoints
@app.route('/api/enroll', methods=['POST'])
def api_enroll():
    """Enroll a new family member via uploaded images or base64 webcam captures."""
    try:
        import base64
        name = request.form.get('name', '').strip()
        relation = request.form.get('relation', 'Family Member').strip()
        if not name:
            return jsonify({"success": False, "error": "Name is required"}), 400

        images = []

        # 1. Check for Base64 webcam snapshots from live modal
        webcam_snapshots_raw = request.form.get('webcam_snapshots')
        if webcam_snapshots_raw:
            try:
                snapshots_list = json.loads(webcam_snapshots_raw)
                for b64_str in snapshots_list:
                    if "," in b64_str:
                        b64_str = b64_str.split(",")[1]
                    img_bytes = base64.b64decode(b64_str)
                    nparr = np.frombuffer(img_bytes, np.uint8)
                    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    if img is not None:
                        images.append(img)
            except Exception as b64_err:
                logger.warning("Error parsing base64 snapshots: %s", str(b64_err))

        # 2. Check for uploaded files
        if 'photos' in request.files:
            files = request.files.getlist('photos')
            for f in files:
                if f and f.filename != '':
                    file_bytes = np.frombuffer(f.read(), np.uint8)
                    img = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
                    if img is not None:
                        images.append(img)

        # 3. Fallback: Grab from server-side camera
        if not images:
            with camera_reader.lock:
                if camera_reader.latest_frame is not None:
                    images.append(camera_reader.latest_frame.copy())

        if not images:
            return jsonify({"success": False, "error": "No face photos captured or uploaded. Please try again."}), 400

        # Temporarily pause background inference during face embedding calculation
        global enrollment_mode_until
        with enrollment_mode_lock:
            enrollment_mode_until = time.time() + 15

        result = face_engine.enroll_family_member(name, images, relation)
        return jsonify(result)
    except Exception as e:
        logger.error("Enrollment API exception: %s", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/capture_frame', methods=['GET', 'POST'])
def api_capture_frame():
    """Capture the current raw unannotated frame from the security camera feed."""
    import base64
    try:
        raw_frame = None
        with camera_reader.lock:
            if camera_reader.latest_frame is not None:
                raw_frame = camera_reader.latest_frame.copy()

        if raw_frame is not None:
            # Compress snapshot to lightweight 80% JPEG for instant transmission without lag
            ret, buf = cv2.imencode('.jpg', raw_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ret:
                b64 = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode('utf-8')
                return jsonify({"success": True, "image": b64})

        return jsonify({"success": False, "error": "Camera frame not available yet."}), 503
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/delete_member/<name>', methods=['POST', 'DELETE'])
def api_delete_member(name):
    """Delete a registered family member."""
    try:
        success = face_engine.delete_family_member(name)
        return jsonify({"success": success, "message": f"Member {name} removed."})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/test_email', methods=['POST'])
def api_test_email():
    """Test sending an email alert."""
    try:
        # Create a test snapshot
        test_img = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(test_img, "TEST ALERT PHOTO", (120, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
        test_path = config.INTRUDERS_DIR / "test_alert.jpg"
        cv2.imwrite(str(test_path), test_img)

        # Temporarily force can_send_alert
        emailer.last_alert_time = 0
        emailer.send_intruder_alert(test_path)

        if config.SIMULATION_MODE or not config.SENDER_EMAIL:
            return jsonify({
                "success": True,
                "message": "Simulation Mode active: Test alert logged to console & history. To send real emails, enter SMTP credentials in Settings."
            })
        else:
            return jsonify({
                "success": True,
                "message": f"Test alert email dispatched to {config.ADMIN_EMAIL}!"
            })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/delete_intruder/<filename>', methods=['POST', 'DELETE'])
def api_delete_intruder(filename):
    """Delete a captured intruder image file."""
    try:
        clean_name = secure_filename(filename)
        file_path = config.INTRUDERS_DIR / clean_name
        if file_path.exists():
            file_path.unlink()
            return jsonify({"success": True, "message": "Record deleted."})
        return jsonify({"success": False, "error": "File not found"}), 404
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/intruder_image/<filename>')
def serve_intruder_image(filename):
    """Serve intruder snapshots."""
    return send_from_directory(config.INTRUDERS_DIR, secure_filename(filename))


@app.route('/member_image/<path:subpath>')
def serve_member_image(subpath):
    """Serve family member avatar photos."""
    return send_from_directory(config.BASE_DIR, subpath)


def get_intruders_list():
    """Helper to get sorted list of captured intruder snapshots."""
    if not config.INTRUDERS_DIR.exists():
        return []
    files = list(config.INTRUDERS_DIR.glob("*.jpg")) + list(config.INTRUDERS_DIR.glob("*.png"))
    
    results = []
    for f in files:
        if f.name in ("test_alert.jpg", "benchmark_test.jpg"):
            continue
        try:
            st = f.stat()
            mtime = datetime.fromtimestamp(st.st_mtime)
            results.append({
                "filename": f.name,
                "path": f"/intruder_image/{f.name}",
                "timestamp": mtime.strftime("%Y-%m-%d %I:%M:%S %p"),
                "size_kb": round(st.st_size / 1024, 1),
                "mtime": st.st_mtime
            })
        except OSError:
            continue
    
    results.sort(key=lambda x: x["mtime"], reverse=True)
    return results


if __name__ == '__main__':
    print("\n=======================================================")
    print(f" 🌐 SMART HOUSE SECURITY DASHBOARD RUNNING")
    print(f" 🚀 Access web interface at: http://localhost:{config.WEB_PORT}")
    print("=======================================================\n")
    app.run(host=config.WEB_HOST, port=config.WEB_PORT, debug=False, threaded=True)
