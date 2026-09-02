"""
Smart House Security System - Real-time Computer Vision Monitor
Monitors entrance via camera, verifies family members, and sends email alerts for unknown intruders.
"""
import sys
import time
import logging
import cv2
import numpy as np

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

import config
from face_engine import face_engine
from emailer import emailer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


class SmartHouseSecurityMonitor:
    def __init__(self, camera_index: int = config.CAMERA_INDEX):
        self.camera_index = camera_index
        self.cap = None
        self.is_running = False
        
        # State tracking
        self.consecutive_unknown_count = 0
        self.clear_frames = 0
        self.alert_sent_for_current_event = False
        self.total_alerts_sent = 0
        self.total_family_granted = 0
        self.recent_status_text = "SYSTEM ARMED & MONITORING"
        self.recent_status_color = (0, 255, 0)
        self.status_timestamp = time.time()

    def start_camera(self) -> bool:
        """Initialize camera stream."""
        logger.info("Opening camera feed at index %d...", self.camera_index)
        if sys.platform == "win32" and hasattr(cv2, 'CAP_DSHOW'):
            self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        else:
            self.cap = cv2.VideoCapture(self.camera_index)
        if not self.cap.isOpened():
            logger.error("Failed to open camera index %d.", self.camera_index)
            return False

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
        self.is_running = True
        return True

    def stop_camera(self):
        """Release camera and windows."""
        self.is_running = False
        if self.cap:
            self.cap.release()
        cv2.destroyAllWindows()
        logger.info("Security Monitor stopped.")

    def run(self):
        """Main real-time surveillance loop."""
        if not self.start_camera():
            print(f"[!] Error: Could not start camera {self.camera_index}. Please check webcam connection.")
            return

        print("\n============================================================")
        print(" 🛡️ SMART HOUSE COMPUTER VISION SECURITY SYSTEM ACTIVE")
        print("============================================================")
        print(f" Registered Family Members: {len(set(face_engine.known_names))}")
        print(f" Admin Alert Email: {config.ADMIN_EMAIL}")
        print(f" Simulation Mode: {config.SIMULATION_MODE} (Safe local test)")
        print(" Keyboard Controls: [Q] Quit | [E] Enroll Family | [S] Snapshot")
        print("============================================================\n")

        fps_start_time = time.time()
        fps_frame_count = 0
        fps = 0.0

        while self.is_running:
            ret, frame = self.cap.read()
            if not ret:
                logger.warning("Failed to grab video frame. Re-trying...")
                time.sleep(0.1)
                continue

            fps_frame_count += 1
            if time.time() - fps_start_time >= 1.0:
                fps = fps_frame_count / (time.time() - fps_start_time)
                fps_frame_count = 0
                fps_start_time = time.time()

            display_frame = frame.copy()
            h, w = display_frame.shape[:2]

            # 1. Process Frame with Face Engine
            detections = face_engine.process_frame(frame)
            has_unknown_intruder = False
            primary_intruder_box = None

            if detections:
                for det in detections:
                    x, y, bw, bh = det["box"]
                    name = det["name"]
                    conf = det["confidence"]
                    is_family = det["is_family"]

                    if is_family:
                        # ----------------------------------------------------
                        # CASE 1: Recognized Family Member -> ACCESS GRANTED
                        # ----------------------------------------------------
                        box_color = (0, 255, 0)  # Green
                        label = f"FAMILY: {name} ({int(conf*100)}%)"
                        status_label = "ACCESS GRANTED"

                        # Draw green bounding box
                        cv2.rectangle(display_frame, (x, y), (x+bw, y+bh), box_color, 2)
                        
                        # Label background
                        cv2.rectangle(display_frame, (x, max(0, y-28)), (x+bw, y), box_color, -1)
                        cv2.putText(
                            display_frame,
                            label,
                            (x+4, max(18, y-8)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.5,
                            (0, 0, 0),
                            2
                        )
                        
                        # Sub-badge
                        cv2.rectangle(display_frame, (x, y+bh), (x+bw, y+bh+20), (0, 180, 0), -1)
                        cv2.putText(
                            display_frame,
                            status_label,
                            (x+4, y+bh+15),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.45,
                            (255, 255, 255),
                            1
                        )

                        self.total_family_granted += 1
                        self.recent_status_text = f"WELCOME HOME: {name} (Safe)"
                        self.recent_status_color = (0, 255, 0)
                        self.status_timestamp = time.time()
                        # NO EMAIL SENT FOR FAMILY

                    else:
                        # ----------------------------------------------------
                        # CASE 2: Unknown Face -> INTRUSION DETECTED
                        # ----------------------------------------------------
                        has_unknown_intruder = True
                        if primary_intruder_box is None:
                            primary_intruder_box = (x, y, bw, bh)

                        box_color = (0, 0, 255)  # Red
                        label = "🚨 UNKNOWN / INTRUDER"
                        status_label = "ALERT: UNAUTHORIZED"

                        # Draw pulsing / prominent red box
                        cv2.rectangle(display_frame, (x, y), (x+bw, y+bh), box_color, 3)

                        # Label background
                        cv2.rectangle(display_frame, (x, max(0, y-28)), (x+bw, y), box_color, -1)
                        cv2.putText(
                            display_frame,
                            label,
                            (x+4, max(18, y-8)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.5,
                            (255, 255, 255),
                            2
                        )

                        # Sub-badge
                        cv2.rectangle(display_frame, (x, y+bh), (x+bw, y+bh+22), (0, 0, 180), -1)
                        cv2.putText(
                            display_frame,
                            status_label,
                            (x+4, y+bh+16),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.45,
                            (255, 255, 255),
                            1
                        )

            # 2. Intrusion Alert Confirmation & Dispatch Logic
            if has_unknown_intruder:
                self.consecutive_unknown_count += 1
                self.recent_status_text = "🚨 WARNING: UNKNOWN INTRUDER AT ENTRANCE!"
                self.recent_status_color = (0, 0, 255)
                self.status_timestamp = time.time()

                if self.consecutive_unknown_count >= config.UNKNOWN_CONFIRMATION_FRAMES:
                    if emailer.can_send_alert():
                        # Capture fresh live snapshot of the CURRENT intruder
                        snapshot_path = face_engine.save_intruder_snapshot(frame, primary_intruder_box)
                        dispatched = emailer.send_intruder_alert([snapshot_path])
                        if dispatched:
                            self.total_alerts_sent += 1
                            logger.info("🚨 [LIVE ALERT DISPATCHED] Unauthorized person photo emailed to %s", config.ADMIN_EMAIL)
            else:
                self.consecutive_unknown_count = max(0, self.consecutive_unknown_count - 1)

            # 3. Draw Modern Cyber HUD Overlays
            # Top Banner
            cv2.rectangle(display_frame, (0, 0), (w, 45), (15, 15, 20), -1)
            cv2.line(display_frame, (0, 45), (w, 45), (60, 60, 70), 1)

            cv2.putText(
                display_frame,
                "🏠 SMART HOUSE SECURITY | COMPUTER VISION SURVEILLANCE",
                (12, 22),
                cv2.FONT_HERSHEY_DUPLEX,
                0.55,
                (255, 255, 255),
                1
            )

            # Family count & alert stats
            known_count = len(set(face_engine.known_names))
            stats_str = f"Family Enrolled: {known_count} | Intruder Alerts: {self.total_alerts_sent} | FPS: {fps:.1f}"
            cv2.putText(
                display_frame,
                stats_str,
                (12, 38),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.42,
                (180, 200, 220),
                1
            )

            # Bottom Status Bar
            cv2.rectangle(display_frame, (0, h - 35), (w, h), (15, 15, 20), -1)
            cv2.line(display_frame, (0, h - 35), (w, h - 35), (60, 60, 70), 1)

            time_str = time.strftime("%Y-%m-%d %I:%M:%S %p")
            cv2.putText(
                display_frame,
                f"[{time_str}] {self.recent_status_text}",
                (12, h - 12),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                self.recent_status_color,
                1
            )

            # Red flashing border on screen when intrusion is active
            if has_unknown_intruder:
                cv2.rectangle(display_frame, (0, 0), (w-1, h-1), (0, 0, 255), 4)

            # 4. Render Video Feed Window
            cv2.imshow("Smart House Security System - AI Surveillance Feed", display_frame)
            key = cv2.waitKey(1) & 0xFF

            if key == ord('q') or key == ord('Q') or key == 27:
                logger.info("Exit requested by user.")
                break
            elif key == ord('s') or key == ord('S'):
                manual_snap = face_engine.save_intruder_snapshot(frame)
                print(f"[+] Manual snapshot saved to {manual_snap}")
            elif key == ord('e') or key == ord('E'):
                print("[INFO] Launching Face Enrollment...")
                self.cap.release()
                cv2.destroyAllWindows()
                from enroll_faces import interactive_menu
                interactive_menu()
                self.start_camera()

        self.stop_camera()


def main():
    monitor = SmartHouseSecurityMonitor()
    monitor.run()


if __name__ == "__main__":
    main()
