"""
Face Enrollment CLI Tool for Smart House Security System
Allows family members to register their faces via live webcam or image files.
"""
import sys
import time
import argparse
from pathlib import Path
import cv2

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

import config
from face_engine import face_engine


def enroll_from_webcam(name: str, relation: str = "Family Member", num_samples: int = 8):
    """Enroll a family member by capturing live snapshots from the webcam."""
    print(f"\n[INFO] Starting camera for {name} ({relation})...")
    print("[INSTRUCTION] Please look at the camera. Slightly turn your head left, right, smile, etc.")
    print("[INSTRUCTION] Press SPACEBAR or 'S' to capture a snapshot. Press 'Q' or ESC to finish early.\n")

    if sys.platform == "win32" and hasattr(cv2, 'CAP_DSHOW'):
        cap = cv2.VideoCapture(config.CAMERA_INDEX, cv2.CAP_DSHOW)
    else:
        cap = cv2.VideoCapture(config.CAMERA_INDEX)
    if not cap.isOpened():
        print(f"[ERROR] Could not open camera at index {config.CAMERA_INDEX}.")
        return

    captured_frames = []
    
    while len(captured_frames) < num_samples:
        ret, frame = cap.read()
        if not ret:
            print("[ERROR] Failed to read frame from camera.")
            break

        display_frame = frame.copy()
        boxes = face_engine.detect_faces(frame)

        for (x, y, w, h) in boxes:
            cv2.rectangle(display_frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
            cv2.putText(
                display_frame,
                f"Enrolling: {name} ({len(captured_frames)}/{num_samples})",
                (x, max(25, y - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )

        # HUD Overlay
        cv2.rectangle(display_frame, (0, 0), (display_frame.shape[1], 40), (40, 40, 40), -1)
        cv2.putText(
            display_frame,
            f"Samples Captured: {len(captured_frames)} / {num_samples} | Press [SPACE] to capture | [Q] to quit",
            (10, 26),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            1
        )

        cv2.imshow(f"Enroll Family Member: {name}", display_frame)
        key = cv2.waitKey(1) & 0xFF

        if key == ord(' ') or key == ord('s') or key == ord('S'):
            if boxes:
                captured_frames.append(frame.copy())
                print(f"[+] Sample {len(captured_frames)}/{num_samples} captured successfully!")
                # Visual flash
                cv2.rectangle(display_frame, (0, 0), (display_frame.shape[1], display_frame.shape[0]), (255, 255, 255), -1)
                cv2.imshow(f"Enroll Family Member: {name}", display_frame)
                cv2.waitKey(80)
            else:
                print("[!] No face detected in frame. Please face the camera directly.")
        elif key == ord('q') or key == 27:
            print("[INFO] Exiting capture early.")
            break

    cap.release()
    cv2.destroyAllWindows()

    if captured_frames:
        print(f"\n[INFO] Processing {len(captured_frames)} face samples for {name}...")
        result = face_engine.enroll_family_member(name, captured_frames, relation)
        if result.get("success"):
            print(f"🎉 {result.get('message')}")
        else:
            print(f"❌ Error during enrollment: {result.get('error')}")
    else:
        print("[!] No samples captured. Enrollment cancelled.")


def enroll_from_folder(name: str, folder_path: str, relation: str = "Family Member"):
    """Enroll a family member from existing photos in a local folder."""
    path = Path(folder_path)
    if not path.exists():
        print(f"[ERROR] Path does not exist: {folder_path}")
        return

    images = []
    extensions = ("*.jpg", "*.jpeg", "*.png", "*.bmp", "*.webp")
    file_list = []
    if path.is_file():
        file_list = [path]
    else:
        for ext in extensions:
            file_list.extend(path.glob(ext))

    if not file_list:
        print(f"[ERROR] No image files found in {folder_path}")
        return

    print(f"[INFO] Found {len(file_list)} image(s) for {name}. Processing...")
    for img_path in file_list:
        img = cv2.imread(str(img_path))
        if img is not None:
            images.append(img)

    result = face_engine.enroll_family_member(name, images, relation)
    if result.get("success"):
        print(f"🎉 {result.get('message')}")
    else:
        print(f"❌ Error: {result.get('error')}")


def list_members():
    """List all enrolled family members."""
    members = face_engine.get_all_members()
    print("\n=======================================================")
    print(" 👨‍👩‍👧‍👦 REGISTERED FAMILY MEMBERS DATABASE")
    print("=======================================================")
    if not members:
        print(" [!] No family members registered yet.")
        print("     Use 'python enroll_faces.py --name <Name>' to register your family.")
    else:
        for idx, m in enumerate(members, 1):
            print(f" {idx}. {m.get('name')} | Relation: {m.get('relation')} | Samples: {m.get('samples_count')} | Enrolled: {m.get('enrolled_at')}")
    print("=======================================================\n")


def delete_member(name: str):
    """Delete a member from the database."""
    print(f"[INFO] Removing '{name}' from family registry...")
    face_engine.delete_family_member(name)
    print(f"✅ Family member '{name}' removed successfully.")


def interactive_menu():
    """Interactive CLI menu."""
    while True:
        print("\n==============================================")
        print(" 🏠 SMART HOUSE SECURITY - ENROLLMENT SYSTEM")
        print("==============================================")
        print(" 1. Enroll New Family Member via Webcam")
        print(" 2. Enroll New Family Member from Photo(s)")
        print(" 3. List Registered Family Members")
        print(" 4. Delete a Family Member")
        print(" 5. Exit")
        print("==============================================")
        choice = input("Enter choice (1-5): ").strip()

        if choice == "1":
            name = input("Enter Family Member's Name (e.g. John, Mom, Dad): ").strip()
            if name:
                relation = input("Enter Relation (e.g. Father, Mother, Brother, Self) [Default: Family Member]: ").strip() or "Family Member"
                samples = input("Number of snapshots to take (default 6): ").strip()
                samples = int(samples) if samples.isdigit() else 6
                enroll_from_webcam(name, relation, samples)
        elif choice == "2":
            name = input("Enter Family Member's Name: ").strip()
            if name:
                relation = input("Enter Relation [Default: Family Member]: ").strip() or "Family Member"
                folder = input("Enter photo path or folder containing photos: ").strip()
                enroll_from_folder(name, folder, relation)
        elif choice == "3":
            list_members()
        elif choice == "4":
            list_members()
            name = input("Enter name to delete: ").strip()
            if name:
                delete_member(name)
        elif choice == "5":
            print("[INFO] Goodbye!")
            break
        else:
            print("[!] Invalid choice. Please select 1-5.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Smart House Security - Face Enrollment")
    parser.add_argument("--name", type=str, help="Name of family member to enroll")
    parser.add_argument("--relation", type=str, default="Family Member", help="Relation (e.g. Mom, Dad, Son)")
    parser.add_argument("--photos", type=str, help="Path to image file or directory containing photos")
    parser.add_argument("--list", action="store_true", help="List registered family members")
    parser.add_argument("--delete", type=str, help="Delete a registered family member by name")
    args = parser.parse_args()

    if args.list:
        list_members()
    elif args.delete:
        delete_member(args.delete)
    elif args.name:
        if args.photos:
            enroll_from_folder(args.name, args.photos, args.relation)
        else:
            enroll_from_webcam(args.name, args.relation)
    else:
        interactive_menu()
