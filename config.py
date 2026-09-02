"""
Configuration settings for Smart House Security System
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory
BASE_DIR = Path(__file__).resolve().parent

# Load .env file if present
load_dotenv(BASE_DIR / ".env")

# Directories
DATASET_DIR = BASE_DIR / "dataset"
KNOWN_FACES_DIR = BASE_DIR / "dataset" / "known_faces"
INTRUDERS_DIR = BASE_DIR / "intruders"
ENCODINGS_FILE = BASE_DIR / "dataset" / "encodings.pkl"
DATABASE_FILE = BASE_DIR / "database.json"

# Ensure necessary directories exist
DATASET_DIR.mkdir(parents=True, exist_ok=True)
KNOWN_FACES_DIR.mkdir(parents=True, exist_ok=True)
INTRUDERS_DIR.mkdir(parents=True, exist_ok=True)

# Computer Vision & Recognition Settings
CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", 0))  # Default webcam index
FRAME_WIDTH = int(os.getenv("FRAME_WIDTH", 640))
FRAME_HEIGHT = int(os.getenv("FRAME_HEIGHT", 480))
MATCH_THRESHOLD = float(os.getenv("MATCH_THRESHOLD", 0.72))  # Strict Cosine similarity threshold (0.72)
UNKNOWN_CONFIRMATION_FRAMES = int(os.getenv("UNKNOWN_CONFIRMATION_FRAMES", 1))  # Instant alert on 1st frame an unknown face is detected
ALERT_COOLDOWN_SECONDS = int(os.getenv("ALERT_COOLDOWN_SECONDS", 15))  # Repeat email alert every 15s while unauthorized person is in view
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "madhurikotakondakotakonda@gmail.com")
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 465))  # Direct SSL on 465 for instant high-speed delivery
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "madhurikotakonda04@gmail.com")
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD", "eeduovrlcozhccoz")  # App Password for Gmail / SMTP
EMAIL_ENABLED = os.getenv("EMAIL_ENABLED", "True").lower() in ("true", "1", "yes")
SIMULATION_MODE = os.getenv("SIMULATION_MODE", "False").lower() in ("true", "1", "yes")  # Set to False for real live emails

# Web App Settings
WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", 5000))
SECRET_KEY = os.getenv("SECRET_KEY", "smart-house-security-key-2026")
