"""
Automated Test Suite for Smart House Security System
Validates face engine, enrollment, recognition matching, and email alert pipeline.
"""
import sys
import os
import cv2
import numpy as np
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parent))

# Ensure UTF-8 output on Windows console
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

import config
from face_engine import face_engine
from emailer import emailer

def create_synthetic_face_image(label="Face"):
    """Generate a synthetic test image with facial features for testing."""
    img = np.zeros((300, 300, 3), dtype=np.uint8) + 180  # Light gray background
    # Draw head
    cv2.ellipse(img, (150, 150), (80, 100), 0, 0, 360, (220, 200, 180), -1)
    # Eyes
    cv2.circle(img, (120, 130), 12, (50, 50, 50), -1)
    cv2.circle(img, (180, 130), 12, (50, 50, 50), -1)
    # Nose
    cv2.line(img, (150, 135), (150, 165), (120, 100, 90), 4)
    # Mouth
    cv2.ellipse(img, (150, 195), (30, 15), 0, 0, 180, (40, 40, 180), -1)
    # Label text
    cv2.putText(img, label, (30, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
    return img

def test_system():
    print("==================================================")
    print("🧪 RUNNING SMART HOUSE SECURITY SYSTEM TESTS")
    print("==================================================")

    # 1. Test Config & Directories
    print("[1/5] Verifying directory structure & configuration...")
    assert config.DATASET_DIR.exists(), "Dataset directory missing"
    assert config.INTRUDERS_DIR.exists(), "Intruders directory missing"
    print("  ✅ Directories verified.")

    # 2. Test Face Engine Initialization
    print("[2/5] Checking Face Engine initialization & models...")
    assert face_engine is not None, "Face engine failed to initialize"
    print(f"  ✅ Device: {face_engine.device}")
    print(f"  ✅ FaceNet Model Loaded: {face_engine.facenet_model is not None}")

    # 3. Test Family Member Enrollment
    print("[3/5] Testing Family Member Enrollment ('Alice')...")
    face_img_1 = create_synthetic_face_image("Alice_1")
    face_img_2 = create_synthetic_face_image("Alice_2")
    enroll_result = face_engine.enroll_family_member("Alice", [face_img_1, face_img_2], "Sister")
    print("  Enrollment Result:", enroll_result)
    assert enroll_result["success"] is True, "Enrollment failed"
    assert "Alice" in face_engine.known_names, "Alice not found in known_names"
    print("  ✅ Family member enrolled successfully.")

    # 4. Test Recognition (Known Family vs Unknown Intruder)
    print("[4/5] Testing Face Recognition Matching...")
    
    # Test with Alice's face
    name, sim, is_family = face_engine.recognize_face(face_img_1)
    print(f"  Test Sample Alice -> Recognized as: '{name}', Similarity: {sim:.3f}, IsFamily: {is_family}")
    assert is_family is True and name == "Alice", "Expected Alice to be recognized as family"

    # Test with a completely different / unknown face pattern
    unknown_img = np.zeros((300, 300, 3), dtype=np.uint8)
    cv2.rectangle(unknown_img, (50, 50), (250, 250), (0, 150, 255), -1)
    cv2.circle(unknown_img, (100, 100), 20, (0, 0, 0), -1)
    cv2.circle(unknown_img, (200, 100), 20, (0, 0, 0), -1)
    cv2.rectangle(unknown_img, (100, 180), (200, 200), (0, 0, 0), -1)
    
    name_u, sim_u, is_family_u = face_engine.recognize_face(unknown_img)
    print(f"  Test Unknown Person -> Recognized as: '{name_u}', Similarity: {sim_u:.3f}, IsFamily: {is_family_u}")
    assert is_family_u is False, "Expected unknown face to not be identified as family"
    print("  ✅ Known family vs Unknown intruder separation verified.")

    # 5. Test Intruder Snapshot & Email Alert Service
    print("[5/5] Testing Intruder Snapshot and Email Alert Dispatch...")
    snapshot_path = face_engine.save_intruder_snapshot(unknown_img, (50, 50, 200, 200))
    assert snapshot_path.exists(), "Snapshot file was not saved"
    print(f"  ✅ Intruder snapshot saved at: {snapshot_path}")

    # Test emailer
    dispatched = emailer.send_intruder_alert(snapshot_path)
    assert dispatched is True, "Expected emailer to trigger alert dispatch"
    print("  ✅ Emailer alert service triggered successfully.")

    # Cleanup test member 'Alice'
    face_engine.delete_family_member("Alice")
    print("  ✅ Test cleanup completed.")

    print("\n==================================================")
    print("🎉 ALL TESTS PASSED SUCCESSFULLY!")
    print("==================================================")

if __name__ == "__main__":
    test_system()
